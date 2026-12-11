"""Everything a run does to the world, on its target host: resolve, worktree, roles, merge, trace.

Each activity runs on the task queue of the run's target host, so the host's own git,
agent executables, provider stores and paths are the ones used. The
workflow sends a compact state and receives only explicit results; it never sees a
transcript.

Temporal would retry an activity without limit by default. A role-run and every git
side effect run once instead: a failure stops the run for the
operator, and the operator's Continue is the only way anything runs again.
"""
import asyncio
import concurrent.futures
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time

from temporalio import activity
from temporalio.exceptions import ApplicationError, CancelledError, is_cancelled_exception

from app.agents import adapters
from app.application import client as runs
from app.agents import launch
from app.agents import nodes as N
from app.foundation import paths
from app.foundation import policy as P
from app.foundation import stages
from app.foundation import landing
from app.foundation import closeout
from app.workspace import repos
from app.orchestration import routing
from app.observability import telemetry as T
from app.agents import terminal
from app.agents import trust
from app.workspace import worktrees as W


# An agent's git can neither push nor reach any remote. The rewrite covers every
# remote without its own push URL and cannot be undone with `git -c`; refusing every
# transport also covers a remote with a push URL. `GIT_ALLOW_PROTOCOL` names the only
# transports allowed and takes precedence over the `protocol.allow` configuration, so
# a deliberate `git -c protocol.allow=always` no longer lifts the refusal; the value
# is a protocol name that does not exist, which allows none. Local work — `status`,
# `diff`, `log`, `add`, `commit` — is unaffected, all measured.
AGENT_GIT = {"GIT_CONFIG_COUNT": "2",
             "GIT_CONFIG_KEY_0": "url.orchestration-push-blocked:.pushInsteadOf",
             "GIT_CONFIG_VALUE_0": "",
             "GIT_CONFIG_KEY_1": "protocol.allow",
             "GIT_CONFIG_VALUE_1": "never",
             "GIT_ALLOW_PROTOCOL": "orchestration-none"}
# Set for this worker only: inherited, they would point an agent's tools at the
# environment the worker itself imports from.
WORKER_ONLY = ("UV_PROJECT_ENVIRONMENT", "VIRTUAL_ENV")


class GitViolation(RuntimeError):
    """A role changed what only the controller may: HEAD, the run's branch or what is staged."""
    error_type = "git_violation"


class CloseoutViolation(RuntimeError):
    """A closeout that is not one: it changed what the architect's `PASS` accepted, it left the todo
    unclosed, or no tree the architect verified is there to close out."""
    error_type = "closeout_violation"


def run_dir(run_id):
    return os.path.join(paths.RUNTIME_ROOT, run_id)


def agent_env(extra):
    """An agent's environment: the worker's, less what is the worker's alone and every marker a session of
    any kind leaves — never only the agent's own kind's, so no agent runs as a child of a session it was
    started from — with its git kept from any remote, and what its kind adds for tracing."""
    names, prefixes = adapters.session_markers()
    env = {key: value for key, value in os.environ.items()
           if key not in WORKER_ONLY and key not in names and not key.startswith(prefixes)}
    env.update(AGENT_GIT)
    env.update(extra or {})
    return env


def bound(policy):
    """The kinds a run's roles run, each once, whichever shape its policy has."""
    found = []
    for role in policy["roles"].values():
        adapter = adapters.for_role(role)
        if adapter not in found:
            found.append(adapter)
    return found


def holds_skill(folder):
    """Whether `folder` holds a skill: the folder its `SKILL.md` is in."""
    return os.path.isfile(os.path.join(folder, "SKILL.md"))


def _answer(adapter, name, *args):
    """What an optional part of a kind's contract answers, or None when the kind has none."""
    part = getattr(adapter, name, None)
    return part(*args) if part is not None else None


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _failure(exc):
    """The failure the workflow stops on: its class and message, and never retried."""
    return ApplicationError("%s: %s" % (N.error_type(exc), exc), type=type(exc).__name__,
                            non_retryable=True)


def _merge_pins(state):
    pins = dict(state.get("merge_pins") or {})
    remote = state.get("remote")
    # An older run may already hold its original remote's pre-role evidence.
    if remote and state.get("remote_id") and state.get("prepush_id"):
        pins.setdefault(remote, {"endpoint": state["remote_id"], "gate": state["prepush_id"]})
    return pins


# A step cut short from outside that is not known to be its run's Stop: its worker stopped under it, or
# Temporal no longer knows it — its run force-terminated, or the step unheard past its heartbeat timeout.
LOST = "lost"
LOST_MESSAGE = ("its worker stopped under it, or Temporal no longer knows it: its run was force-terminated, "
                "or it went unheard past its heartbeat timeout")


def _cut_short(stopped):
    """How a step was cut short from outside: "stopped" when its run's Stop reached it — Temporal's
    cancellation, or `stopped`, the Stop's cleanup on this host having ended its agent first — LOST when
    anything else did, None when it failed on its own. Temporal's "no longer known" alone says nothing
    of a Stop: a run that timed out its step goes on, and so the step is lost."""
    try:
        details = activity.cancellation_details()
    except RuntimeError:                            # called outside an activity
        details = None
    if stopped or (details and details.cancel_requested):
        return "stopped"
    return LOST if details else None


class Activities:
    """The activities of one host, with the seams tests replace: execution, git, repositories, trace."""

    def __init__(self, runner=terminal.run_turn, git=W, repositories=repos, telemetry=T.resolve, which=shutil.which,
                 holds_skill=holds_skill):
        self.runner = runner
        self.git = git
        self.repositories = repositories
        # What this host has installed: an agent's program, a skill's folder.
        self.which = which
        self.holds_skill = holds_skill
        self._telemetry = telemetry
        self._client = None
        self._resolved = False
        # Which runs' git a side effect is changing on this host now. Termination closes a run but not
        # the merge or discard its host is running, and what the run kept is never removed under it.
        self._git_lock = threading.Lock()
        self._git_busy = {}
        # The runs a Stop ended on this host, marked by its cleanup before it ends their agents: a step
        # those agents' end cuts short was stopped, and did not fail.
        self._stopped = set()
        self._workflow_client = self._workflow_loop = None

    def bind(self, client, loop):
        """Read accepted history through this worker's own Temporal connection and event loop."""
        self._workflow_client, self._workflow_loop = client, loop

    @contextlib.contextmanager
    def _git_step(self, run_id, what):
        """Hold the run's worktree for one git side effect; one already under way refuses this one."""
        with self._git_lock:
            if run_id in self._git_busy:
                raise ApplicationError("run %s's worktree is busy: its %s is still running on this host"
                                       % (run_id, self._git_busy[run_id]), type="Busy", non_retryable=True)
            self._git_busy[run_id] = what
        try:
            yield
        finally:
            with self._git_lock:
                self._git_busy.pop(run_id, None)

    def all(self):
        return [self.prepare, self.prepare_named, self.create_worktree, self.open_run, self.open_phase, self.run_role,
                self.run_role_with_operator_context, self.run_role_with_operator_history, self.run_role_with_todo_closeout,
                self.record_stop, self.record_answer, self.finish_trace, self.reconcile, self.reopen, self.merge,
                self.discard,
                self.worktree_view, self.review_diff, self.review_checkpoint, self.work_tree, self.adopt_todo_name,
                self.validate_merge_choice, self.interactive_terminal]

    @activity.defn
    def interactive_terminal(self, args):
        if args["operation"] == "probe":
            return {"interactive_version": 2 if args.get("version") == 2 else 1}
        run_id = args["run_id"]
        if not re.fullmatch(r"interactive-[0-9a-f]{32}", run_id):
            raise ApplicationError("invalid interactive run identity", non_retryable=True)
        owner = None
        try:
            if args["operation"] == "close":
                terminal.close_interactive(run_id)
                basis = args.get("basis")
                if basis:
                    try:
                        current = W.guard(basis["workspace"], basis["branch"])
                    except (OSError, W.GitError):
                        return {"detail": "Session closed. The checkout's Git state could not be verified."}
                    if current != basis["guard"]:
                        return {"detail": "Session closed. The branch, HEAD, merge state or index changed during it."}
                return {}
            if args["operation"] == "resume" and not args.get("session"):
                return terminal.recover_interactive(run_id)
            owner = terminal.open_terminal(run_id, "engineer")
            info = activity.info() if activity.in_activity() else None
            deadline = float("inf")
            if info:
                expires = [since.timestamp() + timeout.total_seconds()
                           for since, timeout in ((info.started_time, info.start_to_close_timeout),
                                                  (info.scheduled_time, info.schedule_to_close_timeout)) if timeout]
                if expires:
                    deadline = time.monotonic() + min(expires) - time.time()

            def timely():
                if info and activity.is_cancelled():
                    raise CancelledError("interactive startup was cancelled")
                if time.monotonic() >= deadline:
                    raise launch.ExecutorError("interactive startup passed its activity deadline")

            timely()
            repo = args["repository"]
            path = repo["path"]
            selected = args.get("workspace") or path
            if repo["target"] == "windows":
                path, selected = (repos.windows_path(value) or value for value in (path, selected))
            if not (os.path.isabs(path) and os.path.isabs(selected)):
                raise repos.Refused("choose an absolute workspace path on the execution host")
            workspace = os.path.realpath(selected, strict=True)
            if args.get("basis") and not os.path.samefile(workspace, args["basis"]["workspace"]):
                raise repos.Refused("the selected workspace now points to a different checkout")
            top = W.git(workspace, "rev-parse", "--show-toplevel", timeout=10).stdout.strip()
            common = [W.git(value, "rev-parse", "--path-format=absolute", "--git-common-dir", timeout=10).stdout.strip()
                      for value in (path, workspace)]
            if not os.path.samefile(workspace, top) or not os.path.samefile(*common):
                raise repos.Refused("the selected workspace must be an existing checkout of this repository")
            branch = W.git(workspace, "symbolic-ref", "--quiet", "--short", "HEAD", check=False, timeout=10)
            if branch.returncode not in (0, 1):
                raise repos.Refused("the selected checkout's branch could not be verified")
            for candidate in {os.path.basename(workspace), branch.stdout.strip()}:
                if re.fullmatch(r"[\w-]{1,160}-[0-9a-f]{8}", candidate):
                    native = asyncio.run_coroutine_threadsafe(runs.execution(self._workflow_client, candidate),
                                                             self._workflow_loop).result(10)
                    if (native and native.get("mode") != "interactive") or candidate == branch.stdout.strip() == os.path.basename(workspace):
                        raise repos.Refused("this checkout belongs to an automated run")
            role = args["role"]
            adapter = adapters.for_role(role)
            skill = args["skill"]
            if not any(self.holds_skill(folder) for folder in adapter.skill_folders(skill, workspace)):
                raise repos.Refused("the architect skill is unavailable in this workspace or on its execution host")
            trust.ensure(path, [adapters.kind_name(adapter)])
            basis = {"workspace": workspace, "repo_path": path, "guard": W.guard(workspace, branch.stdout.strip()),
                     "branch": branch.stdout.strip()}
            if info:
                basis.update(terminal_generation=info.activity_id, terminal_pid=os.getpid())
            private = T.Private()
            try:
                env, settings = agent_env({}), None
                if hasattr(adapter, "configure"):
                    env, settings = adapter.configure(adapters.view(role), env, None, private)
                argv, _ = adapter.command(adapters.view(role), args.get("session"), settings)
                executable = self.which(argv[0])
                if not executable:
                    raise repos.Refused("the configured engineer CLI is not installed on this host")
                argv = adapter.host([executable, *argv[1:]])
                if hasattr(adapter, "in_worktree"):
                    argv = adapter.in_worktree(argv, workspace)
                prompt = ("Follow repository instructions and match the operator's request. Research and explain from evidence. "
                          f"Use the {skill} skill for read-only architectural judgment. Make focused changes when asked and verify them. "
                          "Report results and gaps briefly. Leave Git staging, commits, merges and pushes to the operator.")
                return terminal.open_interactive(
                    run_id, argv, workspace, env, adapter, prompt, args.get("session"), args["timeout_seconds"],
                    private.discard, basis=basis, owner=owner, timely=timely,
                    profile=(args.get("basis") or {}).get("managed_profile"),
                    on_exit=(lambda detail: self._interactive_exit(run_id, info.activity_id, detail)) if info else None)
            except BaseException:
                private.discard()
                raise
        except (repos.Refused, W.GitError, OSError, TimeoutError, launch.ExecutorError, adapters.Refused,
                subprocess.SubprocessError) as exc:
            raise ApplicationError(str(exc), type="InteractiveRefusal", non_retryable=True) from None
        finally:
            if owner is not None:
                terminal.release_interactive_start(owner)

    def _interactive_exit(self, run_id, generation, detail):
        async def report():
            try:
                await self._workflow_client.get_workflow_handle(run_id).signal(
                    "terminal_lost", args=[generation, detail], rpc_timeout=runs.READ)
            except Exception as exc:  # noqa: BLE001 - the worker must still release the terminal
                print(f"Interactive terminal exit could not reach {run_id}: {type(exc).__name__}",
                      file=sys.stderr, flush=True)

        if self._workflow_loop is not None and not self._workflow_loop.is_closed():
            pending = report()
            try:
                asyncio.run_coroutine_threadsafe(pending, self._workflow_loop)
            except RuntimeError:
                pending.close()
                print(f"Interactive terminal exited while the worker stopped: {run_id}", file=sys.stderr, flush=True)

    def client(self):
        if not self._resolved:
            self._client = self._telemetry() if callable(self._telemetry) else self._telemetry
            self._resolved = True
        return self._client

    @activity.defn
    def prepare_named(self, args):
        try:
            prefix = W.short_name(args["short_name"])
            if not re.fullmatch(re.escape(prefix) + r"-[0-9a-f]{8}", args.get("run_id", "")):
                raise ValueError("the run, branch and folder must use the complete approved name and unique suffix")
        except (KeyError, ValueError) as exc:
            raise ApplicationError(str(exc), type="Refused", non_retryable=True) from exc
        return self.prepare(args)

    @activity.defn
    def prepare(self, args):
        """Refuse before any work what this host cannot run: first each bound agent's program, then the
        repository, as this host resolves it, then a skill the run's stages invoke that is not here."""
        selected, policy = args["repository"], args["policy"]
        try:
            kinds = bound(policy)
        except adapters.Refused as exc:
            raise ApplicationError(str(exc), type="Refused", non_retryable=True)
        # The agents' programs are theirs to name; that one is missing is this host's to say, before any git
        # is read, any worktree made or any agent started.
        for program in dict.fromkeys(adapters.executable(role) for role in policy["roles"].values()):
            if not self.which(program):
                raise ApplicationError("%s is not installed on the %s host" % (program, selected["target"]),
                                       type="Refused", non_retryable=True)
        try:
            resolved = self.repositories.resolve(selected, policy["targets"][selected["target"]]["worktree_root"])
        except repos.Refused as exc:
            raise ApplicationError(str(exc), type="Refused", non_retryable=True)
        if resolved.get("remote"):
            # Where that remote leads, taken now, before any role has run in the repository: the run fetches
            # from and pushes to nowhere else, whatever its configuration is made to say meanwhile.
            try:
                resolved["remote_id"] = self.git.remote_id(resolved["repo_path"], resolved["remote"])
                # And what git runs before a push from it — the repository's own gate on what leaves it.
                resolved["prepush_id"] = self.git.prepush_id(resolved["repo_path"])
            except Exception as exc:
                raise _failure(exc) from exc
        if args.get("merge_version") == landing.VERSION:
            resolved["merge_pins"] = self.git.landing_pins(resolved["repo_path"])
            resolved["merge_version"] = landing.VERSION
        # Neither CLI fails a turn whose skill no folder holds — one drops it without a word, the other waits
        # at its prompt until the turn's timeout (measured) — so every skill the run's stages invoke is looked
        # for where its kind finds skills. The run was handed only its flow's stages' skills.
        for stage, binding in sorted((policy.get("stage_skills") or {}).items()):
            adapter = adapters.for_role(policy["roles"][stages.STAGE_ROLE[stage]])
            self._require_skills(adapter, stage, binding, resolved["repo_path"], selected["target"])
        # A CLI's trust dialog asks what starting a run on this repository already answered, and would stop
        # this run's first turn until someone answered it in the page. Best effort; never fails the run.
        trust.ensure(resolved["repo_path"], [adapters.kind_name(adapter) for adapter in kinds])
        return resolved

    def _require_skills(self, adapter, stage, binding, root, target):
        for skill in stages.skill_stack(binding):
            folders = adapter.skill_folders(skill, root)
            if not any(self.holds_skill(folder) for folder in folders):
                raise ApplicationError("the %s stage's skill %s is in none of %s on the %s host"
                                       % (stage, skill, ", ".join(folders), target),
                                       type="Refused", non_retryable=True)

    @activity.defn
    def create_worktree(self, args):
        state = args["state"]
        with self._git_step(state["run_id"], "worktree's creation"):
            try:
                path = self.git.create(state["repo_path"], state["base_branch"], state["worktree_root"],
                                       state["run_id"], state["target"], state.get("lfs_pointers", False),
                                       state.get("remote"), state.get("remote_id"))
                # The commit of its base the run stands on: recorded here, and each time the base is brought
                # in (`reconcile`), so the workflow knows it from what git answered and never asks git itself.
                tip = self.git.started_from(path)
            except Exception as exc:
                raise _failure(exc) from exc
        plan = W.plan_path(state["todo_dir"], state["todo_name"], state["created"], state["task"],
                           name=state.get("short_name"))
        return {"worktree_path": path, "worktree": path, "plan": plan, "todo_path": os.path.join(path, plan),
                "base_tip": tip}

    @activity.defn
    def open_run(self, args):
        state, client = args["state"], self.client()
        trace_id, root = T.open_work_item(client, state)
        ids = dict(state, trace_id=trace_id, trace_root=root)
        # The run's first phase, its flow's first work; a run started before flows began with the plan.
        first = args.get("phase", "plan")
        phase = T.open_phase(client, ids, first)
        T.flush(client)
        return {"trace_id": trace_id, "trace_root": root, "trace_phases": {first: phase}}

    @activity.defn
    def open_phase(self, args):
        client = self.client()
        node = T.open_phase(client, args["state"], args["phase"])
        T.flush(client)
        return {"id": node}

    @activity.defn
    def run_role_with_todo_closeout(self, args):
        """An older target cannot silently execute the completed-only closeout contract."""
        if args['state'].get('closeout_version') != closeout.VERSION:
            raise _failure(N.ContentError('unsupported todo closeout protocol'))
        return (self.run_role_with_operator_history(args) if 'operator_note_refs' in args['state'] else self.run_role(args))

    @activity.defn
    def run_role_with_operator_context(self, args):
        """A distinct activity type prevents older hosts from silently ignoring retained operator input."""
        return self.run_role(args)

    @activity.defn
    def run_role_with_operator_history(self, args):
        """Resolve large retained notes before work, without changing the synchronous role lifecycle."""
        if self._workflow_client is None or self._workflow_loop is None:
            raise _failure(N.ContentError("the worker cannot resolve original operator-note history"))
        state = args["state"]
        if "operator_notes" in state or not state.get("operator_note_refs"):
            raise _failure(N.ContentError("missing or mixed operator-note history references"))
        info = activity.info()
        if state.get("run_id") != info.workflow_id:
            raise _failure(N.ContentError("operator notes belong to another workflow"))
        future = asyncio.run_coroutine_threadsafe(runs.resolve_operator_notes(
            self._workflow_client, info.workflow_id, info.workflow_run_id, state["operator_note_refs"]),
            self._workflow_loop)
        deadline = time.monotonic() + 30
        try:
            while True:
                activity.heartbeat()
                if activity.is_cancelled() or state["run_id"] in self._stopped:
                    raise CancelledError("operator context loading interrupted before work")
                try:
                    notes = future.result(timeout=min(1, max(0, deadline - time.monotonic())))
                    break
                except concurrent.futures.TimeoutError:
                    if future.done() or time.monotonic() >= deadline:
                        raise N.TransportError("operator-note history could not be read within 30 seconds")
            if activity.is_cancelled() or state["run_id"] in self._stopped:
                raise CancelledError("operator context loading interrupted before work")
        except Exception as exc:
            if is_cancelled_exception(exc):
                raise
            raise _failure(exc) from exc
        finally:
            if not future.done():
                future.cancel()
        return self.run_role(dict(args, state=dict(state, operator_notes=notes)))

    @activity.defn
    def run_role(self, args):
        """One stage: its role's agent launched once, its explicit result returned."""
        state, stage, policy = args["state"], args["stage"], args["policy"]
        role_name = stages.STAGE_ROLE[stage]
        role = dict(policy["roles"][role_name])
        # The kind this role runs is the run's: its `kind`, or for a run of the old shape its `brain`. One this
        # host cannot load starts no agent.
        try:
            adapter = adapters.for_role(role)
        except adapters.Refused as exc:
            raise _failure(launch.ExecutorError(str(exc))) from exc
        kind = adapters.kind_name(adapter)
        # Whether the stage judges with a verdict is the stages' contract, never the role's access: the
        # read-only architect researches too, and research answers with its brief.
        is_review = stage in stages.REVIEWS
        resume_id = (state.get("agent_sessions") or {}).get(role_name)
        rdir = run_dir(state["run_id"])
        attempt, episode = state.get("round", 0) + 1, state.get("episode", 1)
        # Episode-scoped so a guidance reset cannot overwrite an earlier episode's logs.
        name = terminal.turn_name(stage, episode, attempt)
        worktree = state["worktree_path"]
        client = self.client()
        skills = policy.get("stage_skills") or {}

        def compose(session_first, named):
            """The turn's prompt, its parts kept beside it under the attempt's own name for whoever shows it — a
            part too long for the command line attached as a file in the run's folder (`N.attach`) — and the files
            it attached."""
            self._require_skills(adapter, stage, skills.get(stage), worktree,
                                 state.get("target", "windows" if os.name == "nt" else "wsl"))
            parts = N.compose_parts(stage, role, is_review, state, session_first=session_first,
                                    stage_first=attempt == 1, logs=os.path.join(rdir, "logs"),
                                    skills=skills, review_rounds=policy.get("review_rounds"),
                                    review_prompts=policy.get("review_prompts"))
            parts, attached = N.attach(parts, os.path.join(rdir, "attachments"), named)
            terminal.record_parts(rdir, named, parts)
            return N.render(parts), attached

        def hosted(argv, attached):
            """The command as this host launches it, with the turn's attached parts readable to its agent."""
            argv = adapter.host(argv)
            if not attached:
                return argv
            return _answer(adapter, "readable", argv, [os.path.dirname(attached[0])]) or argv

        span = T.begin(client, state, stage, role_name, dict(adapters.view(role), kind=kind, agent=role.get("agent")),
                       log=os.path.relpath(os.path.join(rdir, "logs", name), paths.REPO),
                       activity_id=activity.info().activity_id if activity.in_activity() else None)
        # Whatever the kind writes for its tracing — the trace store's keys among it — lives here, and only
        # while this stage runs.
        private = T.Private()
        context = T.trace_context(client, span, state, stage, role_name)
        invoked = False
        try:
            verified = state.get("verified_tree")
            if stage in stages.FINAL and not verified:
                # Unknown is not unchanged: with no tree the architect verified, nothing says what this
                # turn may not touch.
                raise CloseoutViolation("the run holds no tree the architect verified, so there is nothing "
                                        "to close out")
            if stage in stages.FINAL:
                plan = state["plan"].replace("\\", "/")
                if state.get('closeout_version') == closeout.VERSION:
                    try:
                        source = self.git.closeout_source(worktree, verified, state)
                        current = self.git.work_tree(worktree)
                        present = self.git.holds(worktree, current, list(self.git.todo_locations(state).values()))
                        if len(present) > 1:
                            raise W.GitError('todo destination collision: the working tree holds more than one assigned artifact')
                        self.git.preflight_todo_materials(worktree, verified, current, state, source)
                    except W.GitError as exc:
                        raise CloseoutViolation(str(exc)) from exc
                    state = dict(state, todo_path=os.path.join(worktree, *source.split('/')))
                elif not self.git.closeout_todo_matches(worktree, verified, plan, state.get("todo_done_dir")):
                    raise CloseoutViolation(
                        "the saved todo path %s is absent from the architect's verified tree. "
                        "If the todo was renamed, use orchestrate --adopt-todo-name %s <filename.md>, "
                        "then Continue. No agent was started" % (plan, state["run_id"]))
            if "persona" not in role:
                # A run started before agent profiles: its persona file as this host sees it, from the one
                # resolver. A policy this host cannot map fails the step before an agent starts.
                role["prompt_path"] = P.prompt_path(policy, role_name)
            # A kind's tracing is the trace's, never the run's: one that fails is said once, and the turn
            # runs untraced.
            traced = T.optional("trace settings", lambda: _answer(adapter, "trace_settings", context, private))
            env = agent_env(T.optional("trace environment", lambda: _answer(adapter, "trace_env", context)))
            if hasattr(adapter, "configure"):
                env, traced = adapter.configure(adapters.view(role), env, traced, private)
            # Again before every turn, not once per run: a CLI that was running when the record was written
            # may rewrite that file from its own copy when it exits, and take the record with it (measured).
            # Re-recording costs one small read; losing it costs a stopped turn.
            if state.get("repo_path"):
                trust.ensure(state["repo_path"], [kind])
            before = self.git.guard(worktree, state["run_id"])
            # The terminals stay live while the architect reviews, so what it judged is the tree as its
            # turn began, and a change during that turn fails the step rather than passing unjudged:
            # a verdict must describe the plan or the change it actually read.
            judged = self.git.work_tree(worktree) if is_review else None
            argv, minted = N.build_argv(role, resume_id, traced)
            prompt, attached = compose(resume_id is None, name)
            command = hosted(argv, attached)
            invoked = True
            rc, out = self.runner(worktree, command, rdir, name, prompt, policy["timeout_seconds"], env,
                                  kind=kind)
            effective_resume = resume_id
            if rc != 0 and N.classify_failure(role, resume_id, rc, out,
                                              _read(terminal.turn_files(rdir, name)["err"])) == "session_lost":
                # Definitive not-found before any work began: a fresh session gets the
                # whole task again, since the lost one took the task and persona with it.
                T.warn(span, "session_lost",
                       "the %s session to resume was not found; a fresh one was started and "
                       "given the whole task again" % role_name)
                effective_resume = None
                argv, minted = N.build_argv(role, None, traced)
                prompt, attached = compose(True, name + terminal.RETRIED)
                rc, out = self.runner(worktree, hosted(argv, attached), rdir, name + terminal.RETRIED, prompt,
                                      policy["timeout_seconds"], env, kind=kind)
            if rc != 0:
                raise N.TransportError("%s failed rc=%d — inspect %s/logs/%s.*" % (stage, rc, rdir, name))
            if self.git.guard(worktree, state["run_id"]) != before:
                raise GitViolation("the %s changed the worktree's HEAD, branch or staged content, "
                                   "which only the controller may" % role_name)
            session = N.extract_session(role, effective_resume, minted, rc, out)
            result = {"agent_sessions": {role_name: session}}
            gate_reason = None
            if stage in stages.ANSWERS:
                # Its answer is its product, returned to the run — never read back from a log.
                result["output"] = N.final_message(role, out)
            if stage in stages.FINAL:
                # No review follows this turn, so what it may change is checked here, by its repository's
                # own convention (`repos`): the todo folders and the documents it names. The architect's
                # `PASS` stands for everything else.
                left = self.git.work_tree(worktree)
                if state.get('closeout_version') == closeout.VERSION:
                    try:
                        result['todo_closeout'] = self.git.check_todo_closeout(
                            worktree, verified, left, state, closeout.product(N.final_message(role, out)))
                    except (ValueError, W.GitError) as exc:
                        raise CloseoutViolation(str(exc)) from exc
                else:
                    self._legacy_closeout(worktree, verified, left, state)
                result["final_tree"] = left
                if state.get("merge_version") == landing.VERSION:
                    result["commit_draft"] = landing.draft(N.final_message(role, out))
            if is_review:
                verdict, feedback = N.parse_review(role, rc, out)
                result.update(verdict=verdict, feedback=feedback)
                # The routing is the workflow's; the trace only records what it will be.
                if policy.get("review_rounds"):
                    thresholds = policy["review_rounds"][state["phase"]]
                    rounds = state.get("round", 0) + 1
                    limit = thresholds["normal"] + thresholds["extended"]
                else:
                    rounds = attempt
                    limit = policy["max_rounds"][state["phase"]]
                gate_reason = routing.gate_reason_for(
                    verdict, args.get("gate"), rounds, limit, state.get("auto_proceed", False))
                if judged is not None:
                    unchanged = self.git.work_tree(worktree) == judged
                    if verdict == "PASS" and not unchanged:
                        raise GitViolation("the worktree changed while the architect judged it, so what it "
                                           "passed is not what is there; continue to %s it again" % stage)
                    if verdict == "PASS":
                        # What the run may go on with: exactly what was judged here — the plan the
                        # operator is about to approve, or the change a merge may commit.
                        result["assessed_tree" if stage == "assess" else "verified_tree"] = judged
                    if unchanged:
                        # What this review read, whatever its verdict, kept in the run's history for the change since
                        # the review before; a tree that moved under any other verdict is none it judged, and that
                        # verdict still routes. The workflow decides nothing on it.
                        result["judged_tree"] = judged
        except Exception as exc:
            # A failed step leaves no agent behind, whichever check failed it.
            terminal.end_agent(state["run_id"], role_name)
            # Failed turns may spend tokens, but preflight failures must not reuse a prior attempt's files.
            if invoked:
                T.run_upload(T.optional("upload", lambda: _answer(adapter, "upload", None, context)), span)
            cut = _cut_short(state["run_id"] in self._stopped)
            if cut == "stopped":
                # The operator stopped the run: the step did not fail, and its row says only that (D20).
                T.end(span, ended="the run was stopped while this step was at work")
            elif cut == LOST:
                T.end(span, error_type=LOST, error=LOST_MESSAGE)
            else:
                T.end(span, error_type=N.error_type(exc), error=exc)
            T.flush(client)
            raise _failure(exc) from exc
        finally:
            private.discard()
        # What the kind uploads of its session itself, and the reasoning it keeps where a trace can read it.
        T.run_upload(T.optional("upload", lambda: _answer(adapter, "upload", session, context)), span)
        T.end(span, verdict=result.get("verdict"), gate_reason=gate_reason,
              # The verdict routes, but the reasoning behind it is what a person reads first.
              feedback=result.get("feedback"),
              # The work's own account of what it did — a research brief as the run keeps it — where a
              # review's feedback sits.
              response=None if is_review else result.get("output", out),
              # The architect's reasoning, behind a brief as behind a verdict.
              reasoning=(T.optional("reasoning", lambda: _answer(adapter, "reasoning", session))
                         if role_name == "architect" else None),
              session=session)
        T.flush(client)
        return result

    def _legacy_closeout(self, worktree, verified, left, state):
        outside = sorted(path for _, path in self.git.changed(
            worktree, verified, left, (state.get('todo_dir'), state.get('todo_done_dir')),
            state.get('closeout_docs') or ()))
        if outside:
            raise CloseoutViolation(
                'the closeout changed what the architect verified: %s. A closeout changes only the '
                "todo and the repository's documents; put these back as they were — in the engineer's "
                'terminal or by hand — then continue to close out again' % ', '.join(outside))
        names = W.todo_paths(state['plan'], state.get('todo_done_dir'))
        plan, done = names[0], names[1] if len(names) > 1 else None
        held = self.git.holds(worktree, left, names)
        if plan in held or (done and done not in held):
            raise CloseoutViolation('the closeout left the todo unclosed: %s. Continue to close out again' % (
                'it is still at %s' % plan if plan in held else 'it is not at %s' % done))

    @activity.defn
    def record_stop(self, args):
        client = self.client()
        T.gate_event(client, args["state"], args["stop"])
        T.flush(client)

    @activity.defn
    def record_answer(self, args):
        client = self.client()
        T.gate_answer(client, args["state"], args["answer"])
        T.flush(client)

    @activity.defn
    def finish_trace(self, args):
        state, client = args["state"], self.client()
        if state.get("status") in ("ABORTED", "STOPPED"):
            self._stopped.add(state["run_id"])
        if state.get("status") in ("ABORTED", "STOPPED", "DONE"):
            # A run ended here keeps its worktree but no longer needs its live terminals, and an agent
            # still in one ends with it.
            terminal.close_run(state["run_id"])
        T.final_diff(client, state, W.review_diff)
        T.outcome_score(client, state)
        T.flush(client)
        return {"trace_url": T.trace_url(client, state.get("trace_id"))}

    @activity.defn
    def reconcile(self, args):
        """Is the base still at the commit the run stands on? When it moved, it is brought into the run's
        worktree — the base itself untouched — and what came in is returned for the run's roles to judge."""
        state = args["state"]
        with self._git_step(state["run_id"], "reconciling with %s" % state["base_branch"]):
            try:
                return self.git.reconcile(state["repo_path"], state["worktree_path"], state["base_branch"],
                                          state["base_tip"], state.get("remote"), state.get("remote_id"))
            except Exception as exc:
                raise _failure(exc) from exc

    @activity.defn
    def reopen(self, args):
        """Take a change that goes back into its run — sent back, or in conflict — from the tree it was
        offered in to the one the architect verified, before any role reads it again."""
        state = args["state"]
        with self._git_step(state["run_id"], "reopening"):
            try:
                result = {"kept": self.git.reopen(state["worktree_path"], state["final_tree"], state["verified_tree"])}
                if state.get('closeout_version') == closeout.VERSION:
                    source = self.git.closeout_source(state['worktree_path'], state['verified_tree'], state)
                    result['todo_path'] = os.path.join(state['worktree_path'], *source.split('/'))
                return result
            except Exception as exc:
                raise _failure(exc) from exc

    @activity.defn
    def merge(self, args):
        state = args["state"]
        stem = os.path.splitext(os.path.basename(state["plan"]))[0]
        words = " ".join(state["task"].encode("ascii", "ignore").decode().split()[:8])
        # The tree the run holds for its merge: its final tree, the todo closed in it already — or, for a
        # run started before a flow made its build final, the tree the architect verified, its plan the
        # controller's to finish.
        final = state.get("final_tree")
        selected = state.get("merge_choice")
        extra = {}
        work_message, merge_message = ("%s: %s" % (stem, words))[:100], "Merge %s" % stem
        if selected:
            selected = landing.choice(selected, state)
            work_message, merge_message = (selected["messages"][key] for key in ("work", "merge"))
            binding = {"execution": state["merge_execution"], "attempt": state["merge_attempt"],
                       "repo": os.path.normcase(os.path.realpath(state["repo_path"])),
                       "branch": state["base_branch"], "remote": state.get("remote"),
                       "endpoint": state.get("remote_id"), "basis": state["base_tip"], "tree": final}
            extra["recovery"] = hashlib.sha256(json.dumps(binding, sort_keys=True).encode("utf-8")).hexdigest()
        # No agent may change the worktree between the check of that tree and the commit,
        # nor hold it open while it is removed; a conflict's next turn opens the terminals again.
        terminal.close_run(state["run_id"])
        with self._git_step(state["run_id"], "merge"):
            try:
                return self.git.merge(state["repo_path"], state["worktree_path"], state["run_id"],
                                      state["base_branch"], final or state.get("verified_tree"),
                                      None if final else state["plan"],
                                      state["todo_done_dir"], work_message,
                                      merge_message, state.get("base_tip"), state.get("remote"),
                                      state.get("remote_id"), state.get("prepush_id"), **extra)
            except W.MergeRefused as exc:
                return {"result": "refused", "reason": str(exc)}
            except Exception as exc:
                raise _failure(exc) from exc

    @activity.defn
    def discard(self, args):
        state = args["state"]
        with self._git_step(state["run_id"], "discard"):
            terminal.close_run(state["run_id"])
            try:
                self.git.discard(state["repo_path"], state["worktree_path"], state["run_id"])
            except Exception as exc:
                raise _failure(exc) from exc
        return {"result": "discarded"}

    @activity.defn
    def review_diff(self, args):
        """The run's change as the operator reviews it, read by this host's own git. Reads only.

        Bounded: `offset` asks for the next part of a change too large for one payload, `files_from` for the
        next part of its file list. `base` and `tree` name a snapshot already read, or two judged trees; `file`
        one file of it.
        """
        try:
            scope = {'alignment': args['alignment']} if args.get('alignment') is not None else {}
            return self.git.review_diff(args["worktree_path"], args.get("offset", 0), args.get("base"),
                                        args.get("tree"), args.get("file"), args.get("files_from"),
                                        args.get("repo_path"), **scope)
        except W.ChangeRefused as exc:
            # What the reader asked for is not there to read: said as git said it, and never retried.
            raise ApplicationError(str(exc), type="ChangeRefused", non_retryable=True) from exc
        except Exception as exc:
            raise _failure(exc) from exc

    @activity.defn
    def review_checkpoint(self, args):
        try:
            return self.git.review_checkpoint(args["worktree_path"], args["owner"], args["stop"], args["base"])
        except Exception as exc:
            return {"unavailable": "%s: %s" % (type(exc).__name__, exc)}

    @activity.defn
    def work_tree(self, args):
        """The tree this worktree would commit now, for the controller's own checks. Reads only."""
        try:
            return {"tree": self.git.work_tree(args["worktree_path"])}
        except Exception as exc:
            raise _failure(exc) from exc

    @activity.defn
    def adopt_todo_name(self, args):
        state = args["state"]
        try:
            conventions = {'todo_state': state} if state.get('closeout_version') == closeout.VERSION else {}
            return self.git.adopt_todo_name(state["worktree_path"], state["plan"],
                                           state.get("verified_tree"), args["name"], state.get("todo_done_dir"), **conventions)
        except Exception as exc:
            raise _failure(exc) from exc

    @activity.defn
    def worktree_view(self, args):
        """Read worktree facts on the target host, including its filesystem's identity for two paths."""
        try:
            if "worktree_identity" in args:
                try:
                    same = os.path.samefile(*args["worktree_identity"])
                except (FileNotFoundError, NotADirectoryError):
                    same = False
                except OSError as exc:
                    raise repos.Refused("The execution worker could not verify this worktree: %s" % exc) from exc
                return {"same_worktree": same}
            if args.get("merge_state") is not None:
                state = args["merge_state"]
                return self.git.merge_destinations(state["repo_path"], state["base_tip"], state["run_id"],
                                                   _merge_pins(state))
            resolved = self.repositories.resolve(args["repository"], args["worktree_root"])
            if args.get("skill_catalog"):
                root = args.get("skill_root") or resolved["repo_path"]
                if args.get("skill_root"):
                    common = [W.git(path, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
                              for path in (root, resolved["repo_path"])]
                    if not os.path.samefile(*common):
                        raise repos.Refused("the run's skill worktree does not belong to its recorded repository")
                return {"version": 1, "skills": adapters.skill_catalog(root)}
            if args.get("landing_preview"):
                repo, branch, remote = resolved["repo_path"], resolved["base_branch"], resolved.get("remote")
                tracking = W.git(repo, "for-each-ref", "--format=%(upstream:short)", "refs/heads/" + branch).stdout.strip()
                reference = "refs/remotes/%s/%s" % (remote, branch) if remote else "refs/heads/" + branch
                basis = W.git(repo, "rev-parse", "--verify", reference).stdout.strip()
                choices = self.git.merge_destinations(repo, basis, pins=self.git.landing_pins(repo))
                return dict(choices, version=landing.VERSION, branch=branch, remote=remote, upstream=tracking or None)
            return {"base_branch": resolved["base_branch"],
                    "rows": self.git.view(resolved["repo_path"], resolved["base_branch"], resolved.get("remote"))}
        except repos.Refused as exc:
            raise ApplicationError(str(exc), type="Refused", non_retryable=True)

    @activity.defn
    def validate_merge_choice(self, args):
        state, selected = args["state"], landing.choice(args["choice"], args["state"])
        try:
            rows = self.git.merge_destinations(state["repo_path"], state["base_tip"], state["run_id"],
                                               _merge_pins(state))
            if not any(row["branch"] == selected["branch"] and row["remote"] == selected["remote"]
                       for row in rows["choices"]):
                raise W.MergeRefused("the destination is incompatible or lacks unchanged pre-role trust evidence")
            pin = _merge_pins(state).get(selected["remote"], {})
            if selected["remote"]:
                latest = self.git.base_tip(state["repo_path"], selected["branch"], selected["remote"], pin["endpoint"])
                if W.git(state["repo_path"], "merge-base", "--is-ancestor", state["base_tip"], latest,
                         check=False).returncode != 0:
                    raise W.MergeRefused("the authoritative remote destination no longer contains the verified base")
            if not W.identity_ready(state["repo_path"]) or not W.identity_ready(state["worktree_path"]):
                raise W.MergeRefused("configure the intended controller Git identity before confirming Merge")
            return {"remote_id": pin.get("endpoint"), "prepush_id": pin.get("gate")}
        except Exception as exc:
            raise _failure(exc) from exc
