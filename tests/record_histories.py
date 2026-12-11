"""Record the event histories the replay guard replays.

Rerun only when the workflow changes on purpose, and then behind `workflow.patched`
or behind what the histories themselves record, so the ones recorded before the change
still replay:
`python tests/record_histories.py [name ...]` — the named histories only, every one when none is
named. A new history is recorded by its name alone, so the ones older code wrote stay as they were:
`approval_abort` and `failed_abort` are runs ended by an `abort` answer, which no stop offers now, so
they cannot be recorded again — they prove that runs which took one still replay. Nor can
`closeout_revise_conflict_merge`, the run of the first closeouts: its closeout named the tree it left
`closeout_tree`, and its merge's conflict was resolved with the change not reopened. And none of the runs
recorded before runs recorded the tip of their base — every one but `base_moved_judged_again_then_at_the_merge`
— can be: a run records that tip now, and is reconciled with its base.
"""
import base64
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, os.pardir))
sys.path[:0] = [PKG, HERE]

import temporal_env as E  # noqa: E402
from fakes import FakeWorktrees, codex_first_out, codex_review_first, codex_review_resumed  # noqa: E402

HISTORIES = os.path.join(HERE, "histories")
# Temporal stamps every event with the worker that wrote it — `<pid>@<hostname>`. These files are
# published, so the machine that recorded them is replaced by a fixed name; replay does not read it.
RECORDER = "recorder@orchestra"
# The same for where the recording ran: a checkout path and a home directory name the person who
# recorded it. They reach the history as activity inputs and results — some of them base64 — and as
# the file names in a failure's stack trace. Replay does not read them either; it compares the
# commands the workflow issues, and every occurrence is replaced consistently.
NEUTRAL = ((PKG, "/orchestra"), (os.path.expanduser("~"), "/home/user"))


def neutral(text):
    """`text` with every path of the recording machine replaced, inside base64 payloads as well."""
    for real, fixed in NEUTRAL:
        text = text.replace(real, fixed)

    def payload(match):
        blob = match.group(1)
        try:
            decoded = base64.b64decode(blob, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return match.group(0)
        clean = decoded
        for real, fixed in NEUTRAL:
            clean = clean.replace(real, fixed)
        if clean == decoded:
            return match.group(0)
        return '"data": "%s"' % base64.b64encode(clean.encode("utf-8")).decode()

    return re.sub(r'"data": "([A-Za-z0-9+/=]+)"', payload, text)


def anonymous(text):
    """The history with no trace of the machine that recorded it."""
    history = json.loads(text)
    replaced = 0

    def walk(node):
        nonlocal replaced
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "identity" and isinstance(value, str) and value:
                    node[key] = RECORDER
                    replaced += 1
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(history)
    return json.dumps(history, indent=2, sort_keys=True) + "\n", replaced


def save(name, run):
    write_history(name, E.run(run.handle.fetch_history()))
    run.cleanup()


def write_history(name, history):
    text, replaced = anonymous(history.to_json())
    text = neutral(text)
    with open(os.path.join(HISTORIES, name + ".json"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print("recorded %s: %d events, %d identities replaced" % (name, len(history.events), replaced))


def patch_loop_approval_merge():
    a1, _ = codex_review_first("PATCH", "fix A")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
            ("plan-e1-2", 0, "p2\n"), ("assess-e1-2", 0, codex_review_resumed("PASS", "Direction: A.")),
            ("build-e2-1", 0, "b\n"), ("verify-e2-1", 0, codex_review_resumed("PASS"))])
    run = E.Run()
    run.answer("yes")
    run.answer("merge")
    return run


def blocker_guidance_failure_continue_discard():
    b1, _ = codex_review_first("BLOCKER", "premise wrong")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, b1),
            ("plan-e2-1", 1, "usage limit\n"), ("plan-e2-1", 0, "p2\n"),
            ("assess-e2-1", 0, codex_review_resumed("PASS")),
            ("build-e3-1", 0, "b\n"), ("verify-e3-1", 0, codex_review_resumed("PASS"))])
    run = E.Run()
    run.answer("use approach B")
    run.answer("continue")
    run.answer("yes")
    run.answer("discard", confirm=True)
    return run


def blocker_guidance_to_the_architect_stop():
    """Guidance sent to the architect at a blocker: it judges the plan as it stands again, no plan turn first."""
    b1, _ = codex_review_first("BLOCKER", "premise wrong")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, b1), ("assess-e2-1", 0, codex_review_resumed("PASS"))])
    run = E.Run()
    run.answer("guide architect the premise holds")
    E.run(run.handle.cancel())
    E.run(E.cli.follow(run.handle, answered=run.stop["id"]))
    return run


def approval_with_a_note_stop():
    """A plan approved with a note: on to the build, which takes it as guidance, as its verification does."""
    a1, _ = codex_review_first("PASS")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
            ("build-e2-1", 0, "b\n"), ("verify-e2-1", 0, codex_review_resumed("PASS"))])
    run = E.Run()
    run.answer("yes keep the API as it is")
    E.run(run.handle.cancel())
    E.run(E.cli.follow(run.handle, answered=run.stop["id"]))
    return run


def final_revise_conflict_merge():
    a1, _ = codex_review_first("PASS")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
            ("build-e2-1", 0, "b\n"), ("verify-e2-1", 0, codex_review_resumed("PASS")),
            ("verify-e3-1", 0, codex_review_resumed("PASS")),
            ("build-e4-1", 0, "resolved\n"), ("verify-e4-1", 0, codex_review_resumed("PASS"))],
           git=FakeWorktrees([{"result": "conflict", "files": ["app.txt"]}, {"result": "merged", "commit": "c1"}]))
    run = E.Run(auto=True)
    run.answer("revise architect re-check the error path")
    run.answer("merge")
    run.answer("merge")
    return run


def approval_stop():
    a1, _ = codex_review_first("PASS")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1)])
    run = E.Run()
    E.run(run.handle.cancel())
    E.run(E.cli.follow(run.handle, answered=run.stop["id"]))
    return run


def final_merge_stop_lands():
    """A Stop while the merge runs: the run shows it, waits for the merge, and ends merged."""
    merging, land = threading.Event(), threading.Event()

    class Held(FakeWorktrees):
        def merge(self, *args):
            merging.set()
            land.wait(60)
            return super().merge(*args)
    a1, _ = codex_review_first("PASS")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
            ("build-e2-1", 0, "b\n"), ("verify-e2-1", 0, codex_review_resumed("PASS"))], git=Held())
    run = E.Run(auto=True)
    E.run(E.cli.runs.answer(E.client(), run.run_id, {"stop": run.stop["id"], "action": "merge"}, check=False))
    merging.wait(30)
    E.run(run.handle.cancel())
    while E.run(run.handle.query("status"))["state"]["status"] != "STOPPING":
        time.sleep(0.2)
    land.set()
    E.run(E.cli.follow(run.handle, answered=run.stop["id"]))
    return run


class _Cleanups:
    """What a test's cleanup would take back, for a recording made outside one."""

    def __init__(self):
        self.calls = []

    def addCleanup(self, function, *args):
        self.calls.append((function, args))

    def run(self):
        for function, args in reversed(self.calls):
            function(*args)


def final_merge_no_worker_continue():
    """A merge answered as its host's worker went away waits that host's heartbeat interval for a worker,
    fails saying no worker took it, and merges when continued once a worker is back: the git step's wait,
    behind its patch, which every run started since carries from its first git step."""
    cleanups = _Cleanups()
    queue = "target:wsl:recorded"
    git = FakeWorktrees()
    a1, _ = codex_review_first("PASS")
    try:
        _, worker_goes = E.own_host(cleanups, queue, [("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
                                                      ("build-e2-1", 0, "b\n"),
                                                      ("verify-e2-1", 0, codex_review_resumed("PASS"))], git=git)
        run = E.Run(auto=True, queue=queue, policy=dict(E.POLICY, heartbeat_seconds=2))
        worker_goes()
        E.run(E.cli.runs.answer(E.client(), run.run_id, {"stop": run.stop["id"], "action": "merge"}, check=False))
        run.status = E.run(E.cli.follow(run.handle, answered=run.stop["id"]))
        E.own_host(cleanups, queue, [], git=git)
        run.answer("continue")
    finally:
        cleanups.run()
    return run


def research_revise_plan_merge():
    """A run that begins with research: its brief at the approval, research again on a revise, then the
    plan from the brief, its approval, the build and the merge."""
    brief, _ = codex_first_out("Brief: the scheduler.\nAbstract todo: one job.")
    E.host([("research-e1-1", 0, brief), ("research-e2-1", 0, codex_first_out("Brief v2.")[0]),
            ("plan-e3-1", 0, "p\n"), ("assess-e3-1", 0, codex_review_resumed("PASS", "Direction: A.")),
            ("build-e4-1", 0, "b\n"), ("verify-e4-1", 0, codex_review_resumed("PASS"))])
    run = E.Run(flow=["architect:research", "you:approve", "engineer:plan", "architect:assess", "you:approve",
                      "engineer:build", "architect:verify", "you:merge"])
    run.answer("revise narrow it")
    run.answer("yes")
    run.answer("yes")
    run.answer("merge")
    return run


def plan_only_done():
    """A flow that ends at its plan's approval: the run ends DONE, keeping its worktree, merging nothing."""
    a1, _ = codex_review_first("PASS")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1)])
    run = E.Run(flow=["engineer:plan", "architect:assess", "you:approve"])
    run.answer("yes")
    return run


def closeout_revise_conflict_reopen_merge():
    """A flow that closes out: the engineer's closeout after the architect's pass; a change sent back from the
    final gate, reopened before it is built, verified and closed out again; then a merge that conflicts, the
    change reopened again before it is resolved, closed out once more and merged."""
    a1, _ = codex_review_first("PASS")
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
            ("build-e2-1", 0, "b\n"), ("verify-e2-1", 0, codex_review_resumed("PASS")),
            ("closeout-e3-1", 0, "c\n"),
            ("build-e4-1", 0, "tightened\n"), ("verify-e4-1", 0, codex_review_resumed("PASS")),
            ("closeout-e5-1", 0, "c\n"),
            ("build-e6-1", 0, "resolved\n"), ("verify-e6-1", 0, codex_review_resumed("PASS")),
            ("closeout-e7-1", 0, "c\n")],
           git=FakeWorktrees([{"result": "conflict", "files": ["app.txt"]}, {"result": "merged", "commit": "c1"}]))
    run = E.Run(auto=True, flow=["engineer:plan", "architect:assess", "you:approve", "engineer:build",
                                 "architect:verify", "engineer:closeout", "you:merge"])
    run.answer("revise engineer tighten the guard")
    run.answer("merge")
    run.answer("merge")
    return run


def base_moved_judged_again_then_at_the_merge():
    """A run that stands on a recorded tip of its base: the base moved while it built and came in without a
    conflict, judged again by the architect alone; closed out and offered; its merge found the base moved once
    more and landed nothing — reopened, the base brought in with a conflict, resolved, verified, closed out
    again and merged."""
    a1, _ = codex_review_first("PASS")
    came = {"moved": True, "base_tip": "base-tip-1", "files": [], "tree": "with-the-base"}
    E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
            ("build-e2-1", 0, "b\n"), ("verify-e2-1", 0, codex_review_resumed("PASS")),
            ("verify-e3-1", 0, codex_review_resumed("PASS")),
            ("closeout-e4-1", 0, "c\n"),
            ("build-e5-1", 0, "resolved\n"), ("verify-e5-1", 0, codex_review_resumed("PASS")),
            ("closeout-e6-1", 0, "c\n")],
           git=FakeWorktrees([{"result": "moved"}, {"result": "merged", "commit": "c1"}],
                             came=[came, {"moved": False},
                                   dict(came, base_tip="base-tip-2", files=["app.txt"], tree="in-conflict")]))
    run = E.Run(auto=True, flow=["engineer:plan", "architect:assess", "you:approve", "engineer:build",
                                 "architect:verify", "engineer:closeout", "you:merge"])
    run.answer("merge")
    run.answer("merge")
    return run


RECORDINGS = (patch_loop_approval_merge, blocker_guidance_failure_continue_discard, final_revise_conflict_merge,
              approval_stop, final_merge_stop_lands, final_merge_no_worker_continue, research_revise_plan_merge,
              plan_only_done, closeout_revise_conflict_reopen_merge, base_moved_judged_again_then_at_the_merge,
              blocker_guidance_to_the_architect_stop, approval_with_a_note_stop)


def interactive_resume_close():
    import asyncio
    from temporalio import activity
    from temporalio.worker import Worker
    from app.orchestration.interactive import InteractiveRun

    client = E.client()
    queue = "interactive-replay-fixture"
    workspace = "/path/to/repo"

    async def record():
        resumed = asyncio.Event()

        @activity.defn(name="interactive_terminal")
        async def terminal(args):
            if args["operation"] == "close":
                return {}
            if args["operation"] == "resume":
                resumed.set()
            return {"workspace": workspace, "repo_path": workspace, "branch": "main", "guard": "fixture-guard",
                    "session": "fixture-conversation", "expires": 4102444800}

        async with Worker(client, task_queue=queue, activities=[terminal]):
            start = {"queue": queue, "repository": {"id": "example/repo", "path": workspace, "target": "wsl"},
                     "workspace": workspace, "skill": "architect"}
            handle = await client.start_workflow(InteractiveRun.run, start, task_queue=E.WORKFLOW_QUEUE,
                                                 id="interactive-00000000000000000000000000000000")
            while (await handle.query(InteractiveRun.status))["state"].get("status") != "LIVE":
                await asyncio.sleep(.05)
            await handle.execute_update(InteractiveRun.control, "resume")
            await resumed.wait()
            await handle.execute_update(InteractiveRun.control, "close")
            await handle.result()
            return await handle.fetch_history()

    write_history("interactive_resume_close", E.run(record(), timeout=20))


def main(names):
    os.makedirs(HISTORIES, exist_ok=True)
    known = {record.__name__: record for record in RECORDINGS}
    unknown = [name for name in names if name not in known and name != "interactive_resume_close"]
    if unknown:
        sys.exit("no such history: %s (known: %s)" % (", ".join(unknown), ", ".join((*known, "interactive_resume_close"))))
    for name in names or (*known, "interactive_resume_close"):
        if name == "interactive_resume_close":
            interactive_resume_close()
        else:
            save(name, known[name]())


if __name__ == "__main__":
    main(sys.argv[1:])
