"""Interactive Workbench API through Temporal and the native PTY with scripted CLIs."""
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import asyncio
import os
from pathlib import Path
import time
import uuid
from unittest.mock import patch
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Worker

from app.agents import terminal, trust
from app.application import activities, client as runs
from app.foundation import policy
from tests.agents.test_terminal import install_fakes
from tests.interfaces.test_workbench import request, settings_server, stack_as
from tests.workspace.test_worktrees import Repo, TARGET, git
import temporal_env as E


class Conversations(Repo):
    def test_two_conversations_share_one_checkout_and_resume_by_identity(self):
        self.exercise("claude-engineer", lose_startup_completion=True)

    def test_codex_starts_neutrally_and_resumes_by_thread(self):
        self.exercise("codex-engineer", linked=True)

    def exercise(self, profile, linked=False, lose_startup_completion=False):
        fixture = Path(self.tmp)
        workspace = str(fixture / "operator-worktree") if linked else self.repo
        if linked:
            git(self.repo, "worktree", "add", "-b", "operator-workspace", workspace)
        (fixture / "bin").mkdir()
        install_fakes(str(fixture / "bin"))
        for kind in (".claude", ".agents"):
            skill = Path(workspace) / kind / "skills" / "architect"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("# Architect fixture\n", encoding="utf-8")
        settings = dict(E.SETTINGS, roles=dict(E.SETTINGS["roles"]))
        settings["targets"] = dict(settings["targets"], **{
            TARGET: dict(settings["targets"][TARGET], host="interactive-" + uuid.uuid4().hex[:8])})
        settings["roles"]["engineer"] = dict(settings["roles"]["engineer"], agent=profile)
        (fixture / ".orchestra").mkdir()
        (fixture / ".orchestra" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        at = settings_server(self, self.tmp, {}, call=lambda work, timeout=300: E.run(work(E.client()), timeout))
        host, client = activities.Activities(), E.client()
        lost = {}

        @activity.defn(name="interactive_terminal")
        def interactive_terminal(args):
            result = host.interactive_terminal(args)
            if lose_startup_completion and not lost and args["operation"] == "start":
                lost.update(result)
                raise ApplicationError("simulated lost startup completion", non_retryable=True)
            return result

        async def open_worker():
            host.bind(client, asyncio.get_running_loop())
            actions = [item for item in host.all() if item != host.interactive_terminal]
            worker = Worker(client, task_queue=policy.queue(settings, TARGET), activities=[*actions, interactive_terminal],
                            max_concurrent_activities=1, activity_executor=ThreadPoolExecutor(max_workers=1))
            await worker.__aenter__()
            return worker

        worker = E.run(open_worker())
        self.addCleanup(lambda: E.run(worker.__aexit__(None, None, None)))
        (Path(workspace) / "staged.txt").write_text("already staged", encoding="utf-8")
        git(workspace, "add", "staged.txt")
        initial = git(workspace, "diff", "--cached")
        rid = []

        def wait(read):
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                value = read()
                if value:
                    return value
                time.sleep(.1)
            self.fail("interactive operation did not settle")

        def output(term, expected):
            try:
                wait(lambda: expected in Path(term.path).read_bytes())
            except AssertionError:
                raw = bytes(term.agent.output[-160:]) if term.agent else b""
                self.fail(f"expected {expected!r}; received from PTY {raw!r}, recorded {Path(term.path).read_bytes()[-160:]!r}")

        def state(run_id):
            code, reply = request("GET", "/api/runs/" + run_id, at=at)
            self.assertEqual(code, 200, reply)
            return reply["state"]

        def live(run_id):
            current = state(run_id)
            if current["status"] == "INTERRUPTED":
                self.fail(current.get("detail"))
            term = terminal.get(run_id, "engineer") if current["status"] == "LIVE" else None
            if term and Path(term.path).is_file() and b"ready for operator input" in Path(term.path).read_bytes():
                return term

        def start(token, selected=workspace):
            code, reply = request("POST", "/api/runs", {"mode": "interactive", "repo": self.repo,
                                                        "workspace": selected, "request_id": token}, at=at)
            self.assertEqual(code, 200, reply)
            run_id = reply["run_id"]
            if run_id not in rid:
                rid.append(run_id)
                self.addCleanup(terminal.close_run, run_id)
            return run_id

        stack_as(self)
        routing = nullcontext()
        if TARGET == "windows":
            # Workbench normally selects the target from its WSL view of the repository.
            routing = patch.object(runs.repos, "select", return_value={
                "id": "fixture/repo", "target": TARGET, "path": runs.repos.wsl_path(self.repo)})
        with (routing, E.env().auto_time_skipping_disabled(), patch.object(trust, "ensure"),
              patch.dict(os.environ, PATH=str(fixture / "bin") + os.pathsep + os.environ["PATH"],
                         CODEX_HOME=str(fixture / "codex"))):
            request_id = uuid.uuid4().hex
            first = start(request_id)
            self.assertEqual(E.run(runs.started(client, first))["queue"], policy.queue(settings, TARGET))
            if lose_startup_completion:
                wait(lambda: state(first)["status"] == "INTERRUPTED")
                original = terminal.get(first, "engineer").agent
                self.assertTrue(state(first)["can_resume"])
                self.assertEqual(request("POST", "/api/runs/" + first + "/resume-session", {}, at=at)[0], 200)
                recovered = wait(lambda: live(first))
                self.assertIs(recovered.agent, original)
                self.assertEqual(recovered.conversation, lost["session"])
            a = wait(lambda: live(first))
            second = start(uuid.uuid4().hex)
            b = wait(lambda: live(second))
            self.assertEqual(start(request_id), first)
            self.assertNotEqual(a.conversation, b.conversation)
            self.assertNotEqual(a.path, b.path)
            a.type(b"first-only")
            output(a, b"first-only")
            b.type(b"second-only")
            output(b, b"second-only")
            self.assertNotIn(b"first-only", Path(b.path).read_bytes())
            self.assertNotIn(b"second-only", Path(a.path).read_bytes())
            a.type(b"!")
            wait(lambda: b"end of long interactive output" in Path(a.path).read_bytes())
            self.assertLessEqual(len(a.agent.output), terminal.HELD_TAIL)
            async def listed_runs(client, cursor=None):
                return [await runs.execution(client, run_id) for run_id in rid], None

            with patch.object(runs, "runs", side_effect=listed_runs):
                code, listed = request("GET", "/api/runs", at=at)
            self.assertEqual(code, 200, listed)
            self.assertTrue({first, second} <= {each["run_id"] for each in listed["runs"]})

            session = a.conversation
            a.end_agent()
            with ThreadPoolExecutor(max_workers=2) as controls:
                resume = [controls.submit(request, "POST", "/api/runs/" + first + "/resume-session", {}, at=at)
                          for _ in range(2)]
                codes = {control.result()[0] for control in resume}
            self.assertIn(200, codes)
            self.assertLessEqual(codes, {200, 400})
            wait(lambda: a.live() and a.conversation == session)
            resumed = a.agent
            self.assertEqual(request("POST", "/api/runs/" + first + "/resume-session", {}, at=at)[0], 200)
            wait(lambda: live(first))
            self.assertIs(a.agent, resumed)
            code, result = request("POST", "/api/runs/" + first + "/reject", {"confirm": True}, at=at)
            self.assertEqual(code, 400, result)
            request("POST", "/api/runs/" + first + "/close-session", {}, at=at)
            wait(lambda: not a.live())
            wait(lambda: request("GET", "/api/runs/" + first, at=at)[1]["state"]["status"] == "CLOSED")
            self.assertEqual(request("POST", "/api/runs/" + first + "/close-session", {}, at=at)[0], 200)
            self.assertTrue(b.live())
            b.type(b"still open")
            output(b, b"still open")
            request("POST", "/api/runs/" + second + "/close-session", {}, at=at)
            wait(lambda: not b.live())
            wait(lambda: request("GET", "/api/runs/" + second, at=at)[1]["state"]["status"] == "CLOSED")
            self.assertEqual(git(workspace, "diff", "--cached"), initial)

            protected = fixture / "automated-01234567"
            git(self.repo, "worktree", "add", "-b", protected.name, str(protected))
            refused = start(uuid.uuid4().hex, str(protected / ".." / protected.name))
            wait(lambda: state(refused)["status"] == "INTERRUPTED")
            self.assertIn("belongs to an automated run", state(refused)["detail"])
            self.assertIsNone(terminal.get(refused, "engineer"))
            request("POST", "/api/runs/" + refused + "/close-session", {}, at=at)
