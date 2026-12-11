"""The one client of runs, shared by the workbench and the command line.

Start a run, list runs, read a run's status and what it is doing now, answer the stop it waits
at, stop it, reject it or force it to terminate, and read its change and its repository's worktrees — each
through Temporal, so every write goes through the workflow's own start rules, Updates and
validators, or Temporal's own lifecycle. Nothing here prints.
"""
import asyncio
import datetime
import hashlib
import ntpath
import os
import posixpath
import re
import time

from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import Client, WorkflowExecutionStatus, WorkflowFailureError, WorkflowUpdateFailedError
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import (ApplicationError, TimeoutError as StepTimeout, TimeoutType,
                                   WorkflowAlreadyStartedError)
from temporalio.service import RPCError, RPCStatusCode

from app.application import settings as S
from app.foundation import flows
from app.foundation import paths
from app.agents import adapters
from app.foundation import policy as policy_mod
from app.foundation import stages
from app.workspace import repos
from app.orchestration import workflow as WF
from app.orchestration.interactive import InteractiveRun
from app.workspace import worktrees

ADDRESS = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")
NAMESPACE = os.environ.get("TEMPORAL_NAMESPACE", WF.NAMESPACE)
START_WORKERS = "start it from the Workbench, or with `make up`"
# The workflows run on the WSL host's worker, which polls its policy's workflow queue beside its own
# target queue; every other host's worker polls only its own target queue.
WORKFLOW_HOST = "wsl"
# A live worker polls each of its queues again at least once a long poll — measured: an idle one's
# last poll up to 54 s old — while Temporal lists a dead worker's pollers for minutes. A poller seen
# within this long is one that still polls.
POLLING = datetime.timedelta(seconds=90)
# A readable run id's random tail can meet a run still retained; a start draws again this often.
START_ATTEMPTS = 3
# The longest a removal of what a run kept may take, its host's git removing a large worktree.
REMOVAL = datetime.timedelta(minutes=10)
# How long a removal waits for a worker of the run's host to take it: the preflight still counts a worker
# dead for less than POLLING as polling, and a live one takes it at once.
TAKEN = datetime.timedelta(minutes=1)
# How long an action waits for a run's status once a worker polls to answer it: the preflight still counts
# a worker dead for less than POLLING as polling.
READ = datetime.timedelta(seconds=30)
# How long a Reject waits for its run to close before it removes anything. A Stop's cleanup is bounded, so
# a run waiting at a stop has closed by then even with its host's worker gone.
REJECTED_WITHIN = datetime.timedelta(seconds=policy_mod.STOP_CLEANUP_SECONDS + 30)


class Refusal(RuntimeError):
    """Nothing was started or changed; the message says what to fix."""


class NotWaiting(Refusal):
    """The run does not exist or has closed, or waits at no stop this answer is for."""


class NotAccepted(Refusal):
    """The workflow's validator refused the answer."""


class NothingKept(Refusal):
    """The run keeps no work of its own to remove: it never made a worktree, its work landed or was
    discarded, or a removal already took it."""


def _workflow_cause(error):
    cause = error.cause
    return cause.cause if cause is not None and cause.cause is not None else cause


async def connect(identity=None):
    """A client of Temporal; `identity` is how a worker names itself to it, the SDK's own otherwise."""
    try:
        return await Client.connect(ADDRESS, namespace=NAMESPACE, **({"identity": identity} if identity else {}))
    except Exception as exc:                       # noqa: BLE001 - any connection failure refuses
        raise Refusal("Temporal is not reachable at %s (%s) — %s" % (ADDRESS, exc, START_WORKERS))


def work_item_label(run_id, task, now):
    """A name an operator can pick out of a list: when, what, and which run.

    Kept US-ASCII and short because it is the observability session key, a plain
    string with a length limit.
    """
    words = " ".join((task or "").encode("ascii", "ignore").decode().split())
    if len(words) > 70:
        words = words[:70].rstrip() + "..."
    return "%s %s [%s]" % (now.strftime("%Y-%m-%d %H:%M"), words or "(no task)", run_id)


def queues(workflow_queue, target_queue):
    """The two queues a run needs polled: the one it runs on, and its target host's."""
    return [(workflow_queue, TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW),
            (target_queue, TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY)]


def host_of(queue):
    """The host whose worker polls `queue`: a target queue is named `target:<host>:<name>`, and
    any other is a workflow queue, the WSL worker's."""
    return queue.split(":")[1] if queue.startswith("target:") else WORKFLOW_HOST


async def pollers(client, name, kind):
    """Who has polled the task queue `name` lately, as Temporal lists them: identity and last poll."""
    reply = await client.workflow_service.describe_task_queue(DescribeTaskQueueRequest(
        namespace=client.namespace, task_queue=TaskQueue(name=name), task_queue_type=kind))
    return [{"identity": poller.identity,
             "polled": poller.last_access_time.ToDatetime(tzinfo=datetime.timezone.utc)}
            for poller in reply.pollers]


async def polled(client, name, kind):
    """Whether a worker polls the task queue `name` now: one Temporal saw poll it within POLLING."""
    since = datetime.datetime.now(datetime.timezone.utc) - POLLING
    return any(poller["polled"] >= since for poller in await pollers(client, name, kind))


async def preflight(client, needed):
    """Refuse before any work unless a worker polls each queue the run needs.

    Only the workflow queue and the run's own target host: a WSL run does not wait on
    the Windows worker.
    """
    for name, kind in needed:
        if not await polled(client, name, kind):
            raise Refusal("no worker is polling %s — the %s worker is not running; %s"
                          % (name, host_of(name), START_WORKERS))


async def status(client, run_id, timeout=None):
    """The run's `status` query, or None when no such run exists. A query is answered by a worker of the
    run's own workflow queue, replaying its history, so with none polling it waits — for `timeout`
    at most, when one is given."""
    try:
        return await client.get_workflow_handle(run_id).query(WF.FeatureRun.status, rpc_timeout=timeout)
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            return None
        raise


async def readable_status(client, run_id):
    """The run's status, asked only once a worker polls its own workflow queue — the one that answers the
    query — and for READ at most: refused, naming that worker, while none polls or none answers in time,
    rather than waiting for one. Its `workflow_queue` is Temporal's own record of the run's. None when
    Temporal holds no such run."""
    listed = await execution(client, run_id)
    if listed is None:
        return None
    await preflight(client, [(listed["task_queue"], TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW)])
    try:
        current = await status(client, run_id, READ)
    except RPCError as error:
        raise Refusal("run %s's status did not come (%s): the %s worker may be down; %s"
                      % (run_id, error, host_of(listed["task_queue"]), START_WORKERS)) from error
    if current is not None:
        current["workflow_queue"] = listed["task_queue"]
    return current


async def execution(client, run_id):
    """One run's execution as the listing reads it, or None when Temporal holds no such run."""
    try:
        return _listed(await client.get_workflow_handle(run_id).describe())
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            return None
        raise


async def started(client, run_id):
    """What a run was started with — its policy, each role's kind among it — as Temporal recorded that start,
    whatever the settings say now; None when Temporal holds no such run."""
    try:
        async for event in client.get_workflow_handle(run_id).fetch_history_events(page_size=1):
            payloads = event.workflow_execution_started_event_attributes.input.payloads
            return (await client.data_converter.decode(payloads))[0]
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            return None
        raise
    return None


def recipient(stop):
    """The role a stop's words go on to when its answer names none: the one whose work the stop's phase is — the
    architect then judging what it does with them. None for a stop naming no phase of work."""
    return stages.STAGE_ROLE.get((stop or {}).get("phase"))


def view(listed, status, health):
    """What a run is now — the one reading every surface shows, derived from facts that exist.

    `listed` is the run's execution as the listing or `execution` reads it, `status` its `status`
    query (None when it could not be read), `health` the stack's reading (`stack.status`). A run is
    closed once Temporal no longer runs it, stopping from a Stop until then, failed or waiting while
    it stops for the operator, and running otherwise. It is blocked by each host whose worker is
    down and polls a queue the run needs — the one it runs on, known from the listing even when its
    status cannot be read, and its target host's. A run on another stack's queues is not this
    reading's to judge.
    """
    state = (status or {}).get("state") or {}
    stop = (status or {}).get("stop")
    closed = listed["execution"] not in (None, "RUNNING")
    interactive = state.get("mode") == "interactive" or listed.get("mode") == "interactive"
    session_status = state.get("status")
    detail = state.get("detail")
    stack_hosts = {row["queue"]: row["host"] for row in health["queues"]}
    target = stack_hosts.get((status or {}).get("queue"))
    if interactive and not closed and session_status == "LIVE" and target:
        component = next((part for part in health.get("components", []) if part["name"] == target), {})
        worker, owner = component.get("pid"), state.get("terminal_pid")
        if health["hosts"].get(target) == "down" or (worker and owner and worker != owner):
            session_status, detail = "INTERRUPTED", "The session worker stopped or changed. Resume to reopen the terminal."
    if closed:
        kind = "closed"
    elif interactive and session_status == "INTERRUPTED":
        kind = "waiting"
    elif state.get("status") == "STOPPING":
        kind = "stopping"
    elif stop:
        kind = "failed" if stop["reason"] == "failed" else "waiting"
    else:
        kind = "running"
    working = {} if closed or stop else (state.get("current") or {})
    if interactive and not closed:
        working = dict(role="engineer", stage="interactive")
    repo_path = state.get("repo_path")
    if repo_path:
        repo_path = repos.wsl_path(repo_path) or repo_path
    needed = [queue for queue in (listed.get("task_queue"), (status or {}).get("queue")) if queue in stack_hosts]
    draining = {part["name"] for part in health.get("components", []) if part["state"] == "draining"}
    return {"run_id": listed["run_id"], "execution": listed["execution"], "started": listed["started"],
            **({"mode": "interactive", "workspace": state.get("workspace"), "detail": detail,
                "can_resume": state.get("can_resume", False), "skill": state.get("skill")} if interactive else {}),
            "closed": listed["closed"], "goal": state.get("task"), "repo": state.get("repo"), "repo_path": repo_path,
            **({"short_name": state["short_name"]} if state.get("short_name") else {}),
            "host": state.get("target"), "worktree": state.get("worktree_path"), "state": kind,
            "status": session_status, "phase": state.get("phase"), "round": state.get("round"),
            "episode": state.get("episode"), "stage": working.get("stage"), "role": working.get("role"),
            "flow": state.get("flow"), "step": state.get("step"),
            "since": stop.get("since") if stop else working.get("since"),
            "stop": stop and dict({key: stop.get(key) for key in ("id", "reason", "hint", "feedback", "todo")},
                                  to=recipient(stop)),
            "failure": stop["feedback"] if kind == "failed" else None,
            "blocked_by": [] if closed else sorted({stack_hosts[queue] for queue in needed
                                                    if health["hosts"].get(stack_hosts[queue]) == "down"
                                                    and stack_hosts[queue] not in draining}),
            "draining_by": [] if closed else sorted({stack_hosts[queue] for queue in needed
                                                     if stack_hosts[queue] in draining}),
            "actions": list(stop["actions"]) if stop and not closed else []}


async def start_interactive(client, repo, workspace, request_id, title=None, *,
                            settings_root=paths.REPO, settings_environ=os.environ):
    if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id):
        raise Refusal("invalid interactive start request")
    if not isinstance(repo, str) or not repo.strip() or (workspace is not None and not isinstance(workspace, str)):
        raise Refusal("choose a repository and an optional existing worktree path")
    if title is not None and (not isinstance(title, str) or len(title) > 80):
        raise Refusal("the interactive session title may be up to 80 characters")
    settings = S.load(root=settings_root, environ=settings_environ)
    selected = repos.select(repo, repos.load(root=settings_root, environ=settings_environ))
    queue, workflow_queue = policy_mod.queue(settings, selected["target"]), policy_mod.workflow_queue(settings)
    run_id = "interactive-" + request_id
    requested = {"repository": selected, "workspace": workspace, "title": title}
    prior = await started(client, run_id)
    if prior:
        if all(prior.get(key) == value for key, value in requested.items()):
            return client.get_workflow_handle(run_id)
        raise Refusal("this request already started a different interactive session")
    await preflight(client, queues(workflow_queue, queue))
    try:
        capability = await _worktree_view(client, {"interactive_probe": 2, "queue": queue}, "interactive-probe",
                                          workflow_queue, timeout=datetime.timedelta(seconds=15))
    except WorkflowFailureError as exc:
        raise Refusal("reload the workflow and target workers before starting an interactive session") from exc
    if capability != {"interactive_version": 2}:
        raise Refusal("reload the workflow and target workers before starting an interactive session")
    args = {**requested, "queue": queue, "role": S.role_profile(settings, "engineer"), "skill": "architect",
            "timeout_seconds": settings["timeout_seconds"]}
    try:
        return await client.start_workflow(InteractiveRun.run, args, id=run_id, task_queue=workflow_queue,
                                           id_conflict_policy=WorkflowIDConflictPolicy.FAIL,
                                           id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
    except WorkflowAlreadyStartedError:
        prior = await started(client, run_id)
        if prior and all(prior.get(key) == value for key, value in requested.items()):
            return client.get_workflow_handle(run_id)
        raise Refusal("this request already started a different interactive session") from None


async def control_interactive(client, run_id, action):
    listed = await execution(client, run_id)
    if not listed or listed.get("mode") != "interactive":
        raise Refusal("no interactive session has this identity")
    if action == "close" and listed["execution"] == "COMPLETED":
        return
    if listed["execution"] != "RUNNING":
        raise Refusal("this interactive session has already ended")
    try:
        await client.get_workflow_handle(run_id).execute_update(InteractiveRun.control, action, rpc_timeout=READ)
    except WorkflowUpdateFailedError as exc:
        raise Refusal(str(_workflow_cause(exc) or exc)) from None


async def start(client, task, repo=None, auto_proceed=False, settings_path=None, check=True, flow=None,
                settings_root=paths.REPO, settings_environ=os.environ, short_name=None, merge_preference=None,
                repository_revision=None):
    """Start a run on `repo` (a descriptor's name, a path, or this repository), following `flow` (a file in
    `flows/`, the settings' `default_flow` when none is named); returns its handle.

    The flow is read and checked here, once, and the run is handed its steps and its policy made whole —
    each role's agent and persona's text among it: it never reads a flow, settings or a persona file, so
    none edited later changes a run already started."""
    if short_name is not None:
        short_name = worktrees.short_name(short_name)
    settings = S.load(settings_path, root=settings_root, environ=settings_environ)
    selected = repos.select(repo, repos.load(root=settings_root, environ=settings_environ))
    if repository_revision is not None and repository_revision != repos.repository_revision(selected):
        raise Refusal("The repository changed since its Merge destinations were read. Refresh destinations.")
    queue = policy_mod.queue(settings, selected["target"])
    name = flow or settings.get("default_flow")
    chosen = {"name": name, "steps": flows.load(name)} if name else None
    if short_name is not None:
        steps = chosen["steps"] if chosen else list(flows.LEGACY_FLOW)
        if "you:merge" in steps and "engineer:closeout" not in steps:
            raise Refusal("named runs reaching Merge need an engineer:closeout final-tree product; "
                          "choose a flow with closeout before starting")
    pol = S.run_policy(settings, chosen["steps"] if chosen else None)
    if check:
        await preflight(client, queues(policy_mod.workflow_queue(pol), queue))
    if merge_preference is not None:
        if (short_name is None or not isinstance(merge_preference, dict) or
                set(merge_preference) != {"branch", "remote"}):
            raise Refusal("choose an existing preferred Merge destination for this named run")
        options = await landing_options(client, selected=selected, check=check, settings=settings)
        if not any({key: row[key] for key in ("branch", "remote")} == merge_preference for row in options["choices"]):
            raise Refusal("the preferred Merge destination is unavailable or incompatible")
    if short_name is not None:
        capability = await client.execute_workflow(WF.WorktreeView.run,
            {"protocol_probe": 1, "repository": selected, "queue": queue,
             **({"merge_preference_probe": 1} if merge_preference is not None else {}),
             "worktree_root": pol["targets"][selected["target"]]["worktree_root"]},
            id="named-start-probe-%s" % os.urandom(6).hex(), task_queue=policy_mod.workflow_queue(pol),
            run_timeout=datetime.timedelta(seconds=20))
        if not isinstance(capability, dict) or capability.get("merge_version") != 1:
            raise Refusal("the workflow worker needs a graceful reload before it supports named starts")
        if merge_preference is not None and capability.get("merge_preference_version") != 1:
            raise Refusal("the workflow worker needs a graceful reload before it supports Merge preferences")
        if capability.get('closeout_version') != 1:
            raise Refusal('the workflow worker needs a graceful reload before it supports flexible todo closeout')
    now = datetime.datetime.now()
    for attempt in range(START_ATTEMPTS):
        run_id = worktrees.run_id(task, name=short_name) if short_name is not None else worktrees.run_id(task)
        # `auto_proceed` skips every approval the flow schedules — never an emergency stop or the merge.
        start_input = {"run_id": run_id, "task": task, "label": work_item_label(run_id, task, now),
                       "created": now.isoformat(timespec="minutes"),
                       "auto_proceed": auto_proceed or pol["auto_proceed"],
                       "repository": selected, "policy": pol, "queue": queue}
        if chosen:
            start_input["flow"] = chosen
        if short_name is not None:
            start_input.update(short_name=short_name, merge_version=1, closeout_version=1,
                               label=work_item_label(run_id, short_name, now))
        if merge_preference is not None:
            start_input["merge_preference"] = dict(merge_preference)
        try:
            return await client.start_workflow(
                WF.FeatureRun.run, start_input, id=run_id, task_queue=policy_mod.workflow_queue(pol),
                id_conflict_policy=WorkflowIDConflictPolicy.FAIL,
                id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE)
        except WorkflowAlreadyStartedError:
            # A random tail met a run Temporal still holds: a fresh id, never that run's.
            if attempt == START_ATTEMPTS - 1:
                raise


async def use_engineer_defaults(client, run_id, settings, check=True):
    """Explicitly adopt the current engineer profile and turn limit at a stop, without continuing it."""
    S.check(settings)
    selected = S.run_policy(settings)
    current = await (readable_status(client, run_id) if check else status(client, run_id))
    if current is None or current.get("stop") is None:
        raise NotWaiting("the run must be waiting at an operator stop")
    configuration = current.get("configuration")
    if configuration is None:
        raise Refusal("the workflow worker needs a graceful reload before it supports engineer changes")
    if check:
        await preflight(client, queues(current["workflow_queue"], current["queue"]))
    request = {"stop": current["stop"]["id"], "revision": configuration["revision"],
               "engineer": selected["roles"]["engineer"], "timeout_seconds": selected["timeout_seconds"]}
    try:
        return await client.get_workflow_handle(run_id).execute_update(
            WF.FeatureRun.use_engineer_defaults, request,
            id="engineer:%s:%s" % (request["stop"], request["revision"]))
    except WorkflowUpdateFailedError as error:
        raise NotAccepted(error.cause.message if error.cause else str(error)) from error
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            raise NotWaiting("run %s has closed" % run_id) from error
        raise


async def adopt_todo_name(client, run_id, name, check=True):
    """Adopt an operator-selected verified todo rename while its closeout stays paused."""
    current = await (readable_status(client, run_id) if check else status(client, run_id))
    if current is None or current.get("stop") is None:
        raise NotWaiting("the run must be waiting at a failed closeout")
    if check:
        await preflight(client, queues(current["workflow_queue"], current["queue"]))
    request = {"stop": current["stop"]["id"], "plan": current["state"]["plan"], "name": name}
    try:
        return await client.get_workflow_handle(run_id).execute_update(WF.FeatureRun.adopt_todo_name, request)
    except WorkflowUpdateFailedError as error:
        raise NotAccepted(error.cause.message if error.cause else str(error)) from error
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            raise NotWaiting("run %s has closed" % run_id) from error
        raise


async def answer(client, run_id, answer, check=True, only=None):
    """Answer the stop `run_id` waits at with `answer` (its action and fields); returns that stop.

    The answer names the stop it is for, so it is applied at most once and never to a later stop.
    """
    current = await (readable_status(client, run_id) if check else status(client, run_id))
    if current is None:
        raise NotWaiting("no run %r" % run_id)
    stop = current["stop"]
    if "landing" in answer and current.get("merge_version") != 1:
        raise NotAccepted("the workflow worker needs a graceful reload before accepting destination/message edits")
    if stop is None or (only and stop["reason"] != only):
        raise NotWaiting("run %s is not waiting for %s" % (run_id, "a %s answer" % only if only else "an answer"))
    if answer.get("stop") not in (None, stop["id"]):
        raise NotWaiting("run %s no longer waits at stop %s" % (run_id, answer["stop"]))
    # A note goes only to a stop that says it takes one: a worker from before notes on approvals would take it
    # and drop it, saying nothing, so it is refused here, whatever the worker.
    if answer.get("action") == "approve" and (answer.get("text") or "").strip() and not stop.get("noted"):
        raise NotAccepted(WF.NO_NOTE)
    if check:
        await preflight(client, queues(current["workflow_queue"], current["queue"]))
    answer = dict(answer, stop=stop["id"])
    # An action is named as the stop publishes it; `revise:engineer` travels as the action and the
    # role the workflow's answer has always carried.
    action, _, role = (answer.get("action") or "").partition(":")
    if role:
        answer.update(action=action, role=role)
    if current.get("operator_context_version") == WF.OPERATOR_CONTEXT_VERSION:
        answer["operator_context_version"] = WF.OPERATOR_CONTEXT_VERSION
    elif action in ("guide", "revise", "approve") and (answer.get("text") or "").strip():
        raise NotAccepted("the workflow worker cannot preserve original operator notes; "
                          "gracefully reload that worker before sending guidance")
    if current.get("operator_history_version") == WF.OPERATOR_HISTORY_VERSION:
        answer["operator_history_version"] = WF.OPERATOR_HISTORY_VERSION
    if current.get("review_milestones_version") == WF.REVIEW_MILESTONES_VERSION:
        answer["review_milestones_version"] = WF.REVIEW_MILESTONES_VERSION
    try:
        await client.get_workflow_handle(run_id).execute_update(
            WF.FeatureRun.answer_merge if "landing" in answer else WF.FeatureRun.answer,
            answer, id="answer:%s" % stop["id"])
    except WorkflowUpdateFailedError as error:
        raise NotAccepted(error.cause.message if error.cause else str(error))
    except RPCError as error:
        # A closed run still answers the status query from its history, with the stop it closed
        # at, so the stop was read; it is the Update that finds no open run. Only that is a
        # refusal — any other RPC failure is the page's to report.
        if error.status == RPCStatusCode.NOT_FOUND:
            raise NotWaiting("run %s has closed and waits for no answer" % run_id) from error
        raise
    return stop


async def stop(client, run_id):
    """Stop a run, whatever it is doing: Temporal's cancellation, which the workflow ends `STOPPED`
    with its worktree and branch as they are. Temporal takes it with no worker polling; the run ends
    once its workflow worker reads it."""
    await _while_open(client, run_id, lambda handle: handle.cancel())


async def force_terminate(client, run_id, reason):
    """Close a run at once — Temporal's termination — for one a Stop cannot finish. None of the run's
    own cleanup runs, and termination cannot stop what its host is already doing: an agent at work
    ends at its turn's next heartbeat, but a git side effect already running goes on to its end and
    may still change the repository."""
    await _while_open(client, run_id, lambda handle: handle.terminate(reason=reason))


async def reject(client, run_id):
    """Reject a run: a Stop that says so — the run then ends `REJECTED` — and, once the run has closed, the
    removal of what it kept, as `remove_worktree` removes it. A closed run is refused, as a Stop of one is.

    Returns what came of it, as two things kept apart. How the run ended — `execution`, Temporal's own word
    for it, and `status`, the run's own, None where it could not be read: rejected only when the run says so,
    since a force terminate during the wait, a Stop sent before, or a merge already running ends it first.
    And what came of its work: `pending`, whether the run was still open when the wait for it ended — its
    Stop recorded, the run not rejected yet; `removed`, whether its worktree and branch went now; `kept`,
    whether it still keeps them; and `said`, the words for it — the removal's own refusal where it did not
    remove. The run is waited for REJECTED_WITHIN at most, nothing is removed under a run still open, and
    nothing is tried twice: what is still kept is the existing removal's to take."""
    await _while_open(client, run_id, lambda handle: handle.cancel(reason=WF.REJECT))
    deadline = time.monotonic() + REJECTED_WITHIN.total_seconds()
    listed = await execution(client, run_id)
    while (listed or {}).get("execution") == "RUNNING":
        if time.monotonic() >= deadline:
            return {"rejected": run_id, "execution": "RUNNING", "status": None, "pending": True,
                    "removed": False, "kept": True,
                    "said": "run %s has not closed yet: its Stop is recorded, and the run ends once its worker "
                            "hears it and what its host is already doing is done; nothing was removed — once it "
                            "has closed, remove what it still keeps" % run_id}
        await asyncio.sleep(1)
        listed = await execution(client, run_id)
    came = {"rejected": run_id, "execution": (listed or {}).get("execution"), "status": None, "pending": False}
    try:
        # The run's own word for its end, read as the removal reads it — and refused as that is, with no
        # worker to answer.
        came["status"] = (((await readable_status(client, run_id)) or {}).get("state") or {}).get("status")
        await remove_worktree(client, run_id)
    except NothingKept as nothing:
        return dict(came, removed=False, kept=False, said=str(nothing))
    except Refusal as refused:
        return dict(came, removed=False, kept=True, said=str(refused))
    return dict(came, removed=True, kept=False, said="run %s's worktree and branch are removed" % run_id)


async def _while_open(client, run_id, end):
    """End the run with `end(handle)` if it is still open; a closed one is refused, whether or not
    Temporal would take the request — its test server takes a cancellation of a closed run."""
    handle = client.get_workflow_handle(run_id)
    try:
        description = await handle.describe()
        if getattr(description, "workflow_type", None) == "InteractiveRun":
            raise Refusal("use Close session for an interactive conversation")
        if description.status != WorkflowExecutionStatus.RUNNING:
            raise NotWaiting("run %s has closed" % run_id)
        await end(handle)
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            raise NotWaiting("run %s has closed, or never existed" % run_id) from error
        raise


ALL_RUNS = "WorkflowType IN ('FeatureRun', 'InteractiveRun')"
# One page owns each run: the open ones are always in the first page, the rest are paged on their
# own, so none is listed twice and none is left showing a state it has since left.
OPEN_RUNS = ALL_RUNS + " AND ExecutionStatus = 'Running'"
CLOSED_RUNS = ALL_RUNS + " AND ExecutionStatus != 'Running'"


def _listed(execution):
    return {"run_id": execution.id, "execution": execution.status.name if execution.status else None,
            **({"mode": "interactive"} if getattr(execution, "workflow_type", None) == "InteractiveRun" else {}),
            "started": execution.start_time.isoformat() if execution.start_time else None,
            "closed": execution.close_time.isoformat() if execution.close_time else None,
            "task_queue": execution.task_queue or None}


async def runs(client, limit=200, cursor=None):
    """A page of the runs Temporal holds, newest first, as `(runs, cursor)`.

    Every open run is in the first page, however old — a run waiting for the operator must never
    fall off the list — and the finished ones are paged separately, `limit` at a time, so the whole
    of Temporal's retained history is reachable and no run is ever in two pages.
    """
    found = {}
    if cursor is None:
        async for execution in client.list_workflows(OPEN_RUNS):
            found[execution.id] = _listed(execution)
    page = client.list_workflows(CLOSED_RUNS, page_size=limit, next_page_token=cursor)
    read = 0
    async for execution in page:
        found.setdefault(execution.id, _listed(execution))
        read += 1
        if read >= limit:
            break
    listed = sorted(found.values(), key=lambda run: run["started"] or "", reverse=True)
    # A token only where the page was full: the last page of history ends the listing.
    return listed, (page.next_page_token or None) if read >= limit else None


async def review_diff(client, run_id, offset=0, base=None, tree=None, file=None, files_from=None, alignment=None):
    """The run's change as its target host's git reads it (`worktrees.review_diff`): the change now, or the
    snapshot `base` and `tree` name, from `offset` bytes into its patch — or its file list from `files_from`, or
    its one `file`. The change now is read against the commit of its base the run stands on, where it recorded
    one: what the run adds to that base, whatever git holds in its worktree meanwhile. A snapshot is read from
    the run's repository once its worktree is gone. A read naming what that git cannot read is refused, saying
    why."""
    current = await readable_status(client, run_id)
    if current is None:
        raise NotWaiting("no run %r" % run_id)
    path = current["state"].get("worktree_path")
    if not path:
        raise Refusal("run %s has no worktree yet" % run_id)
    await preflight(client, queues(current["workflow_queue"], current["queue"]))
    if base is None and tree is None:
        base = current["state"].get("base_tip")
        if not base:
            raise Refusal('the run has no recorded working base; cannot determine its worktree-only change')
    named = {key: value for key, value in (("base", base), ("tree", tree), ("file", file), ("files_from", files_from),
                                          ('alignment', alignment))
             if value is not None}
    try:
        # On the run's own workflow queue: its own stack's worker reads its change.
        result = await client.execute_workflow(
            WF.ReviewDiff.run, dict(named, worktree_path=path, repo_path=current["state"].get("repo_path"),
                                    queue=current["queue"], offset=offset),
            id="diff-%s-%s" % (run_id, os.urandom(4).hex()), task_queue=current["workflow_queue"],
            execution_timeout=datetime.timedelta(minutes=5))
        if alignment is not None and (result.get('alignment') != alignment or result.get('aligned_from') != base):
            raise Refusal('the target worker did not confirm scoped milestone comparison; gracefully reload its code before copying')
        return result
    except WorkflowFailureError as error:
        cause = _workflow_cause(error)
        if isinstance(cause, ApplicationError) and cause.type == "ChangeRefused":
            raise Refusal(cause.message) from error
        raise


async def resolve_operator_notes(client, run_id, execution_id, refs):
    """Resolve only the referenced accepted answers of this exact execution, checking original text hashes."""
    if (not isinstance(refs, list) or not refs or any(not isinstance(ref, dict) or
            set(ref) != {"stop", "phase", "action", "role", "sha256"} or
            not isinstance(ref["stop"], str) or not ref["stop"].startswith(run_id + ":") or
            ref["action"] not in ("guide", "revise", "approve") or
            not isinstance(ref["sha256"], str) or len(ref["sha256"]) != 64 for ref in refs)):
        raise Refusal("invalid operator-note history references; no agent started")
    expected = {ref["stop"]: ref for ref in refs}
    if len(expected) != len(refs):
        raise Refusal("duplicate operator-note history references; no agent started")
    found = {}
    handle = client.get_workflow_handle(run_id, run_id=execution_id)
    async for event in handle.fetch_history_events():
        if not event.HasField("workflow_execution_update_accepted_event_attributes"):
            continue
        request = event.workflow_execution_update_accepted_event_attributes.accepted_request
        if request.input.name != "answer":
            continue
        answer = (await client.data_converter.decode(request.input.args.payloads))[0]
        ref = expected.get(answer.get("stop"))
        if ref is None:
            continue
        text = answer.get("text")
        if (not isinstance(text, str) or answer.get("action") != ref["action"] or
                answer.get("role") != ref["role"] or
                hashlib.sha256(text.encode("utf-8")).hexdigest() != ref["sha256"]):
            raise Refusal("operator-note history does not match its recorded reference; no agent started")
        found[ref["stop"]] = dict({key: ref[key] for key in ("stop", "phase", "action", "role")}, text=text)
        if len(found) == len(expected):
            return [found[ref["stop"]] for ref in refs]
    raise Refusal("accepted operator-note history is incomplete; no agent started")


async def history(client, run_id):
    """What the run's Temporal history holds that its status does not: each turn that completed — its stage,
    episode, round, when a worker took it and when it ended, and for a review the tree it judged — and each
    answer the run accepted, with its words, when, and the phase of the step it answered. None when Temporal
    holds no such run.

    A turn's start is its started event's time — when a worker took it, which Temporal records as such even
    though it writes that event only once the step ends — never when it was queued. A review's tree is the one
    its result names — `judged_tree`, or for a pass `assessed_tree` or `verified_tree` — and a review whose
    result names none has none; the work that makes a build final names the one it left, `final_tree` — or
    `closeout_tree`, as the first closeouts named it. An answer is the `answer:<stop-id>` Update the workflow
    accepted, as its accepted event recorded the request; one its validator refused never entered the history.
    The asynchronous `answer_merge` also requires its matching successful completion: its Git admission can
    still refuse after Temporal accepts the request. Update IDs correlate both events across server versions.
    Its phase is the one of the last role turn begun before it, failed or not, and it comes `after` the last turn
    completed before it, by its key `stage:episode:round` — the transcript's order is the history's own, never one
    read from clocks. Each engineer turn carries its `change` (`_changes`), which begins from the commit the
    run's worktree was made at and, each time its base was brought into that worktree, from the tree that left
    there — both as those steps recorded them."""
    def at(event):
        return event.event_time.ToDatetime(tzinfo=datetime.timezone.utc).isoformat()

    async def decoded(payloads):
        return (await client.data_converter.decode(payloads))[0]

    turns, answers, scheduled, started, phase = [], [], {}, {}, None
    attempts = {}
    trace_id = None
    steps, began, came = {}, None, []
    checkpoints, captures, merge_updates = {}, {}, {}
    try:
        async for event in client.get_workflow_handle(run_id).fetch_history_events():
            if event.HasField("activity_task_scheduled_event_attributes"):
                attributes = event.activity_task_scheduled_event_attributes
                if attributes.activity_type.name in WF.ROLE_ACTIVITIES:
                    args = await decoded(attributes.input.payloads)
                    scheduled[event.event_id] = (args, at(event))
                    state = args["state"]
                    attempts[event.event_id] = {"activity_id": attributes.activity_id,
                        "stage": args["stage"], "role": stages.STAGE_ROLE.get(args["stage"]),
                        "episode": state.get("episode", 1), "round": state.get("round", 0) + 1,
                        "queued": at(event), "started": None, "ended": None, "status": "queued"}
                    role = ((args.get("policy") or {}).get("roles") or {}).get(stages.STAGE_ROLE.get(args["stage"]))
                    if role:
                        attempts[event.event_id]["agent"] = {key: role[key] for key in ("agent", "kind", "brain") if key in role}
                    phase = args["state"].get("phase") or phase
                elif attributes.activity_type.name == "review_checkpoint":
                    captures[event.event_id] = await decoded(attributes.input.payloads)
                elif attributes.activity_type.name in ("create_worktree", "reconcile", "open_run"):
                    steps[event.event_id] = attributes.activity_type.name
            elif event.HasField("activity_task_started_event_attributes"):
                key = event.activity_task_started_event_attributes.scheduled_event_id
                started[key] = at(event)
                if key in attempts:
                    attempts[key].update(started=at(event), status="running")
            elif event.HasField("activity_task_completed_event_attributes"):
                attributes = event.activity_task_completed_event_attributes
                if attributes.scheduled_event_id in scheduled:
                    attempts[attributes.scheduled_event_id].update(ended=at(event), status="completed")
                    args, queued = scheduled.pop(attributes.scheduled_event_id)
                    result, state = await decoded(attributes.result.payloads), args["state"]
                    turn = {"stage": args["stage"], "episode": state.get("episode", 1),
                            "round": state.get("round", 0) + 1,
                            "started": started.get(attributes.scheduled_event_id, queued), "ended": at(event)}
                    tree = (result.get("judged_tree") or result.get("assessed_tree") or result.get("verified_tree")
                            or result.get("final_tree") or result.get("closeout_tree"))
                    if tree:
                        turn["tree"] = tree
                    if 'todo_closeout' in result:
                        turn['todo_closeout'] = result['todo_closeout']
                    turns.append(turn)
                elif attributes.scheduled_event_id in captures:
                    capture = captures.pop(attributes.scheduled_event_id)
                    checkpoints[capture["stop"]] = await decoded(attributes.result.payloads)
                elif attributes.scheduled_event_id in steps:
                    result = await decoded(attributes.result.payloads)
                    step = steps.pop(attributes.scheduled_event_id)
                    if step == "create_worktree":
                        began = result.get("base_tip")
                    elif step == "open_run":
                        trace_id = (result or {}).get("trace_id")
                    elif result.get("moved") and result.get("tree"):
                        came.append((len(turns), result["tree"]))
            elif any(event.HasField("activity_task_%s_event_attributes" % name)
                     for name in ("failed", "timed_out", "canceled")):
                for name in ("failed", "timed_out", "canceled"):
                    field = "activity_task_%s_event_attributes" % name
                    if event.HasField(field):
                        key = getattr(event, field).scheduled_event_id
                        if key in attempts:
                            attempts[key].update(ended=at(event), status=name)
                        if key in captures:
                            capture = captures.pop(key)
                            checkpoints[capture["stop"]] = {"unavailable": "checkpoint activity " + name}
            elif event.HasField("workflow_execution_update_accepted_event_attributes"):
                request = event.workflow_execution_update_accepted_event_attributes.accepted_request
                if request.input.name in ("answer", "answer_merge"):
                    answer = await decoded(request.input.args.payloads)
                    row = {"stop": answer.get("stop"), "action": answer.get("action"),
                           "role": answer.get("role"), "text": answer.get("text"), "at": at(event),
                           "phase": phase, "after": _turn_key(turns[-1]) if turns else None}
                    if request.input.name == "answer":
                        answers.append(row)
                    else:
                        # The async Merge Update can still fail its Git admission after acceptance.
                        if request.meta.update_id:
                            merge_updates[request.meta.update_id] = row
            elif event.HasField("workflow_execution_update_completed_event_attributes"):
                attributes = event.workflow_execution_update_completed_event_attributes
                row = merge_updates.pop(attributes.meta.update_id, None)
                if row is not None and attributes.outcome.HasField("success"):
                    answers.append(row)
    except RPCError as error:
        if error.status == RPCStatusCode.NOT_FOUND:
            return None
        raise
    _changes(turns, began, came)
    boundaries = [dict({key: answer.get(key) for key in ("stop", "action", "role", "at", "phase", "after")},
                       **checkpoints.get(answer["stop"], {"unavailable": "no checkpoint was recorded"}))
                  for answer in answers]
    return {"turns": turns, "answers": answers, "attempts": list(attempts.values()), "trace_id": trace_id,
            "review": {"initial": began, "boundaries": boundaries}}


async def review_milestone(client, run_id, first, last):
    """One exact endpoint diff; a current sample keeps its baseline and execution stage throughout the read."""
    current = await readable_status(client, run_id) if last == "current" else None
    record = await history(client, run_id)
    if record is None:
        raise Refusal("no run %r" % run_id)
    review = record["review"]
    endpoints = [{"stop": "start", "tree": review["initial"], "basis": review["initial"]}] + review["boundaries"]
    keys = [row["stop"] for row in endpoints] + ["current"]
    if first not in keys[:-1] or last not in keys or keys.index(first) >= keys.index(last):
        raise Refusal("select review checkpoints in their recorded order")
    start = endpoints[keys.index(first)]
    def checked(endpoint, name):
        if endpoint.get("unavailable") or not endpoint.get("tree"):
            raise Refusal(name + " unavailable: " + (endpoint.get("unavailable") or "no recorded tree"))
        if not endpoint.get("basis"):
            raise Refusal(name + " has no recorded base")

    checked(start, "starting checkpoint")
    if last == "current":
        def identity(status):
            if not status:
                return None
            state = status.get("state", {})
            return (status.get("stop"), state.get("current"), state.get("base_tip"),
                    state.get("worktree_path"), state.get("repo_path"), status.get("queue"))

        state = (current or {}).get("state", {})
        if (not state.get("worktree_path") or not (current.get("stop") or
                (state.get("current") or {}).get("role") in ("engineer", "architect"))):
            raise Refusal("current milestone needs a role or operator stop; read again after the transition")
        if not state.get("base_tip"):
            raise Refusal("the current run has no recorded base")
        base_updated = start["basis"] != state.get("base_tip")
        scope = {'alignment': {'from': start['basis'], 'to': state['base_tip']}} if base_updated else {}
        read = await review_diff(client, run_id, base=start["tree"], **scope)
        after = await readable_status(client, run_id)
        described = await execution(client, run_id)
        if (identity(after) != identity(current) or read.get('aligned_from', read.get("base")) != start["tree"] or
                not described or described["execution"] != "RUNNING"):
            raise Refusal("the run moved during this snapshot; read it again")
    else:
        end = endpoints[keys.index(last)]
        checked(end, "ending checkpoint")
        base_updated = start["basis"] != end["basis"]
        scope = {'alignment': {'from': start['basis'], 'to': end['basis']}} if base_updated else {}
        read = await review_diff(client, run_id, base=start["tree"], tree=end["tree"], **scope)
    return dict(read, review_range={"from": keys.index(first), "through": keys.index(last),
                                   "current": current is not None, "base_updated": base_updated})


async def timings(client, run_id):
    """Observed role attempts, including failures and the actual start of a currently executing activity."""
    record = await history(client, run_id)
    if record is None:
        return None
    described = await client.get_workflow_handle(run_id).describe()
    pending = {item.activity_id: item for item in described.raw_description.pending_activities}
    for row in record["attempts"]:
        active = pending.get(row["activity_id"])
        if active is not None and active.HasField("last_started_time"):
            row.update(started=active.last_started_time.ToDatetime(tzinfo=datetime.timezone.utc).isoformat(), status="running")
        elif row["ended"] is None and described.status != WorkflowExecutionStatus.RUNNING:
            row["status"] = "interrupted"
    return dict(_listed(described), attempts=record["attempts"], trace_id=record.get("trace_id"))


def _turn_key(turn):
    return "%s:%d:%d" % (turn["stage"], turn["episode"], turn["round"])


def _changes(turns, began=None, came=()):
    """Give each engineer turn the change the reviews around it judged: from the tree the last review before it
    recorded — before any, the commit the run began from (`began`; `base` None for a run that recorded none, read
    then as its worktree's last commit) — to the tree the first review after it recorded, with the turns it holds.
    Where the run's base was brought into its worktree (`came`: after how many turns, and the tree that left), the
    next change starts from that tree: the base's own commits are no turn's change.
    Engineer turns with a review between them that recorded no tree cannot be told apart, so
    their change is one, given to the last of them, which the others point to (`with`); never the same change twice.
    A turn no review has judged since is `pending`; one only reviews that recorded no tree have judged, `unrecorded`.
    The turn that makes a build final has no review after it and records the tree it left itself: its change is
    from the tree the last review recorded to that one — what the operator alone judges — and it moves no later
    turn's start, since a change sent back is reopened to the tree that review judged."""
    base, waiting, judged, came = began, [], set(), list(came)
    for at, turn in enumerate(turns):
        while came and came[0][0] <= at:
            # Turns no review's tree had judged before the base came in cannot be told from it.
            for each in waiting:
                each["change"] = {"unrecorded": True}
            waiting, judged, base = [], set(), came.pop(0)[1]
        if stages.STAGE_ROLE.get(turn["stage"]) == "engineer" and turn.get("tree"):
            turn["change"] = {"base": base, "tree": turn["tree"], "turns": [_turn_key(turn)]}
        elif stages.STAGE_ROLE.get(turn["stage"]) == "engineer":
            waiting.append(turn)
        elif turn["stage"] in stages.REVIEWS and turn.get("tree"):
            if waiting:
                last = _turn_key(waiting[-1])
                waiting[-1]["change"] = {"base": base, "tree": turn["tree"],
                                         "turns": [_turn_key(each) for each in waiting]}
                for each in waiting[:-1]:
                    each["change"] = {"with": last}
            waiting, judged, base = [], set(), turn["tree"]
        elif turn["stage"] in stages.REVIEWS:
            judged.update(_turn_key(each) for each in waiting)
    for turn in waiting:
        turn["change"] = {"unrecorded": True} if _turn_key(turn) in judged else {"pending": True}


def not_kept(listed, status, removal=None):
    """Why a run has no work of its own to remove, or None when it has: the one rule the page, the
    worktree view and the removal itself read. `removal` is how the removal of it went, if one ran."""
    state = (status or {}).get("state") or {}
    if listed is None:
        return "no run %r" % ((status or {}).get("state") or {}).get("run_id")
    if listed["execution"] == "RUNNING":
        return "run %s is still open: stop it first, and its worktree and branch stay for you" % listed["run_id"]
    if state.get("status") in ("MERGED", "DISCARDED"):
        return "run %s was %s, so nothing of it was kept" % (listed["run_id"], state["status"].lower())
    if not state.get("worktree_path"):
        return "run %s never made a worktree" % listed["run_id"]
    if removal == "COMPLETED":
        return "run %s's worktree and branch were removed already" % listed["run_id"]
    return None


def cleanup(listed, status, removal=None):
    """Where a rejected run's cleanup stands, from two facts that exist — the run's own ending and how the
    removal of its work went: "removing" while that removal runs, "required" while it still keeps work no
    removal is taking, None once nothing of it is left. None too for a run that was not rejected, and for
    one whose status cannot be read."""
    if ((status or {}).get("state") or {}).get("status") != "REJECTED":
        return None
    if removal == "RUNNING":
        return "removing"
    return "required" if not_kept(listed, status, removal) is None else None


async def removal(client, run_id):
    """How the removal of what `run_id` kept went — its workflow's status — or None if none ran."""
    removed = await execution(client, "remove-%s" % run_id)
    return removed and removed["execution"]


async def matches_worktree(client, current, displayed):
    """Compare the recorded and displayed paths on the same execution host."""
    current = current or {}
    state = current.get("state") or {}
    if not isinstance(displayed, dict) or state.get("target") not in ("windows", "wsl"):
        return False
    if displayed.get("target") != state["target"] or not current.get("queue") or displayed.get("queue") != current["queue"]:
        return False
    path, recorded = displayed.get("path"), state.get("worktree_path")
    path_module = ntpath if state["target"] == "windows" else posixpath
    if not all(isinstance(item, str) and path_module.isabs(item) for item in (path, recorded)):
        return False
    path, recorded = path_module.normpath(path), path_module.normpath(recorded)
    if path == recorded:
        return True
    if path_module is not ntpath or ntpath.normcase(path) != ntpath.normcase(recorded):
        return False
    # Git can canonicalize a Windows path's case, and Windows can also store distinct case variants.
    try:
        checked = await _worktree_view(client, {"worktree_identity": [recorded, path], "queue": current["queue"]},
                                      "worktree-identity", current["workflow_queue"], timeout=READ)
    except (WorkflowFailureError, RPCError) as error:
        raise Refusal("The execution worker could not verify this worktree. Refresh and try again.") from error
    return checked.get("same_worktree") is True


async def remove_worktree(client, run_id, *, displayed=None):
    """Remove what a closed run kept — its worktree, its branch and the worktree's environment — through
    its target host's own git, as a discard removes them; refused as `not_kept` says. A git side effect
    of the run still running on its host — a terminated run's merge goes on — refuses it there."""
    listed = await execution(client, run_id)
    if listed is None:
        raise NotWaiting("no run %r" % run_id)
    if listed.get("mode") == "interactive":
        raise NothingKept("an interactive session does not own its checkout")
    if listed["execution"] == "RUNNING":
        raise Refusal(not_kept(listed, None))
    current = await readable_status(client, run_id)
    if displayed is not None and not await matches_worktree(client, current, displayed):
        raise Refusal("The displayed worktree does not match this run. Refresh the repository's worktrees.")
    reason = not_kept(listed, current, await removal(client, run_id))
    if reason:
        raise NothingKept(reason)
    state = current["state"]
    await preflight(client, queues(current["workflow_queue"], current["queue"]))
    try:
        return await client.execute_workflow(
            WF.RemoveWorktree.run, {"state": {key: state[key] for key in ("run_id", "repo_path", "worktree_path")},
                                    "queue": current["queue"], "waits": TAKEN.total_seconds()},
            id="remove-%s" % run_id, task_queue=current["workflow_queue"],
            id_conflict_policy=WorkflowIDConflictPolicy.FAIL, execution_timeout=REMOVAL)
    except WorkflowAlreadyStartedError as error:
        raise Refusal("run %s's worktree is being removed already" % run_id) from error
    except WorkflowFailureError as error:
        # Its host's git refused, and says why: nothing is retried, as with every git side effect.
        cause = _workflow_cause(error)
        if isinstance(cause, StepTimeout) and cause.type == TimeoutType.SCHEDULE_TO_START:
            raise Refusal("run %s's worktree was not removed: no %s worker took the removal; %s, then remove it"
                          % (run_id, host_of(current["queue"]), START_WORKERS)) from error
        raise Refusal("run %s's worktree was not removed: %s" % (run_id, getattr(cause, "message", cause))) from error


async def _worktree_view(client, args, kind, workflow_queue, *, timeout=None):
    try:
        return await client.execute_workflow(
            WF.WorktreeView.run, args, id="%s-%s" % (kind, os.urandom(6).hex()), task_queue=workflow_queue,
            execution_timeout=timeout)
    except WorkflowFailureError as error:
        cause = _workflow_cause(error)
        if isinstance(cause, ApplicationError) and cause.type == "Refused":
            raise Refusal(cause.message) from error
        raise


async def worktrees_of(client, repo=None, settings_path=None, check=True, *, descriptors=None, settings=None, run_id=None):
    """Every worktree of a repository and whether it is merged, read by its target host's git."""
    if run_id:
        current = await (readable_status(client, run_id) if check else status(client, run_id))
        state = current and current["state"]
        if not state or not all(state.get(key) for key in ("repo_path", "base_branch", "worktree_root", "target")):
            raise Refusal("This run has no recorded repository to inspect.")
        selected = {"id": state["repo"], "path": state["repo_path"], "target": state["target"],
                    "base_branch": state["base_branch"], "remote": state.get("remote"),
                    "worktree_root": state["worktree_root"]}
        queue, workflow_queue = current["queue"], current["workflow_queue"]
        root = state["worktree_root"]
    else:
        pol = settings or S.load(settings_path)
        selected = repos.select(repo, descriptors)
        queue, workflow_queue = policy_mod.queue(pol, selected["target"]), policy_mod.workflow_queue(pol)
        root = pol["targets"][selected["target"]]["worktree_root"]
    if check:
        await preflight(client, queues(workflow_queue, queue))
    view = await _worktree_view(client, {"repository": selected, "queue": queue,
                                        "worktree_root": root}, "worktrees", workflow_queue)
    return selected, dict(view, target_queue=queue)


async def landing_options(client, run_id=None, repo=None, check=True, settings=None, *, selected=None, descriptors=None):
    """Ask the target host for landing facts; dropdown reads never fetch or mutate Git."""
    if run_id:
        current = await (readable_status(client, run_id) if check else status(client, run_id))
        if not current or not current["state"].get("base_tip"):
            raise Refusal("this run has no recorded base for destination discovery")
        queue, workflow_queue = current["queue"], current["workflow_queue"]
        args = {"merge_state": current["state"], "queue": queue}
    else:
        settings = settings or S.load()
        selected = selected or repos.select(repo, descriptors)
        queue, workflow_queue = policy_mod.queue(settings, selected["target"]), policy_mod.workflow_queue(settings)
        args = {"repository": selected, "queue": queue, "landing_preview": True,
                "worktree_root": settings["targets"][selected["target"]]["worktree_root"]}
    if check:
        await preflight(client, queues(workflow_queue, queue))
    view = await _worktree_view(client, args, "landing", workflow_queue)
    return view if run_id else dict(view, repository_revision=repos.repository_revision(selected))


async def skill_catalog(client, repo=None, run_id=None, *, descriptors=None, settings=None):
    """Read native roots on the selected execution host; never scan the Workbench's unrelated checkout."""
    skill_root = None
    if run_id:
        current = await readable_status(client, run_id)
        initial = await started(client, run_id)
        if not current or not initial:
            raise Refusal("this run's original repository and policy cannot be read")
        selected, configured = initial["repository"], initial["policy"]
        skill_root = current["state"].get("worktree_path")
        engineer = (current.get("configuration") or {}).get("engineer")
        if engineer:
            configured = dict(configured, roles=dict(configured["roles"], engineer=engineer))
        queue, workflow_queue = current["queue"], current["workflow_queue"]
    else:
        settings = settings or S.load()
        selected, configured = repos.select(repo, descriptors), S.run_policy(settings)
        queue, workflow_queue = policy_mod.queue(settings, selected["target"]), policy_mod.workflow_queue(settings)
    await preflight(client, queues(workflow_queue, queue))
    result = await _worktree_view(client,
        {"repository": selected, "queue": queue, "skill_catalog": True,
         **({"skill_root": skill_root} if skill_root else {}),
         "worktree_root": configured["targets"][selected["target"]]["worktree_root"]},
        "skills", workflow_queue)
    if result.get("version") != 1 or not isinstance(result.get("skills"), dict):
        raise Refusal("the target worker needs a graceful reload before it can list repository skills")
    return dict(result, roles={role: adapters.kind_name(adapters.for_role(value)) for role, value in configured["roles"].items()},
                stage_skills=configured.get("stage_skills") or {})
