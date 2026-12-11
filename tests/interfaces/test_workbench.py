"""The workbench: its API over real runs on Temporal's test server, and who may use it.

The page's own behavior in a browser is proven by the browser acceptance, not here.
"""
import asyncio
import datetime
import http.client
import http.server
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock
import urllib.parse

# The suite's own folder, reached from this concern's folder inside it, and the
# checkout above both: the shared harness and the fixtures live at the suite root.
HERE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
PKG = os.path.abspath(os.path.join(HERE, os.pardir))
sys.path[:0] = [PKG, HERE]

from temporalio.service import RPCError, RPCStatusCode  # noqa: E402

from app.application import client as runs  # noqa: E402
from app.application import settings as S  # noqa: E402
from app.application import stack  # noqa: E402
from app.orchestration import workflow as WF  # noqa: E402
import temporal_env as E  # noqa: E402
import cast  # noqa: E402
from app.agents import terminal  # noqa: E402
from app.interfaces.workbench import server as workbench  # noqa: E402
from fakes import FakeWorktrees, first_message_for, review_first_for, review_resumed_for  # noqa: E402
from tests.application.test_stack import lock_of_its_own  # noqa: E402
from tests.orchestration.test_workflow import Scenario  # noqa: E402


def configured_review_first(verdict, feedback="fb"):
    return review_first_for(E.SETTINGS, "architect", verdict, feedback)


def configured_review_resumed(verdict, feedback="fb"):
    return review_resumed_for(E.SETTINGS, "architect", verdict, feedback)


def configured_first_message(message):
    return first_message_for(E.SETTINGS, "architect", message)


DIALOG = {"_hook": "Notification", "notification_type": "permission_prompt"}


class RoleReply(unittest.TestCase):
    """What the role the operator talked with last answered them in its terminal after its turn, while the run waits
    at a stop that takes guidance: the page offers it, to be sent on with one press."""
    PROMPT = "$architect\n\n# Task\nassess the plan"

    def setUp(self):
        self.rdir = tempfile.mkdtemp(prefix="orchestra-reply-")
        self.addCleanup(shutil.rmtree, self.rdir, True)
        os.mkdir(os.path.join(self.rdir, "logs"))
        self.status = {"stop": {"reason": "blocker", "phase": "plan", "actions": ["guide", "abort"]},
                       "state": {"agent_sessions": {"architect": "t1", "engineer": "s1"}}}

    def turn(self, name, *events, at):
        files = terminal.turn_files(self.rdir, name)
        with open(files["prompt"], "w", encoding="utf-8") as fh:
            fh.write(self.PROMPT)
        with open(files["events"], "w", encoding="utf-8") as fh:
            for event in events:
                fh.write(json.dumps(event) + "\n")
        os.utime(files["events"], (at, at))

    def said(self, inputs, text, thread="t1"):
        return {"_hook": "notify", "type": "agent-turn-complete", "thread-id": thread, "input-messages": inputs,
                "last-assistant-message": text}

    def reply(self, **status):
        return workbench.role_reply(dict(self.status, **status), self.rdir)

    def test_the_architects_last_answer_to_the_operator_is_offered_at_a_stop_that_takes_guidance(self):
        verdict = self.said([self.PROMPT], '{"verdict":"BLOCKER"}')
        self.turn("assess-e5-1", verdict, at=2000)
        self.assertIsNone(self.reply(), "its turn's own answer is the stop's already")
        handoff = self.said([self.PROMPT, "guide the engineer"], "Engineer: revise the todo.")
        self.turn("assess-e5-1", verdict, handoff, self.said(["catch up"], '{"summary":""}', thread="t2"), at=2000)
        self.assertEqual(self.reply(), {"role": "architect", "text": "Engineer: revise the todo."})
        # An older turn of the architect's, and a newer one of the engineer's, are not where it talked last.
        self.turn("assess-e4-1", verdict, self.said([self.PROMPT, "earlier"], "An earlier answer."), at=1000)
        self.turn("plan-e6-1", {"_hook": "Stop", "session_id": "s1", "prompt_id": "p",
                                "last_assistant_message": "the engineer's"}, at=3000)
        self.assertEqual(self.reply()["text"], "Engineer: revise the todo.")
        for stop in (None, {"reason": "approval", "actions": ["approve", "revise"]}):
            self.assertIsNone(self.reply(stop=stop), "nothing to send it on with")
        self.assertIsNone(self.reply(state={"agent_sessions": {}}), "no session of its yet")

    def test_the_answer_given_last_decides_never_an_event_recorded_after_it(self):
        # The architect answers, then the engineer; then the architect's record gains an event that answers no one —
        # a catch-up summary from a thread of its own — and is the newer file. The engineer still answered last.
        verdict = self.said([self.PROMPT], '{"verdict":"BLOCKER"}')
        answered = dict(self.said([self.PROMPT, "what now?"], "The architect's answer."), _at=100.0)
        summary = dict(self.said(["catch up"], '{"summary":""}', thread="t2"), _at=300.0)
        self.turn("assess-e5-1", verdict, answered, summary, at=3000)
        engineer = [{"_hook": "UserPromptSubmit", "session_id": "s1", "prompt_id": "p1", "prompt": self.PROMPT},
                    {"_hook": "Stop", "session_id": "s1", "prompt_id": "p1", "last_assistant_message": "Planned.",
                     "background_tasks": [], "_at": 50.0},
                    {"_hook": "UserPromptSubmit", "session_id": "s1", "prompt_id": "p2", "prompt": "drop the shim?"},
                    {"_hook": "Stop", "session_id": "s1", "prompt_id": "p2", "last_assistant_message": "Yes, dropped.",
                     "background_tasks": [], "_at": 200.0}]
        self.turn("plan-e5-1", *engineer, at=2500)
        self.assertEqual(self.reply(), {"role": "engineer", "text": "Yes, dropped."})

    def test_a_stamped_answer_comes_after_any_recorded_before_the_hook_stamped_them(self):
        # The architect answered before the hook stamped events, the engineer after; then the architect's record
        # gains an event that answers no one. Every hook runs the one script, so an unstamped answer came before
        # any stamped one: the engineer answered last, whatever the architect's file says of when it changed.
        verdict = self.said([self.PROMPT], '{"verdict":"BLOCKER"}')
        legacy = self.said([self.PROMPT, "what now?"], "The architect's answer.")
        summary = dict(self.said(["catch up"], '{"summary":""}', thread="t2"), _at=300.0)
        self.turn("assess-e5-1", verdict, legacy, summary, at=300)
        engineer = [{"_hook": "UserPromptSubmit", "session_id": "s1", "prompt_id": "p1", "prompt": self.PROMPT},
                    {"_hook": "Stop", "session_id": "s1", "prompt_id": "p1", "last_assistant_message": "Planned.",
                     "background_tasks": []},
                    {"_hook": "UserPromptSubmit", "session_id": "s1", "prompt_id": "p2", "prompt": "drop the shim?"},
                    {"_hook": "Stop", "session_id": "s1", "prompt_id": "p2", "last_assistant_message": "Yes, dropped.",
                     "background_tasks": [], "_at": 200.0}]
        self.turn("plan-e5-1", *engineer, at=250)
        self.assertEqual(self.reply(), {"role": "engineer", "text": "Yes, dropped."})

    def test_the_engineer_talked_with_last_is_offered_and_the_architect_when_talked_with_after(self):
        def asked(prompt_id, prompt):
            return {"_hook": "UserPromptSubmit", "session_id": "s1", "prompt_id": prompt_id, "prompt": prompt}

        def stopped(prompt_id, said):
            return {"_hook": "Stop", "session_id": "s1", "prompt_id": prompt_id, "last_assistant_message": said,
                    "background_tasks": []}
        verdict = self.said([self.PROMPT], '{"verdict":"BLOCKER"}')
        talked = self.said([self.PROMPT, "what now?"], "The architect's answer.")
        self.turn("assess-e5-1", verdict, talked, at=2000)
        engineer = [asked("p1", self.PROMPT), stopped("p1", "Planned."), asked("p2", "so we drop the shim?"),
                    stopped("p2", "Yes: no shim, a clean break, documented.")]
        self.turn("plan-e5-1", *engineer, at=3000)
        self.assertEqual(self.reply(), {"role": "engineer", "text": "Yes: no shim, a clean break, documented."})
        self.turn("assess-e5-1", verdict, talked, at=4000)
        self.assertEqual(self.reply(), {"role": "architect", "text": "The architect's answer."})
        self.turn("plan-e5-1", *engineer[:2], at=5000)
        self.assertEqual(self.reply()["role"], "architect", "an engineer's turn with no talk after it offers nothing")


class AgentPrompt(unittest.TestCase):
    """A vendor dialog waiting in the active turn's terminal, as the page is told of it."""
    view = {"state": "running", "stage": "assess", "episode": 2, "round": 0}

    def setUp(self):
        self.rdir = tempfile.mkdtemp(prefix="orchestra-prompt-")
        self.addCleanup(shutil.rmtree, self.rdir, True)
        os.mkdir(os.path.join(self.rdir, "logs"))
        # The view's round counts from 0; the turn it is at is named by its attempt, from 1.
        self.name = terminal.turn_name("assess", 2, 1)

    def record(self, *events, retried=False):
        path = terminal.turn_files(self.rdir, self.name + (terminal.RETRIED if retried else ""))["events"]
        with open(path, "a", encoding="utf-8") as stream:
            for event in events:
                stream.write((event if isinstance(event, str) else json.dumps(event)) + "\n")
        return path

    def waiting(self, **view):
        return workbench.agent_prompt(dict(self.view, **view), self.rdir)

    def test_a_waiting_vendor_prompt_is_operator_attention_only_until_the_agent_resumes(self):
        self.assertFalse(self.waiting())
        self.record(DIALOG)
        self.assertTrue(self.waiting())
        self.record({"_hook": "PostToolUse"})
        self.assertFalse(self.waiting())
        self.record(DIALOG)
        self.assertTrue(self.waiting())
        self.assertFalse(self.waiting(state="waiting"))
        self.assertFalse(self.waiting(stage="verify"))
        self.record({"_hook": "Stop"})
        self.assertFalse(self.waiting())

    def test_a_line_that_is_no_hook_object_is_passed_over(self):
        self.record(["noise"], "not json", "7")
        self.assertFalse(self.waiting(), "nothing in it is an event")
        self.record(DIALOG, ["noise"], "not json", '"words"', "7")
        self.assertTrue(self.waiting(), "the dialog is the last event, whatever follows it")

    def test_the_newer_of_a_turn_and_its_retry_decides(self):
        first = self.record(DIALOG)
        retry = self.record({"_hook": "UserPromptSubmit"}, retried=True)
        os.utime(first, (1000, 1000))
        os.utime(retry, (2000, 2000))
        self.assertFalse(self.waiting(), "the retry in a fresh session is the turn now")
        os.utime(retry, (500, 500))
        self.assertTrue(self.waiting(), "the first is the newer")

    def test_a_retry_left_by_an_attempt_before_this_turn_is_not_its_own(self):
        # A Continue runs the turn again under its name: its prompt is written anew, its events not yet.
        retry = self.record(DIALOG, retried=True)
        prompt = terminal.turn_files(self.rdir, self.name)["prompt"]
        with open(prompt, "w", encoding="utf-8") as stream:
            stream.write("the turn again")
        os.utime(retry, (1000, 1000))
        os.utime(prompt, (2000, 2000))
        self.assertFalse(self.waiting(), "the dialog was the attempt before's")
        os.utime(retry, (3000, 3000))
        self.assertTrue(self.waiting(), "control: a retry after the turn's prompt is this turn's")

    @unittest.skipIf(os.name == "nt", "a symbolic link needs a privilege there")
    def test_a_linked_log_folder_or_events_file_is_never_followed(self):
        elsewhere = tempfile.mkdtemp(prefix="orchestra-prompt-elsewhere-")
        self.addCleanup(shutil.rmtree, elsewhere, True)
        with open(os.path.join(elsewhere, "events"), "w", encoding="utf-8") as stream:
            stream.write(json.dumps(DIALOG) + "\n")
        os.symlink(os.path.join(elsewhere, "events"), terminal.turn_files(self.rdir, self.name)["events"])
        self.assertFalse(self.waiting(), "an events file that is a link")
        shutil.rmtree(os.path.join(self.rdir, "logs"))
        os.symlink(elsewhere, os.path.join(self.rdir, "logs"))
        self.record(DIALOG)
        self.assertFalse(self.waiting(), "a log folder that is a link")


# Every request reads the stack afresh, so what a test says of it is what the page sees.
workbench.READING_SECONDS = 0


def stack_as(test, down=()):
    """The stack as a test says it is: Temporal up, and each host's worker running and polling but those
    in `down`. The test server runs no worker process of the stack's to read, and the stack's lock is
    the test's own."""
    mechanics, pollers = stack.mechanics, runs.pollers
    lock_of_its_own(test)

    def read(policy, component, action, *more):
        assert action == "status", "a test of the page never starts or stops a real process: %s" % action
        return True, "stopped" if component in down else "running 4242"

    async def polls(client, name, kind):
        # Polling now, whenever the page asks: the reading judges a poll by its age on the wall clock.
        return [] if runs.host_of(name) in down else [
            {"identity": "4242@test", "polled": datetime.datetime.now(datetime.timezone.utc)}]
    stack.mechanics, runs.pollers = read, polls
    test.addCleanup(setattr, stack, "mechanics", mechanics)
    test.addCleanup(setattr, runs, "pollers", pollers)


class Server:
    """One workbench per test process, over the test server's client. Each class of a parallel run is a
    process with a workbench of its own, so it binds the port the system gives it there and then — never
    one picked beforehand and let go, which another process could take in between — and then learns the
    Host and origin it answers from the port it holds, as `workbench.serve` would from the policy's."""
    _instance = None

    @classmethod
    def get(cls):
        if cls._instance is None:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
            policy = dict(E.SETTINGS, workbench_port=server.server_port)
            server.RequestHandlerClass = workbench.make_handler(
                lambda work, timeout=300: E.run(work(E.client()), timeout), policy, terminal.token(),
                links=lambda trace_id: "http://langfuse.test/trace/%s" % trace_id,
                environ=dict(os.environ, ORCHESTRA_SETTINGS=cast.file()))
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls._instance = server
        return cls._instance


def port():
    return Server.get().server_port


def request(method, path, body=None, token=True, host=None, origin=None, at=None):
    """`method` on `path` of the workbench on port `at`, the process's own by default."""
    at = at or port()
    connection = http.client.HTTPConnection("127.0.0.1", at, timeout=120)
    host = host or "127.0.0.1:%d" % at
    headers = {"Host": host}
    if token:
        headers["X-Workbench-Token"] = terminal.token() if token is True else token
    if origin:
        headers["Origin"] = origin
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    connection.request(method, path, body=data, headers=headers)
    response = connection.getresponse()
    raw = response.read()
    connection.close()
    kind = response.getheader("Content-Type") or ""
    return response.status, (json.loads(raw) if "json" in kind else raw)


def settings_server(test, root, environ, call=None):
    """A workbench of the test's own over the settings of the checkout at `root`, as `environ` names them;
    its port. Settings-only tests need no Temporal call; a joined run test supplies one."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    server.RequestHandlerClass = workbench.make_handler(
        call or (lambda work, timeout=300: None),
        dict(E.SETTINGS, workbench_port=server.server_port), terminal.token(), root=root, environ=environ)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return server.server_port


class SettingsApi(unittest.TestCase):
    """The Settings view's read and Apply, over a checkout of the test's own: behind the page's token, a
    conflict when the settings changed since they were read, a refusal naming its setting, and nothing
    applied where a stack of its own was named its settings."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="orchestra-settings-api-")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, ".orchestra"))
        self.shared = {key: value for key, value in E.SETTINGS.items() if not key.startswith("_")}
        with open(os.path.join(self.root, ".orchestra", "settings.json"), "w", encoding="utf-8") as fh:
            json.dump(self.shared, fh)
        self.local = os.path.join(self.root, ".orchestra", "settings.local.json")
        self.at = settings_server(self, self.root, {})

    def ask(self, method, body=None, token=True, at=None):
        return request(method, "/api/settings", body, token=token, at=at or self.at)

    def apply(self, revision, *changes, at=None):
        return self.ask("POST", {"revision": revision, "changes": list(changes)}, at=at)

    def test_without_the_token_nothing_is_read_or_written(self):
        self.assertEqual(self.ask("GET", token=False)[0], 403)
        status, _ = self.ask("POST", {"revision": "x", "changes": [{"pointer": "/review_rounds/plan/normal", "value": 3}]},
                             token=False)
        self.assertEqual(status, 403)
        self.assertFalse(os.path.exists(self.local))

    def test_a_read_lists_the_kinds_and_an_apply_writes_only_what_it_changes(self):
        from app.agents import adapters
        from app.agents import nodes
        status, shown = self.ask("GET")
        self.assertEqual((status, shown["writable"]), (200, True))
        self.assertEqual(shown["kinds"], adapters.available(), "the kinds come from the adapters, not the page")
        self.assertEqual(shown["code_owned_review_guidance"], {
            "after_normal": nodes.CONVERGENCE_REFLECTION,
            "at_limit": nodes.FINAL_REVIEW_SUMMARY,
        }, "Settings displays the same guidance the role runner composes")
        status, after = self.apply(shown["revision"], {"pointer": "/review_rounds/plan/normal", "value": 3})
        self.assertEqual((status, after["settings"]["review_rounds"]["plan"]),
                         (200, {"normal": 3, "extended": 10}))
        with open(self.local, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"review_rounds": {"plan": {"normal": 3}}})

    def test_a_shared_file_edited_by_hand_shows_at_the_next_read(self):
        """The view is read from the files each time the page asks: an edit needs no restart to show."""
        _, before = self.ask("GET")
        profile = self.shared["roles"]["engineer"]["agent"]
        edited = json.loads(json.dumps(self.shared))
        edited["agents"][profile]["model"] = "edited-by-hand"
        with open(os.path.join(self.root, ".orchestra", "settings.json"), "w", encoding="utf-8") as fh:
            json.dump(edited, fh)
        status, after = self.ask("GET")
        self.assertEqual((status, after["settings"]["agents"][profile]["model"]), (200, "edited-by-hand"))
        self.assertNotEqual(after["revision"], before["revision"], "and an Apply read before it is stale")

    def test_a_stale_apply_is_a_conflict_and_a_refused_one_names_its_setting(self):
        _, shown = self.ask("GET")
        self.assertEqual(self.apply(shown["revision"], {"pointer": "/review_rounds/plan/normal", "value": 3})[0], 200)
        status, answer = self.apply(shown["revision"], {"pointer": "/review_rounds/build/normal", "value": 3})
        self.assertEqual(status, 409, answer)
        _, now = self.ask("GET")
        status, answer = self.apply(now["revision"], {"pointer": "/agents/codex-engineer/model", "value": "a b"})
        self.assertEqual((status, answer["pointer"]), (400, "/agents/codex-engineer/model"))
        with open(self.local, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"review_rounds": {"plan": {"normal": 3}}},
                             "neither refusal wrote anything")

    def test_a_workbench_named_its_settings_applies_nothing_and_leaves_the_checkouts_alone(self):
        with open(self.local, "w", encoding="utf-8") as fh:
            json.dump({"timeout_seconds": 90}, fh)
        with open(self.local, "rb") as fh:
            before = fh.read()
        named = os.path.join(self.root, "a-stack-of-its-own.json")
        with open(named, "w", encoding="utf-8") as fh:
            json.dump(self.shared, fh)
        at = settings_server(self, self.root, {"ORCHESTRA_SETTINGS": named})
        status, shown = self.ask("GET", at=at)
        self.assertEqual((status, shown["writable"]), (200, False))
        status, answer = self.apply(shown["revision"], {"pointer": "/review_rounds/plan/normal", "value": 3}, at=at)
        self.assertEqual(status, 403, answer)
        with open(self.local, "rb") as fh:
            self.assertEqual(fh.read(), before, "the operator's own settings, byte for byte")

    def test_the_page_offers_the_view_and_serves_its_module(self):
        host = "127.0.0.1:%d" % self.at
        status, page = request("GET", "/", token=False, host=host, at=self.at)
        self.assertEqual(status, 200)
        self.assertIn(b'href="#settings"', page)
        self.assertIn(b'id="view-settings"', page)
        status, module = request("GET", "/settings.js", token=False, host=host, at=self.at)
        self.assertEqual(status, 200)
        self.assertIn(b"/api/settings", module)


class Calls(unittest.TestCase):
    """The one event loop every request's call to Temporal runs on."""

    def test_work_that_outlives_its_limit_is_cancelled_rather_than_finishing_unseen(self):
        async def connect():
            return object()
        calls = workbench.Loop(connect)
        self.addCleanup(calls.loop.call_soon_threadsafe, calls.loop.stop)
        finished = threading.Event()

        async def slow(client):
            await asyncio.sleep(1)
            finished.set()
        with self.assertRaises(TimeoutError):
            calls.call(slow, timeout=0.2)
        self.assertFalse(finished.wait(3), "the page was told it failed, so the work must not go on to finish")

    def test_browser_disconnect_does_not_turn_a_response_into_a_gateway_error(self):
        handler = workbench.make_handler(None, E.SETTINGS, "fixture-token")
        request = object.__new__(handler)
        request.send_response = Mock()
        request.send_header = Mock()
        request.log_message = Mock()
        request.end_headers = Mock()
        request.wfile = Mock()
        for endpoint, failure in ((request.end_headers, BrokenPipeError()),
                                  (request.wfile.write, ConnectionResetError())):
            with self.subTest(failure=type(failure).__name__):
                endpoint.side_effect = failure
                try:
                    request._send(200, {})
                finally:
                    endpoint.side_effect = None
        self.assertEqual(request.send_response.call_count, 2)
        self.assertEqual(request.log_message.call_count, 2)


class Access(unittest.TestCase):
    def test_the_api_needs_the_token_and_refuses_another_origin_or_host(self):
        self.assertEqual(request("GET", "/api/repos")[0], 200)
        self.assertEqual(request("GET", "/api/repos", token=False)[0], 403)
        self.assertEqual(request("GET", "/api/repos", token="wrong")[0], 403)
        self.assertEqual(request("GET", "/api/flows", token=False)[0], 403)
        self.assertEqual(request("POST", "/api/runs", {"task": "x"}, origin="http://evil.example")[0], 403)
        self.assertEqual(request("GET", "/", host="evil.example:%d" % port())[0], 403, "a rebound name is refused")
        self.assertEqual(request("POST", "/api/runs", {"task": "x"}, token=False)[0], 403)

    def test_the_page_carries_its_config_and_forbids_framing(self):
        status, page = request("GET", "/", token=False)
        self.assertEqual(status, 200)
        config = json.loads(page.split(b'<script id="config" type="application/json">')[1].split(b"</script>")[0])
        self.assertEqual(config["token"], terminal.token())
        self.assertEqual(config["terminal_ports"], {name: target["terminal_port"]
                                                    for name, target in E.SETTINGS["targets"].items()})
        # The size every worker gives an agent's terminal, from its one owner: the page draws that grid.
        self.assertEqual(config["terminal_size"], {"cols": terminal.COLS, "rows": terminal.ROWS,
                                                   "min_rows": terminal.MIN_ROWS, "max_rows": terminal.MAX_ROWS})
        connection = http.client.HTTPConnection("127.0.0.1", port())
        connection.request("GET", "/", headers={"Host": "127.0.0.1:%d" % port()})
        response = connection.getresponse()
        response.read()
        self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))

    def test_every_file_the_page_loads_is_served_as_its_type(self):
        """The scripts and styles the page names, and every module those scripts import, each served as the
        type a browser runs it as: a module the server does not serve is a page that never starts. Its tab's
        icon among them: a browser asks for one of every page, and one it is not given is an error in the
        console at every load."""
        kinds = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
        page = request("GET", "/", token=False)[1].decode("utf-8")
        wanted, served = re.findall(r'(?:src|href)="(/[^"]+\.(?:js|css|svg))"', page), set()
        while wanted:
            path = wanted.pop()
            if path in served:
                continue
            connection = http.client.HTTPConnection("127.0.0.1", port(), timeout=60)
            connection.request("GET", path, headers={"Host": "127.0.0.1:%d" % port()})
            response = connection.getresponse()
            body = response.read().decode("utf-8")
            connection.close()
            self.assertEqual(response.status, 200, path)
            self.assertTrue(response.getheader("Content-Type").startswith(kinds[posixpath.splitext(path)[1]]), path)
            served.add(path)
            if path.endswith(".js") and not path.startswith("/vendor/"):
                wanted += [posixpath.normpath(posixpath.join(posixpath.dirname(path), module)) for module in
                           re.findall(r'''^\s*(?:import|export)\b[^;]*?["'](\.{1,2}/[^"']+)["']''', body, re.MULTILINE)]
        self.assertIn("/app.js", served)
        self.assertEqual(re.findall(r'<link rel="icon" href="([^"]+)"', page), ["/favicon.svg"],
                         "the page names its own icon, so no browser asks for one the server does not hold")
        self.assertIn("/favicon.svg", served)


class Ports(unittest.TestCase):
    def test_workbenches_in_processes_of_their_own_bind_ports_of_their_own_at_once(self):
        """Each class of a parallel run is a process with a workbench of its own: several bind together,
        each on a port of its own, and none is refused one another took."""
        script = ("import sys, time; sys.path[:0] = [%r]; "
                  "from tests.interfaces import test_workbench as T; "
                  "print(T.Server.get().server_port, flush=True); time.sleep(3)") % PKG
        children = [subprocess.Popen([sys.executable, "-c", script], cwd=PKG, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True) for _ in range(4)]
        said = [child.communicate(timeout=120) for child in children]
        self.assertEqual([child.returncode for child in children], [0] * 4, [err[-500:] for _, err in said])
        ports = [int(out.split()[-1]) for out, _ in said]
        self.assertEqual(len(set(ports)), 4, "each on a port of its own: %s" % ports)


class Health(unittest.TestCase):
    """What the stack can do now — Temporal and each host's worker — as its one owner reads it."""

    def test_it_reports_temporal_and_each_hosts_worker_and_what_it_manages(self):
        stack_as(self, down=("windows",))
        status, health = request("GET", "/api/health")
        self.assertEqual(status, 200, health)
        self.assertEqual((health["temporal"], health["hosts"]), ("up", {"wsl": "up", "windows": "down"}))
        self.assertIn({"queue": E.WORKFLOW_QUEUE, "host": "wsl", "polled": True}, health["queues"])
        self.assertEqual({part["name"]: (part["state"], part["managed"]) for part in health["components"]},
                         {"temporal": ("up", True), "wsl": ("up", True), "windows": ("down", True)},
                         "the deployment's stack manages all three")

    def test_temporal_out_of_reach_is_reported_not_failed(self):
        stack_as(self)
        status_before = stack.status

        async def unreachable(policy, client=None, error=None):
            if client is not None:
                raise runs.Refusal("Temporal is not reachable at localhost:7233")
            return await status_before(policy, client, error)
        stack.status = unreachable
        self.addCleanup(setattr, stack, "status", status_before)
        status, health = request("GET", "/api/health")
        self.assertEqual((status, health["temporal"]), (200, "down"))
        self.assertIn("not reachable", health["error"])
        self.assertEqual(health["hosts"], {"wsl": "unknown", "windows": "unknown"})
        self.assertEqual([part["state"] for part in health["components"][1:]], ["running", "running"],
                         "the workers' processes are still read, though whether they poll cannot be")


class StackControl(unittest.TestCase):
    """The page's stack controls reach the stack's one owner, and nothing else."""

    def test_an_action_goes_to_the_owner_and_answers_with_what_each_part_came_to(self):
        stack_as(self)
        asked = []

        def stop(policy, component=None, progress=None):
            asked.append(component)
            return [{"component": component, "ok": True, "said": "stopped"}]
        self.addCleanup(setattr, stack, "ACTIONS", stack.ACTIONS)
        stack.ACTIONS = dict(stack.ACTIONS, stop=stop)
        status, body = request("POST", "/api/stack", {"action": "stop", "component": "windows"})
        self.assertEqual(status, 200, body)
        self.assertEqual((asked, body["results"][0]["said"]), (["windows"], "stopped"))
        self.assertEqual([part["name"] for part in body["health"]["components"]], ["temporal", "wsl", "windows"],
                         "with the stack's reading after it")

    def test_the_whole_stack_as_the_page_asks_for_it_reaches_the_owner_as_every_part(self):
        """The page's whole-stack buttons name no part — `component` null — which reaches the owner as the
        whole stack, as a request naming none does."""
        stack_as(self)
        asked = []

        def stop(policy, component=None, progress=None):
            asked.append(component)
            return [{"component": part, "ok": True, "said": "stopped"} for part in ("wsl", "windows", "temporal")]
        self.addCleanup(setattr, stack, "ACTIONS", stack.ACTIONS)
        stack.ACTIONS = dict(stack.ACTIONS, stop=stop)
        status, body = request("POST", "/api/stack", {"action": "stop", "component": None})
        self.assertEqual((status, asked), (200, [None]), body)

    def test_what_the_owner_does_not_do_is_refused(self):
        self.assertEqual(request("POST", "/api/stack", {"action": "delete"})[0], 400)
        self.assertEqual(request("POST", "/api/stack", {"action": "start", "component": "workbench"})[0], 400,
                         "the Workbench never manages its own process")
        self.assertEqual(request("POST", "/api/stack", {"action": "stop"}, token=False)[0], 403)

    def test_the_page_shares_one_reading_until_a_stack_action_drops_it(self):
        """The page asks three ways every few seconds, and a Windows worker's process takes half a
        second to read; after an action the page must never be shown the reading from before it."""
        stack_as(self)
        reads = []
        read = stack.mechanics

        def counted(policy, component, action, *more):
            reads.append(component)
            return read(policy, component, action, *more)
        stack.mechanics = counted
        self.addCleanup(setattr, workbench, "READING_SECONDS", workbench.READING_SECONDS)
        workbench.READING_SECONDS = 600
        self.addCleanup(setattr, stack, "ACTIONS", stack.ACTIONS)
        stack.ACTIONS = dict(stack.ACTIONS, restart=lambda policy, component=None, progress=None: [])
        request("POST", "/api/stack", {"action": "restart", "component": "wsl"})    # starts from a fresh reading
        before = len(reads)
        request("GET", "/api/health")
        request("GET", "/api/health")
        self.assertEqual(len(reads), before, "the requests of the window share the reading")
        request("POST", "/api/stack", {"action": "restart", "component": "wsl"})
        self.assertGreater(len(reads), before, "a stack action reads the stack afresh")

    def test_a_second_action_while_one_runs_is_refused_as_busy(self):
        stack_as(self)
        with stack._exclusive():
            status, body = request("POST", "/api/stack", {"action": "restart", "component": "wsl"})
        self.assertEqual(status, 409, body)


class Listing(unittest.TestCase):
    """The run list: what the operator must be able to reach, whatever else Temporal still holds."""

    class Execution:
        def __init__(self, number, running):
            self.id = "run-%02d" % number
            self.status = type("Status", (), {"name": "RUNNING" if running else "COMPLETED"})()
            self.start_time = datetime.datetime(2026, 1, 1) + datetime.timedelta(number)
            self.close_time = None if running else self.start_time
            self.task_queue = "orchestration"

    class Page:
        """One page of Temporal's listing, with the token that reads the page after it."""

        def __init__(self, items, token):
            self.items, self.next_page_token = items, token

        def __aiter__(self):
            async def listing():
                for item in self.items:
                    yield item
            return listing()

    class Client:
        """Stands in for Temporal's listing: newest first, paged, and a status filter as the server's."""

        def __init__(self, executions):
            self.executions = executions

        def list_workflows(self, query, page_size=None, next_page_token=None):
            open_only = "ExecutionStatus = 'Running'" in query
            closed_only = "ExecutionStatus != 'Running'" in query
            wanted = [execution for execution in self.executions
                      if not ((open_only and execution.status.name != "RUNNING")
                              or (closed_only and execution.status.name == "RUNNING"))]
            start = int(next_page_token) if next_page_token else 0
            items = wanted[start:start + (page_size or len(wanted))]
            end = start + len(items)
            return Listing.Page(items, str(end).encode() if end < len(wanted) else None)

    def test_a_waiting_run_is_never_dropped_and_the_older_ones_are_a_page_away(self):
        waiting = self.Execution(0, running=True)                       # the oldest run, still open
        newer = [self.Execution(number, running=False) for number in range(9, 0, -1)]
        client = self.Client(newer + [waiting])
        listed, cursor = asyncio.run(runs.runs(client, limit=3))
        self.assertEqual([run["run_id"] for run in listed][:3], ["run-09", "run-08", "run-07"],
                         "the finished runs are the newest ones, up to the limit")
        self.assertIn(waiting.id, [run["run_id"] for run in listed],
                      "an open run the operator may have to answer is listed however old it is")
        self.assertIsNotNone(cursor, "and the runs behind the limit are not lost, only a page away")
        older, after = asyncio.run(runs.runs(client, limit=3, cursor=cursor))
        self.assertEqual([run["run_id"] for run in older], ["run-06", "run-05", "run-04"])
        self.assertNotIn(waiting.id, [run["run_id"] for run in older], "open runs stay in the first page")
        self.assertIsNotNone(after)
        last, ended = asyncio.run(runs.runs(client, limit=30, cursor=after))
        self.assertEqual([run["run_id"] for run in last], ["run-03", "run-02", "run-01"])
        self.assertIsNone(ended, "the end of the history ends the listing")
        # One page owns each run: an open run listed first must not come round again as an older one,
        # where it would be cached and left showing a state it has since left.
        seen = [run["run_id"] for page in (listed, older, last) for run in page]
        self.assertEqual(len(seen), len(set(seen)), "no run is in two pages")
        self.assertEqual(sorted(seen), sorted(run.id for run in newer + [waiting]), "and none is missing")


class View(unittest.TestCase):
    """What a run is now, read from the facts the workflow and Temporal hold."""

    READING = {"hosts": {"wsl": "down", "windows": "up"},
               "queues": [{"queue": "orchestration", "host": "wsl"}, {"queue": "target:wsl:local", "host": "wsl"},
                          {"queue": "target:windows:local", "host": "windows"}]}

    def listed(self, queue="orchestration", execution="RUNNING"):
        return {"run_id": "r", "execution": execution, "started": None, "closed": None, "task_queue": queue}

    def test_interactive_terminal_health_and_workspace_are_reported_without_worktree_ownership(self):
        execution = dict(self.listed(), mode="interactive")
        status = {"state": {"mode": "interactive", "repo": "team/repo", "repo_path": "/repo",
                            "workspace": "/repo/checkout", "target": "windows", "status": "LIVE"},
                  "queue": "target:windows:local"}
        view = runs.view(execution, status, self.READING)
        self.assertEqual((view.get("mode"), view.get("workspace"), view["worktree"]),
                         ("interactive", "/repo/checkout", None))
        self.assertEqual(view["role"], "engineer")

    def test_interrupted_interactive_sessions_enter_the_existing_attention_group(self):
        execution = dict(self.listed(), mode="interactive")
        status = {"state": {"mode": "interactive", "target": "windows", "status": "INTERRUPTED", "can_resume": True},
                  "queue": "target:windows:local"}
        view = runs.view(execution, status, self.READING)
        self.assertEqual((view["state"], view["status"], view["can_resume"]), ("waiting", "INTERRUPTED", True))

    def test_a_live_interactive_session_enters_attention_if_its_worker_was_replaced(self):
        execution = dict(self.listed(), mode="interactive")
        status = {"state": {"mode": "interactive", "target": "windows", "status": "LIVE", "terminal_pid": 123},
                  "queue": "target:windows:local"}
        reading = dict(self.READING, components=[{"name": "windows", "pid": 456, "state": "up"}])
        view = runs.view(execution, status, reading)
        self.assertEqual((view["state"], view["status"]), ("waiting", "INTERRUPTED"))

    def test_sidebar_can_distinguish_repositories_with_the_same_name(self):
        for path, shown in ((r"E:\one\cache", "/mnt/e/one/cache"), ("/other/cache", "/other/cache")):
            status = {"state": {"repo": "cache", "repo_path": path, "worktree_path": "/worktrees/run"}}
            view = runs.view(self.listed(), status, self.READING)
            self.assertEqual((view["repo"], view["repo_path"]), ("cache", shown))
        view = runs.view(self.listed(), None, self.READING)
        self.assertIsNone(view["repo"])
        self.assertIsNone(view["repo_path"])

    def test_a_run_that_is_stopping_says_so_and_takes_no_answer(self):
        status = {"state": {"status": "STOPPING", "current": {"stage": "merge", "role": None, "since": "t"}},
                  "stop": None, "queue": "target:wsl:host"}
        view = runs.view(self.listed(), status, {"hosts": {"wsl": "up"}, "queues": []})
        self.assertEqual((view["state"], view["stage"], view["actions"]), ("stopping", "merge", []))

    def test_a_failed_stage_says_its_failure_and_takes_continue(self):
        status = {"state": {}, "queue": "target:wsl:local",
                  "stop": {"id": "r:3", "reason": "failed", "feedback": "agent_exit: plan failed rc=1\nsee its logs",
                           "hint": "fix the cause, then continue", "phase": "plan", "todo": None,
                           "actions": ["continue"], "since": "t"}}
        view = runs.view(self.listed(), status, {"hosts": {"wsl": "up"}, "queues": []})
        self.assertEqual((view["state"], view["failure"], view["actions"]),
                         ("failed", "agent_exit: plan failed rc=1\nsee its logs", ["continue"]))

    def test_a_run_is_blocked_by_the_down_worker_of_a_queue_it_needs(self):
        status = {"state": {}, "stop": None, "queue": "target:windows:local"}
        self.assertEqual(runs.view(self.listed(), status, self.READING)["blocked_by"], ["wsl"],
                         "the WSL worker runs its workflow, and is down; the Windows one it also needs is up")

    def test_a_run_is_blocked_by_its_target_hosts_worker_alone_and_a_run_elsewhere_is_not(self):
        """The workflow worker up and the Windows one down: a Windows run is blocked by it, and a WSL run is
        not — a WSL run never waits on the Windows worker."""
        reading = dict(self.READING, hosts={"wsl": "up", "windows": "down"})
        on_windows = {"state": {}, "stop": None, "queue": "target:windows:local"}
        on_wsl = {"state": {}, "stop": None, "queue": "target:wsl:local"}
        self.assertEqual(runs.view(self.listed(), on_windows, reading)["blocked_by"], ["windows"])
        self.assertEqual(runs.view(self.listed(), on_wsl, reading)["blocked_by"], [])

    def test_draining_is_an_update_notice_not_a_claim_that_current_work_is_down(self):
        reading = dict(self.READING, hosts={"wsl": "up", "windows": "down"},
                       components=[{"name": "windows", "state": "draining"}])
        status = {"state": {"current": {"stage": "build", "role": "engineer"}},
                  "stop": None, "queue": "target:windows:local"}
        shown = runs.view(self.listed(), status, reading)
        self.assertEqual(shown["blocked_by"], [])
        self.assertEqual(shown["draining_by"], ["windows"])
        self.assertEqual(shown["role"], "engineer")
        self.assertEqual(reading["hosts"]["windows"], "down", "new activity admission remains unavailable")

    def test_a_run_whose_status_cannot_be_read_is_blocked_by_the_worker_its_listing_names(self):
        self.assertEqual(runs.view(self.listed(), None, self.READING)["blocked_by"], ["wsl"],
                         "a query needs the workflow worker; the listing still says which queue it runs on")

    def test_a_run_on_another_stacks_queues_is_not_this_readings_to_judge(self):
        status = {"state": {}, "stop": None, "queue": "target:wsl:demo1"}
        self.assertEqual(runs.view(self.listed("orchestration:demo1"), status, self.READING)["blocked_by"], [],
                         "a demo's run shown here offers no start of this stack's worker")


@unittest.skipIf(sys.platform.startswith("win"), "the workbench runs on WSL, where repos.json's paths are")
class Kept(unittest.TestCase):
    """What a closed run kept, as the one rule the page, the worktree view and the removal read says."""

    @staticmethod
    def listed(execution="CANCELED"):
        return {"run_id": "r1", "execution": execution}

    @staticmethod
    def status(**state):
        return {"state": dict({"worktree_path": "/fake/worktree/r1"}, **state)}

    def test_only_a_closed_run_that_made_a_worktree_it_neither_merged_nor_removed_keeps_one(self):
        self.assertIsNone(runs.not_kept(self.listed(), self.status(status="STOPPED")))
        self.assertIsNone(runs.not_kept(self.listed("TERMINATED"), self.status(status="READY_FOR_HUMAN")))
        self.assertIsNone(runs.not_kept(self.listed(), self.status(status="STOPPED"), "FAILED"),
                          "a removal git refused leaves the work where it was")
        self.assertIn("still open", runs.not_kept(self.listed("RUNNING"), None))
        for status in ("MERGED", "DISCARDED"):
            self.assertIn("nothing of it was kept", runs.not_kept(self.listed(), self.status(status=status)))
        self.assertIn("never made a worktree", runs.not_kept(self.listed(), {"state": {"status": "STOPPED"}}))
        self.assertIn("removed already", runs.not_kept(self.listed(), self.status(status="STOPPED"), "COMPLETED"))

    def test_a_rejected_runs_cleanup_stands_where_its_ending_and_its_removal_say(self):
        rejected = self.status(status="REJECTED")
        self.assertEqual(runs.cleanup(self.listed(), rejected), "required", "rejected, and no removal took its work")
        self.assertEqual(runs.cleanup(self.listed(), rejected, "RUNNING"), "removing")
        self.assertEqual(runs.cleanup(self.listed(), rejected, "FAILED"), "required", "a removal git refused")
        self.assertIsNone(runs.cleanup(self.listed(), rejected, "COMPLETED"), "cleaned up")
        self.assertIsNone(runs.cleanup(self.listed(), {"state": {"status": "REJECTED"}}), "it never made a worktree")
        self.assertIsNone(runs.cleanup(self.listed(), self.status(status="STOPPED")), "a stopped run is not rejected")
        self.assertIsNone(runs.cleanup(self.listed(), None), "a status that cannot be read says nothing of it")


class HistoryRead(unittest.TestCase):
    """What `client.history` reads from events as Temporal writes them, in every order a run takes: a turn's time is
    from when a worker took it; each engineer turn's change is the one the reviews around it judged, never another
    turn's; and each answer sits after the turn it followed, in the phase of the step it answered."""

    T0 = datetime.datetime(2026, 10, 1, 12, 0, tzinfo=datetime.timezone.utc)

    def read(self, script):
        """The history of a run whose events are `script`'s, each step as Temporal writes it:
        ("turn", stage, phase, episode, round, result) a role turn queued, taken and completed; ("failed", stage, phase,
        episode, round) one that failed; ("step", name, result) a step no role takes, completed; ("answer", action) an
        accepted answer; ("wait", minutes) time passing."""
        from google.protobuf.timestamp_pb2 import Timestamp
        from temporalio.api.common.v1 import ActivityType, Payloads
        from temporalio.api.history.v1 import (ActivityTaskCompletedEventAttributes, ActivityTaskFailedEventAttributes,
                                               ActivityTaskScheduledEventAttributes, ActivityTaskStartedEventAttributes,
                                               HistoryEvent, WorkflowExecutionUpdateAcceptedEventAttributes)
        from temporalio.api.update.v1 import Input, Meta, Request
        from temporalio.converter import DataConverter

        events, clock, stops = [], [0.0], [0]

        def payloads(value):
            return Payloads(payloads=E.run(DataConverter.default.encode([value])))

        def event(**attributes):
            stamp = Timestamp()
            stamp.FromDatetime(self.T0 + datetime.timedelta(minutes=clock[0]))
            events.append(HistoryEvent(event_id=len(events) + 1, event_time=stamp, **attributes))
            clock[0] += 1
            return len(events)

        def scheduled(stage, phase, episode, round_number):
            return event(activity_task_scheduled_event_attributes=ActivityTaskScheduledEventAttributes(
                activity_type=ActivityType(name="run_role"), input=payloads(
                    {"stage": stage, "state": {"phase": phase, "episode": episode, "round": round_number - 1}})))

        for step in script:
            if step[0] == "turn":
                of = scheduled(*step[1:5])
                event(activity_task_started_event_attributes=ActivityTaskStartedEventAttributes(scheduled_event_id=of))
                event(activity_task_completed_event_attributes=ActivityTaskCompletedEventAttributes(
                    scheduled_event_id=of, result=payloads(step[5])))
            elif step[0] == "failed":
                of = scheduled(*step[1:5])
                event(activity_task_failed_event_attributes=ActivityTaskFailedEventAttributes(scheduled_event_id=of))
            elif step[0] == "step":
                of = event(activity_task_scheduled_event_attributes=ActivityTaskScheduledEventAttributes(
                    activity_type=ActivityType(name=step[1]), input=payloads({"state": {}})))
                event(activity_task_completed_event_attributes=ActivityTaskCompletedEventAttributes(
                    scheduled_event_id=of, result=payloads(step[2])))
            elif step[0] == "answer":
                stops[0] += 1
                stop = "r1:%d" % stops[0]
                event(workflow_execution_update_accepted_event_attributes=WorkflowExecutionUpdateAcceptedEventAttributes(
                    accepted_request=Request(meta=Meta(update_id="answer:" + stop), input=Input(
                        name="answer", args=payloads({"stop": stop, "action": step[1]})))))
            else:
                clock[0] += step[1]

        class Handle:
            async def fetch_history_events(self):
                for each in events:
                    yield each

        class Client:
            data_converter = DataConverter.default

            def get_workflow_handle(self, run_id):
                return Handle()

        return E.run(runs.history(Client(), "r1"))

    @staticmethod
    def changes(record):
        """Each engineer turn's change, by its key."""
        return {"%s:%d:%d" % (turn["stage"], turn["episode"], turn["round"]): turn["change"]
                for turn in record["turns"] if "change" in turn}

    def test_review_boundaries_preserve_the_completed_turn_identity_for_names(self):
        record = self.read([("turn", "build", "build", 3, 2, {}), ("answer", "revise"),
                            ("failed", "verify", "build", 4, 1), ("answer", "continue")])
        self.assertEqual([row["after"] for row in record["review"]["boundaries"]],
                         ["build:3:2", "build:3:2"])

    @staticmethod
    def answers(record):
        return [(answer["action"], answer["after"], answer["phase"]) for answer in record["answers"]]

    def test_a_turn_queued_long_before_a_worker_took_it_lasts_from_its_start(self):
        record = self.read([("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"}), ("answer", "approve"),
                            ("failed", "build", "build", 2, 1), ("wait", 20), ("answer", "continue"),
                            # No worker took it for twenty minutes; it then ran for a minute.
                            ("turn", "build", "build", 2, 1, {})])
        build = record["turns"][-1]
        self.assertEqual(datetime.datetime.fromisoformat(build["ended"]) -
                         datetime.datetime.fromisoformat(build["started"]), datetime.timedelta(minutes=1),
                         "from its start, not from when it was queued")
        self.assertEqual([turn["stage"] for turn in record["turns"]], ["assess", "build"], "the failed build is no turn")
        attempts = record["attempts"]
        self.assertEqual([row["status"] for row in attempts], ["completed", "failed", "completed"])
        self.assertIsNone(attempts[1]["started"], "an unrecorded start is unknown, never queue time")
        self.assertEqual(attempts[-1]["role"], "engineer")

    def test_a_live_attempt_uses_temporals_last_started_time_not_its_queue_time(self):
        from types import SimpleNamespace
        from unittest import mock
        from temporalio.api.workflow.v1 import PendingActivityInfo
        from temporalio.client import WorkflowExecutionStatus
        pending = PendingActivityInfo(activity_id="a1")
        pending.last_started_time.FromDatetime(self.T0)
        described = SimpleNamespace(id="r1", status=WorkflowExecutionStatus.RUNNING, start_time=self.T0,
                                    close_time=None, task_queue="q", raw_description=SimpleNamespace(
                                        pending_activities=[pending]))
        row = {"activity_id": "a1", "started": None, "ended": None, "status": "queued"}
        handle = SimpleNamespace(describe=mock.AsyncMock(return_value=described))
        client = SimpleNamespace(get_workflow_handle=lambda run_id: handle)
        with mock.patch.object(runs, "history", mock.AsyncMock(return_value={"attempts": [row]})):
            result = E.run(runs.timings(client, "r1"))
        self.assertEqual(result["attempts"][0]["started"], self.T0.isoformat())
        self.assertEqual(result["attempts"][0]["status"], "running")

    def test_accounting_uses_the_recorded_trace_id_instead_of_deriving_one(self):
        record = self.read([("step", "open_run", {"trace_id": "e" * 32})])
        self.assertEqual(record.get("trace_id"), "e" * 32)

    def test_patch_loops_in_both_phases_then_revisions_to_each_role(self):
        record = self.read([
            ("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"}),
            ("turn", "plan", "plan", 1, 2, {}),
            ("turn", "assess", "plan", 1, 2, {"judged_tree": "t2", "assessed_tree": "t2"}), ("answer", "approve"),
            ("turn", "build", "build", 2, 1, {}), ("turn", "verify", "build", 2, 1, {"judged_tree": "t3"}),
            ("turn", "build", "build", 2, 2, {}),
            ("turn", "verify", "build", 2, 2, {"judged_tree": "t4", "verified_tree": "t4"}), ("answer", "revise"),
            ("turn", "build", "build", 3, 1, {}),
            ("turn", "verify", "build", 3, 1, {"judged_tree": "t5", "verified_tree": "t5"}), ("answer", "revise"),
            # Sent back to the architect: it verifies again, and no engineer turn comes between.
            ("turn", "verify", "build", 4, 1, {"judged_tree": "t5", "verified_tree": "t5"}), ("answer", "merge")])
        self.assertEqual(self.changes(record), {
            "plan:1:1": {"base": None, "tree": "t1", "turns": ["plan:1:1"]},
            "plan:1:2": {"base": "t1", "tree": "t2", "turns": ["plan:1:2"]},
            "build:2:1": {"base": "t2", "tree": "t3", "turns": ["build:2:1"]},
            "build:2:2": {"base": "t3", "tree": "t4", "turns": ["build:2:2"]},
            "build:3:1": {"base": "t4", "tree": "t5", "turns": ["build:3:1"]}},
            "each round's own change: after a PATCH, only what the engineer changed in answer to it")
        self.assertEqual(self.answers(record), [("approve", "assess:1:2", "plan"), ("revise", "verify:2:2", "build"),
                                                ("revise", "verify:3:1", "build"), ("merge", "verify:4:1", "build")])

    def test_a_review_that_recorded_no_tree_joins_the_turns_around_it_once(self):
        """A run recorded before a PATCH returned its tree, or a review the worktree moved under: the turns on either
        side of it cannot be told apart, so their change is shown once, on the later turn, and the earlier one points
        to it — never the same change twice."""
        record = self.read([
            ("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"assessed_tree": "t1"}),
            ("answer", "approve"),
            ("turn", "build", "build", 2, 1, {}), ("turn", "verify", "build", 2, 1, {}),
            ("turn", "build", "build", 2, 2, {}), ("turn", "verify", "build", 2, 2, {}),
            ("turn", "build", "build", 2, 3, {}), ("turn", "verify", "build", 2, 3, {"verified_tree": "t4"})])
        self.assertEqual(self.changes(record), {
            "plan:1:1": {"base": None, "tree": "t1", "turns": ["plan:1:1"]},
            "build:2:1": {"with": "build:2:3"}, "build:2:2": {"with": "build:2:3"},
            "build:2:3": {"base": "t1", "tree": "t4", "turns": ["build:2:1", "build:2:2", "build:2:3"]}})
        pairs = [(change["base"], change["tree"]) for change in self.changes(record).values() if "tree" in change]
        self.assertEqual(len(pairs), len(set(pairs)), "no change is shown for two turns")

    def test_a_turn_no_review_has_judged_yet_is_pending(self):
        record = self.read([("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"}),
                            ("answer", "approve"), ("turn", "build", "build", 2, 1, {})])
        self.assertEqual(self.changes(record)["build:2:1"], {"pending": True})
        self.assertEqual(self.changes(record)["plan:1:1"], {"base": None, "tree": "t1", "turns": ["plan:1:1"]})
        # Judged since, but by a review that recorded no tree, and none after it: said so, never pending.
        record = self.read([("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"}),
                            ("answer", "approve"), ("turn", "build", "build", 2, 1, {}),
                            ("turn", "verify", "build", 2, 1, {})])
        self.assertEqual(self.changes(record)["build:2:1"], {"unrecorded": True})

    def test_a_closeouts_change_is_from_the_tree_the_architect_verified_to_the_tree_it_left(self):
        """A closeout records the tree it left itself, and no review follows it: its change is what the operator
        alone judges at the final gate. A change reopened starts again from the tree the architect verified."""
        record = self.read([
            ("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"}),
            ("answer", "approve"),
            ("turn", "build", "build", 2, 1, {}),
            ("turn", "verify", "build", 2, 1, {"judged_tree": "t2", "verified_tree": "t2"}),
            ("turn", "closeout", "closeout", 3, 1, {"final_tree": "t3"}), ("answer", "revise"),
            ("turn", "build", "build", 4, 1, {}),
            ("turn", "verify", "build", 4, 1, {"judged_tree": "t4", "verified_tree": "t4"}),
            ("turn", "closeout", "closeout", 5, 1, {"final_tree": "t5"}), ("answer", "merge")])
        self.assertEqual(self.changes(record), {
            "plan:1:1": {"base": None, "tree": "t1", "turns": ["plan:1:1"]},
            "build:2:1": {"base": "t1", "tree": "t2", "turns": ["build:2:1"]},
            "closeout:3:1": {"base": "t2", "tree": "t3", "turns": ["closeout:3:1"]},
            "build:4:1": {"base": "t2", "tree": "t4", "turns": ["build:4:1"]},
            "closeout:5:1": {"base": "t4", "tree": "t5", "turns": ["closeout:5:1"]}})
        self.assertEqual(self.answers(record), [("approve", "assess:1:1", "plan"),
                                                ("revise", "closeout:3:1", "closeout"),
                                                ("merge", "closeout:5:1", "closeout")])

    def test_a_closeout_recorded_under_its_trees_first_name_keeps_its_change(self):
        """The first closeouts named the tree they left `closeout_tree`: a run recorded then still shows what its
        closeout changed."""
        record = self.read([
            ("turn", "build", "build", 2, 1, {}),
            ("turn", "verify", "build", 2, 1, {"judged_tree": "t2", "verified_tree": "t2"}),
            ("turn", "closeout", "closeout", 3, 1, {"closeout_tree": "t3"}), ("answer", "merge")])
        self.assertEqual(self.changes(record)["closeout:3:1"], {"base": "t2", "tree": "t3", "turns": ["closeout:3:1"]})

    def test_a_runs_first_change_is_read_from_the_commit_its_worktree_was_made_at(self):
        """Not from whatever its worktree's last commit is when the row is opened: the controller commits there."""
        record = self.read([
            ("step", "create_worktree", {"worktree_path": "/w", "base_tip": "c0"}),
            ("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"})])
        self.assertEqual(self.changes(record), {"plan:1:1": {"base": "c0", "tree": "t1", "turns": ["plan:1:1"]}})

    def test_a_base_brought_into_the_worktree_is_no_turns_change(self):
        """The base came in with a conflict, then again without one: the engineer's change is what it did to the
        tree that left, and the commits the base brought are in no row."""
        record = self.read([
            ("step", "create_worktree", {"worktree_path": "/w", "base_tip": "c0"}),
            ("turn", "plan", "plan", 1, 1, {}),
            ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1", "assessed_tree": "t1"}), ("answer", "approve"),
            ("turn", "build", "build", 2, 1, {}),
            ("turn", "verify", "build", 2, 1, {"judged_tree": "t2", "verified_tree": "t2"}),
            ("step", "reconcile", {"moved": True, "base_tip": "c1", "files": ["app.txt"], "tree": "t2-and-c1"}),
            ("turn", "build", "build", 3, 1, {}),
            ("turn", "verify", "build", 3, 1, {"judged_tree": "t3", "verified_tree": "t3"}),
            ("step", "reconcile", {"moved": True, "base_tip": "c2", "files": [], "tree": "t3-and-c2"}),
            ("turn", "verify", "build", 4, 1, {"judged_tree": "t3-and-c2", "verified_tree": "t3-and-c2"}),
            ("step", "reconcile", {"moved": False}),
            ("turn", "closeout", "closeout", 5, 1, {"final_tree": "t4"}), ("answer", "merge")])
        self.assertEqual(self.changes(record), {
            "plan:1:1": {"base": "c0", "tree": "t1", "turns": ["plan:1:1"]},
            "build:2:1": {"base": "t1", "tree": "t2", "turns": ["build:2:1"]},
            "build:3:1": {"base": "t2-and-c1", "tree": "t3", "turns": ["build:3:1"]},
            "closeout:5:1": {"base": "t3-and-c2", "tree": "t4", "turns": ["closeout:5:1"]}},
            "the resolving build from the tree the base left, never from the tree judged before it came")

    def test_control_a_run_that_recorded_no_commit_reads_its_first_change_from_its_worktrees_last(self):
        record = self.read([("step", "create_worktree", {"worktree_path": "/w"}),
                            ("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"})])
        self.assertEqual(self.changes(record), {"plan:1:1": {"base": None, "tree": "t1", "turns": ["plan:1:1"]}})

    def test_a_failed_step_continued_sits_in_its_own_phase_after_the_turn_before_it(self):
        record = self.read([
            ("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"}),
            ("answer", "approve"), ("failed", "build", "build", 2, 1), ("answer", "continue"),
            ("turn", "build", "build", 2, 1, {}), ("turn", "verify", "build", 2, 1, {"judged_tree": "t2"}),
            ("answer", "discard")])
        self.assertEqual(self.answers(record), [("approve", "assess:1:1", "plan"), ("continue", "assess:1:1", "build"),
                                                ("discard", "verify:2:1", "build")])
        self.assertEqual(self.changes(record)["build:2:1"], {"base": "t1", "tree": "t2", "turns": ["build:2:1"]},
                         "the failed attempt is no turn, and the one that ran owns the change")

    def test_a_plan_assessed_again_after_it_changed_keeps_that_change_out_of_the_build(self):
        """An approval that finds the plan changed since its pass assesses it again, with no engineer turn: the
        change between is nobody's turn, and the build's starts from what that second assessment judged."""
        record = self.read([
            ("turn", "plan", "plan", 1, 1, {}), ("turn", "assess", "plan", 1, 1, {"judged_tree": "t1"}),
            ("answer", "approve"), ("turn", "assess", "plan", 2, 1, {"judged_tree": "t2"}), ("answer", "approve"),
            ("turn", "build", "build", 3, 1, {}), ("turn", "verify", "build", 3, 1, {"judged_tree": "t3"})])
        self.assertEqual(self.changes(record), {"plan:1:1": {"base": None, "tree": "t1", "turns": ["plan:1:1"]},
                                                "build:3:1": {"base": "t2", "tree": "t3", "turns": ["build:3:1"]}})
        self.assertEqual(self.answers(record), [("approve", "assess:1:1", "plan"), ("approve", "assess:2:1", "plan")])

    def test_research_first_then_a_blocker_answered_with_guidance(self):
        record = self.read([
            ("turn", "research", "research", 1, 1, {"output": "brief"}), ("answer", "approve"),
            ("turn", "plan", "plan", 2, 1, {}), ("turn", "assess", "plan", 2, 1, {"judged_tree": "t1"}),
            ("answer", "guide"),
            ("turn", "plan", "plan", 3, 1, {}), ("turn", "assess", "plan", 3, 1, {"judged_tree": "t2"}),
            ("answer", "approve")])
        self.assertEqual(self.changes(record), {"plan:2:1": {"base": None, "tree": "t1", "turns": ["plan:2:1"]},
                                                "plan:3:1": {"base": "t1", "tree": "t2", "turns": ["plan:3:1"]}},
                         "research changes no file and owns no change")
        self.assertEqual(self.answers(record), [("approve", "research:1:1", "research"), ("guide", "assess:2:1", "plan"),
                                                ("approve", "assess:3:1", "plan")])

    def test_a_tree_less_blocker_answered_with_guidance_joins_the_plans_of_two_episodes_once(self):
        """The same stage and round in two episodes, a review that recorded no tree between them: their change is one,
        on the later, and the earlier points to that one by its own key — never to itself."""
        record = self.read([
            ("turn", "plan", "plan", 2, 1, {}), ("turn", "assess", "plan", 2, 1, {}), ("answer", "guide"),
            ("turn", "plan", "plan", 3, 1, {}), ("turn", "assess", "plan", 3, 1, {"judged_tree": "t2"})])
        self.assertEqual(self.changes(record), {
            "plan:2:1": {"with": "plan:3:1"},
            "plan:3:1": {"base": None, "tree": "t2", "turns": ["plan:2:1", "plan:3:1"]}})
        self.assertEqual(self.answers(record), [("guide", "assess:2:1", "plan")])

    def test_an_answer_before_any_turn_follows_none(self):
        record = self.read([("answer", "continue"), ("turn", "plan", "plan", 1, 1, {})])
        self.assertEqual(self.answers(record), [("continue", None, None)])
        self.assertEqual(self.changes(record), {"plan:1:1": {"pending": True}})


def recorded(agent):
    """`agent`, leaving each turn's prompt and output in its run's logs under the name its activity gave the
    turn, as the host's terminal runner records them."""
    def run(worktree, argv, run_dir, name, prompt, timeout_seconds, env, *, kind):
        rc, out = agent(worktree, argv, run_dir, name, prompt, timeout_seconds, env, kind=kind)
        logs = os.path.join(run_dir, "logs")
        os.makedirs(logs, exist_ok=True)
        for ext, text in (("prompt", prompt), ("out", out)):
            with open(os.path.join(logs, "%s.%s" % (name, ext)), "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
        return rc, out
    return run


def turn_path(run_id, entry):
    """The turn a history entry names, as the page asks for it."""
    return "/api/runs/%s/turn?%s" % (run_id, urllib.parse.urlencode(
        {"stage": entry["stage"], "episode": entry["episode"], "round": entry["round"]}))


class Moving(FakeWorktrees):
    """A worktree whose tree moves on with each engineer turn that finishes, as the engineer's work moves it,
    and is the one the architect verified again once a closed-out change is reopened."""

    def __init__(self):
        super().__init__()
        self.changes = 0
        self.reopened = None

    def work_tree(self, path):
        return self.reopened or "tree-%d" % self.changes

    def reopen(self, worktree, final_tree, verified_tree):
        self.reopened = verified_tree
        return super().reopen(worktree, final_tree, verified_tree)


def moving(git, agent, typed_during=()):
    """`agent`, recorded, with each engineer turn that finishes moving `git`'s tree — and each turn named in
    `typed_during` moving it too, as someone typing into the live terminal while that review judged."""
    run = recorded(agent)

    def turn(worktree, argv, run_dir, name, prompt, timeout_seconds, env, *, kind):
        rc, out = run(worktree, argv, run_dir, name, prompt, timeout_seconds, env, kind=kind)
        if (rc == 0 and name.split("-")[0] in ("plan", "build", "closeout")) or name in typed_during:
            git.changes += 1
            git.reopened = None
        return rc, out
    return turn


class Runs(Scenario):
    """A run seen, reviewed and answered through the workbench, exactly as the workflow allows."""

    def setUp(self):
        # The test server has no poller descriptions to check; the preflight is the CLI's concern.
        saved = self.preflight = runs.preflight

        async def no_preflight(client, needed):
            return None
        runs.preflight = no_preflight
        self.addCleanup(setattr, runs, "preflight", saved)
        self.workers_down()
        # The page reads a change by awaiting a workflow's result, and on the time-skipping server
        # that lets time jump to the next timer — for a run parked at a gate, the test server's
        # default ten-year run timeout, which closes the run under the test. A person answers a gate
        # in real time, so these scenarios run in it.
        skipping = E.env().auto_time_skipping_disabled()
        skipping.__enter__()
        self.addCleanup(skipping.__exit__, None, None, None)
        # A repository of this test's own, on a path this host runs: where the checkout happens to
        # live must not decide which worker the page's run waits for.
        self.repo = tempfile.mkdtemp(prefix="orchestra-page-")
        self.addCleanup(shutil.rmtree, self.repo, True)

    def workers_down(self, *hosts):
        """Which hosts' workers read as down."""
        stack_as(self, down=hosts)

    def start(self, task):
        status, started = request("POST", "/api/runs", {"task": task, "repo": self.repo})
        self.assertEqual(status, 200, started)
        run_id = started["run_id"]
        self.addCleanup(lambda: E.Run.cleanup(type("R", (), {"run_id": run_id})()))
        return run_id

    def test_repository_reads_return_the_target_hosts_git_refusal(self):
        self.host, self.agent = E.host([], repositories=runs.repos)
        query = urllib.parse.urlencode({"repo": self.repo})
        for path in ("/api/landing", "/api/worktrees", "/api/skills"):
            with self.subTest(path=path):
                status, body = request("GET", path + "?" + query)
                self.assertEqual(status, 400, body)
                self.assertIn("is not a git repository", body["error"])

    def test_repository_editor_validates_on_the_worker_and_only_removes_catalog_entries(self):
        self.host, self.agent = E.host([], repositories=runs.repos)
        root = tempfile.mkdtemp(prefix="orchestra-editor-")
        self.addCleanup(shutil.rmtree, root, True)
        config = os.path.join(root, ".orchestra")
        os.makedirs(config)
        with open(os.path.join(config, "settings.json"), "w", encoding="utf-8") as fh:
            json.dump(E.SETTINGS, fh)
        at = settings_server(self, root, {}, call=lambda work, timeout=300: E.run(work(E.client()), timeout))
        endpoint = "/api/repos/editor"
        _, initial = request("GET", endpoint, at=at)
        entry = {"path": self.repo, "target": "wsl", "base_branch": "develop", "worktree_root": root}
        body = {"original": None, "name": "team/repo", "entry": entry, "revision": initial["revision"]}
        status, error = request("POST", endpoint, body, at=at)
        self.assertEqual(status, 400, error)
        self.assertIn("is not a git repository", error["error"])
        self.assertFalse(os.path.exists(os.path.join(config, "repos.json")))

        def git(*args):
            subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True)
        git("init", "-q", "-b", "develop")
        git("-c", "user.name=Test", "-c", "user.email=fixture@localhost", "-c", "commit.gpgsign=false",
            "commit", "--allow-empty", "-qm", "base")
        status, saved = request("POST", endpoint, body, at=at)
        self.assertEqual(status, 200, saved)
        self.assertEqual(request("GET", "/api/repos", at=at)[1], [{"id": "team/repo", "target": "wsl"}])
        status, editor = request("GET", endpoint + "?name=team%2Frepo", at=at)
        self.assertEqual(status, 200, editor)
        status, worktrees = request("GET", "/api/worktrees?repo=team%2Frepo", at=at)
        self.assertEqual(status, 200, worktrees)
        self.assertEqual(editor["automatic_target"], "wsl")
        self.assertEqual(editor["descriptor_revision"], worktrees["descriptor_revision"])
        self.assertEqual(editor["defaults"], runs.repos.TODO_DEFAULTS)
        self.assertEqual(request("POST", endpoint, body, at=at)[0], 409)
        remove = {"original": "team/repo", "name": None, "entry": None, "revision": saved["revision"]}
        self.assertEqual(request("POST", endpoint, remove, at=at)[0], 400)
        self.assertEqual(request("POST", endpoint, dict(remove, confirm=True), at=at)[0], 200)
        self.assertEqual(request("GET", "/api/repos", at=at)[1], [])
        git("rev-parse", "refs/heads/develop")

    def test_a_waiting_run_says_what_it_waits_at_since_when_and_what_it_takes(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=FakeWorktrees())
        run_id = self.start("a run that waits")
        view = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["view"]
        self.assertEqual((view["state"], view["goal"], view["host"]), ("waiting", "a run that waits", "wsl"))
        self.assertEqual(view["stop"]["reason"], "approval")
        self.assertEqual(view["stop"]["to"], "engineer", "a plan's words go to the engineer, whose work it is")
        self.assertEqual(view["actions"], ["approve", "revise"])
        self.assertTrue(datetime.datetime.fromisoformat(view["since"]), "since when it waits")
        self.assertEqual(view["blocked_by"], [])
        self.assertTrue(view["worktree"], "where its work is")
        self.assertEqual((view["flow"]["name"], view["step"]), ("engineer-plan", 2),
                         "none named: the fixture's default flow, at its approval")

    def test_a_working_run_says_its_stage_its_role_and_since_when(self):
        release = threading.Event()
        self.addCleanup(release.set)
        self.host, self.agent = E.host([], git=FakeWorktrees())

        def working(worktree, argv, rdir, name, prompt, timeout, env, *, kind):
            release.wait(60)
            return 1, ""
        self.host.runner = working
        run_id = self.start("a run at work")
        # Ended before its agent is released, so its stage can never run on a later test's fakes.
        self.addCleanup(lambda: E.run(E.client().get_workflow_handle(run_id).terminate("the test is over")))
        view = self.wait_for(run_id, lambda body: body["view"]["stage"] == "plan")["view"]
        self.assertEqual((view["state"], view["stage"], view["role"]), ("running", "plan", "engineer"))
        self.assertTrue(datetime.datetime.fromisoformat(view["since"]), "since when it works")
        self.assertEqual(view["actions"], [], "nothing to answer while it works")
        events = terminal.turn_files(terminal.run_dir(run_id),
                                     terminal.turn_name("plan", view["episode"], view["round"] + 1))["events"]
        os.makedirs(os.path.dirname(events), exist_ok=True)
        with open(events, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(DIALOG) + "\n")
        self.assertTrue(request("GET", "/api/runs/%s" % run_id)[1]["view"]["agent_prompt"])
        saved_runs = runs.runs

        async def listed_run(client, cursor=None):
            return ([{"run_id": run_id, "execution": "RUNNING", "started": None, "closed": None,
                      "task_queue": "orchestration"}], None)

        runs.runs = listed_run
        self.addCleanup(setattr, runs, "runs", saved_runs)
        listed = request("GET", "/api/runs")[1]["runs"]
        self.assertTrue(next(row for row in listed if row["run_id"] == run_id)["agent_prompt"])
        with open(events, "a", encoding="utf-8") as stream:
            stream.write(json.dumps({"_hook": "PostToolUse"}) + "\n")
        self.assertFalse(request("GET", "/api/runs/%s" % run_id)[1]["view"]["agent_prompt"])

    def test_a_run_whose_hosts_worker_is_down_says_which(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=FakeWorktrees())
        run_id = self.start("a run on a host with no worker")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        self.workers_down("wsl")
        view = request("GET", "/api/runs/%s" % run_id)[1]["view"]
        self.assertEqual(view["blocked_by"], ["wsl"])

    def test_a_run_whose_workflow_worker_is_down_is_still_shown_blocked_by_it(self):
        """Its status is a query only its workflow worker answers, and with none it waits: the page asks for a
        moment at most, then shows the run from its listing."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=FakeWorktrees())
        run_id = self.start("a run whose worker goes down")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        self.workers_down("wsl")
        saved = runs.status

        bounds = []

        async def unanswered(client, run_id, timeout=None):
            bounds.append(timeout)
            await asyncio.sleep(timeout.total_seconds() if timeout else 3600)
            raise RuntimeError("no worker polls its workflow queue")
        runs.status = unanswered
        self.addCleanup(setattr, runs, "status", saved)
        began = time.monotonic()
        status, body = request("GET", "/api/runs/%s" % run_id)
        self.assertEqual(status, 200, body)
        self.assertLess(time.monotonic() - began, 15, "a moment for its status, not the page's minutes")
        self.assertEqual(bounds, [workbench.STATUS_SECONDS])
        self.assertIn("cannot be read", body["unreadable"])
        self.assertEqual(body["view"]["blocked_by"], ["wsl"], "blocked by the worker its listing says it runs on")
        self.assertEqual(request("GET", "/api/runs/no-such-run")[0], 404, "a run Temporal does not hold is still none")

    def wait_for(self, run_id, check, seconds=120):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            status, body = request("GET", "/api/runs/%s" % run_id)
            if status == 200 and check(body):
                return body
            time.sleep(0.5)
        self.fail("run %s never reached the expected state" % run_id)

    def test_the_page_lists_the_flows_and_starts_a_run_on_the_one_chosen(self):
        status, body = request("GET", "/api/flows")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["default"], S.load(path=cast.file())["default_flow"])
        listed = {found["name"]: found for found in body["flows"]}
        self.assertEqual(listed["architect-research"]["steps"][:2], ["architect:research", "you:approve"])
        status, refused = request("POST", "/api/runs", {"task": "a task", "repo": self.repo, "flow": "no-such-flow"})
        self.assertEqual(status, 400, refused)
        self.assertIn("no flow 'no-such-flow'", refused["error"])
        brief, _ = configured_first_message("Brief: the scheduler.")
        self.host, self.agent = E.host([("research-e1-1", 0, brief)], git=FakeWorktrees())
        status, started = request("POST", "/api/runs", {"task": "research first", "repo": self.repo,
                                                        "flow": "architect-research"})
        self.assertEqual(status, 200, started)
        run_id = started["run_id"]
        self.addCleanup(lambda: E.Run.cleanup(type("R", (), {"run_id": run_id})()))
        view = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["view"]
        self.assertEqual((view["flow"]["name"], view["step"]), ("architect-research", 1))
        self.assertEqual(view["stop"]["feedback"], "Brief: the scheduler.", "the approval shows the brief")
        self.assertEqual(view["stop"]["to"], "architect", "a research's words go to the architect, whose work it is")

    def test_each_completed_turn_opens_the_prompt_it_was_sent_and_what_it_answered(self):
        """A history entry names its turn by stage, episode and round; the route reads what the host recorded
        under the name the activity gave that turn — the research, the engineer's and the architect's — and
        says when a record is gone rather than inventing one."""
        brief, _ = configured_first_message("Brief: the scheduler.")
        self.host, self.agent = E.host([("research-e1-1", 0, brief), ("plan-e2-1", 0, "planned\n"),
                                        # As its host records a turn: the kind's own output, whether resumed or not.
                                        ("assess-e2-1", 0, configured_review_first("PASS", "Direction: A.")[0])],
                                       git=FakeWorktrees())
        self.host.runner = recorded(self.agent)
        status, started = request("POST", "/api/runs", {"task": "turn records", "repo": self.repo,
                                                        "flow": "architect-research"})
        self.assertEqual(status, 200, started)
        run_id = started["run_id"]
        self.addCleanup(lambda: E.Run.cleanup(type("R", (), {"run_id": run_id})()))
        research = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        status, answered = request("POST", "/api/runs/%s/answer" % run_id,
                                   {"stop": research["stop"]["id"], "action": "approve"})
        self.assertEqual(status, 200, answered)
        body = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval"
                             and body["stop"]["id"] != research["stop"]["id"])

        entries = {entry["stage"]: entry for entry in body["timeline"] if entry["stage"] in ("research", "plan", "assess")}
        self.assertEqual(sorted(entries), ["assess", "plan", "research"])
        said = {"research": "Brief: the scheduler.", "plan": "planned\n"}
        for call in self.agent.calls:
            stage = call["name"].split("-")[0]
            status, record = request("GET", turn_path(run_id, entries[stage]))
            self.assertEqual(status, 200, record)
            [attempt] = record["attempts"]
            self.assertEqual((attempt["attempt"], attempt["input"]), ("original", call["prompt"]), stage)
            final = attempt.get("message", attempt["output"])
            if stage in said:
                self.assertEqual(final, said[stage], stage)
            else:
                self.assertEqual(json.loads(final), {"verdict": "PASS", "feedback": "Direction: A."},
                                 "the architect's review, read by its kind")

        rdir = terminal.run_dir(run_id)
        name = terminal.turn_name("plan", entries["plan"]["episode"], entries["plan"]["round"])
        first, retry = terminal.turn_files(rdir, name), terminal.turn_files(rdir, name + terminal.RETRIED)
        plan = turn_path(run_id, entries["plan"])
        for ext, text in (("prompt", "the whole task again"), ("out", "planned again\n")):
            with open(retry[ext], "w", encoding="utf-8") as fh:
                fh.write(text)
        attempts = request("GET", plan)[1]["attempts"]
        self.assertEqual([(each["attempt"], each["input"], each["output"]) for each in attempts],
                         [("original", self.agent.calls[1]["prompt"], "planned\n"),
                          ("retried with a new session", "the whole task again", "planned again\n")],
                         "a lost session's retry is a second record, beside the first")
        for path in (first["out"], retry["prompt"], retry["out"]):
            os.remove(path)
        [attempt] = request("GET", plan)[1]["attempts"]
        self.assertEqual((attempt["input"], attempt["output"]), (self.agent.calls[1]["prompt"], None),
                         "a missing output is said missing")
        os.remove(first["prompt"])
        self.assertEqual(request("GET", plan), (200, {"attempts": []}), "a turn with no record left has none")

        saved = workbench.MAX_TURN_FILE
        workbench.MAX_TURN_FILE = 64
        self.addCleanup(setattr, workbench, "MAX_TURN_FILE", saved)
        for key, sizes in (("output", (64, 65)), ("input", (65, 64))):
            for ext, size in zip(("prompt", "out"), sizes):
                with open(first[ext], "w", encoding="utf-8") as fh:
                    fh.write("x" * size)
            status, refused = request("GET", plan)
            self.assertEqual(status, 400, refused)
            self.assertIn("this turn's %s is too large for the page" % key, refused["error"])
        with open(first["prompt"], "w", encoding="utf-8") as fh:
            fh.write("x" * 64)
        self.assertEqual(request("GET", plan)[1]["attempts"][0]["output"], "x" * 64, "a record at the limit is read")
        workbench.MAX_TURN_FILE = saved

        if os.name != "nt":
            # A link is never followed: not a record's own file, nor the folder the records are in.
            elsewhere = tempfile.mkdtemp(prefix="orchestra-turn-elsewhere-")
            self.addCleanup(shutil.rmtree, elsewhere, True)
            with open(os.path.join(elsewhere, "secret"), "w", encoding="utf-8") as fh:
                fh.write("outside the run")
            os.remove(first["prompt"])
            os.symlink(os.path.join(elsewhere, "secret"), first["prompt"])
            status, refused = request("GET", plan)
            self.assertEqual(status, 400, refused)
            self.assertNotIn("outside the run", json.dumps(refused))
            logs = os.path.dirname(first["prompt"])
            os.rename(logs, logs + ".real")
            self.addCleanup(shutil.rmtree, logs + ".real", True)
            os.symlink(logs + ".real", logs)
            self.addCleanup(os.remove, logs)
            status, refused = request("GET", turn_path(run_id, entries["research"]))
            self.assertEqual(status, 400, refused)
            self.assertIn("cannot be followed through a link", refused["error"])

        for query in ("stage=nope&episode=1&round=1", "stage=plan&episode=1&round=0",
                      "stage=plan&episode=x&round=1", "stage=plan&episode=1"):
            self.assertEqual(request("GET", "/api/runs/%s/turn?%s" % (run_id, query))[0], 400, query)
        self.assertEqual(request("GET", "/api/runs/no-such-run/turn?stage=plan&episode=1&round=1")[0], 404)

    def test_engineer_switch_keeps_old_records_and_parses_new_turns_with_their_recorded_kind(self):
        selected = cast.settings(engineer="deepseek-engineer")
        selected["timeout_seconds"] = 48 * 3600
        built, _ = first_message_for(selected, "engineer", "built with the new harness\n")
        assessed, _ = configured_review_first("PASS")
        self.host, self.agent = E.host([("plan-e1-1", 0, "original engineer plan\n"),
            ("assess-e1-1", 0, assessed), ("build-e2-1", 0, built),
            ("verify-e2-1", 0, configured_review_resumed("PASS")),
            ("closeout-e3-1", 0, json.dumps({"answer": "closed out"}) + "\n")], git=FakeWorktrees())
        self.host.runner = recorded(self.agent)
        run_id = self.start("switch engineer at a stop")
        before = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        E.run(runs.use_engineer_defaults(E.client(), run_id, selected, check=False))
        request("POST", "/api/runs/%s/answer" % run_id, {"stop": before["stop"]["id"], "action": "approve"})
        after = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["id"] != before["stop"]["id"])
        self.assertEqual(after["stop"]["reason"], "final", after["stop"])
        entries = {entry["stage"]: entry for entry in after["timeline"]}
        [plan] = request("GET", turn_path(run_id, entries["plan"]))[1]["attempts"]
        [build] = request("GET", turn_path(run_id, entries["build"]))[1]["attempts"]
        self.assertEqual(plan["output"], "original engineer plan\n")
        self.assertEqual(build["message"], "built with the new harness\n")
        self.assertEqual(after["configuration"]["engineer"]["kind"], "pi")

    def test_a_turn_record_is_read_by_the_kind_that_wrote_it_whatever_it_says(self):
        """A Claude engineer's answer that quotes Codex's own events stays its answer: the run's start names
        each role's kind, and only that kind reads the role's record."""
        quoted = ("Codex prints one event a line, for example:\n"
                  '{"type": "thread.started", "thread_id": "example"}\n'
                  '{"type": "item.completed", "item": {"type": "agent_message", "text": "example result"}}\n'
                  "The reader keeps the last agent message.\n")
        assessed, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, quoted), ("assess-e1-1", 0, assessed)],
                                       git=FakeWorktrees())
        self.host.runner = recorded(self.agent)
        run_id = self.start("quotes codex events")
        body = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        entries = {entry["stage"]: entry for entry in body["timeline"]}
        [plan] = request("GET", turn_path(run_id, entries["plan"]))[1]["attempts"]
        self.assertEqual(plan["output"], quoted)
        self.assertNotIn("message", plan, "Claude's answer is its record, read by no other kind")
        [assess] = request("GET", turn_path(run_id, entries["assess"]))[1]["attempts"]
        self.assertEqual(json.loads(assess["message"]), {"verdict": "PASS", "feedback": "Direction: A."},
                         "control: the Codex architect's record, read by Codex")

    def test_a_continued_turn_never_shows_the_failed_attempts_retry_as_its_own(self):
        """A resumed turn whose session is lost is retried in a fresh one; when that fails too, Continue runs
        the turn again under the same name. The failed attempt's retry stays on disk, never shown as the new
        turn's."""
        patch, _ = configured_review_first("PATCH", "name the test")
        lost = "No conversation found with session ID\n"
        self.host, self.agent = E.host([
            ("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, patch),
            ("plan-e1-2", 1, lost), ("plan-e1-2-rehydrated", 1, "the fresh session failed\n"),
            ("plan-e1-2", 0, "revised\n"), ("assess-e1-2", 0, configured_review_resumed("PASS"))],
            git=FakeWorktrees())
        self.host.runner = recorded(self.agent)
        run_id = self.start("continue after a lost session")
        failed = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "failed")
        status, answered = request("POST", "/api/runs/%s/answer" % run_id,
                                   {"stop": failed["stop"]["id"], "action": "continue"})
        self.assertEqual(status, 200, answered)
        body = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        [entry] = [entry for entry in body["timeline"] if entry["stage"] == "plan" and entry["round"] == 2]
        attempts = request("GET", turn_path(run_id, entry))[1]["attempts"]
        self.assertEqual([(each["attempt"], each["output"]) for each in attempts], [("original", "revised\n")],
                         "only the turn that ran")
        retry = terminal.turn_files(terminal.run_dir(run_id), terminal.turn_name("plan", 1, 2) + terminal.RETRIED)
        with open(retry["out"], encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "the fresh session failed\n", "the failed attempt's retry is kept")

    def test_a_turn_shows_what_it_received_in_the_parts_its_prompt_was_built_from(self):
        """The composer's parts, recorded beside the prompt, come back with the turn while they render to that
        prompt; parts that do not, unreadable ones or none show the prompt unsplit."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=FakeWorktrees())
        self.host.runner = recorded(self.agent)
        run_id = self.start("a turn in parts")
        body = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        entries = {entry["stage"]: entry for entry in body["timeline"]}
        [plan] = request("GET", turn_path(run_id, entries["plan"]))[1]["attempts"]
        self.assertEqual(plan["input"], self.agent.calls[0]["prompt"])
        self.assertEqual("".join(part["text"] + "\n" for part in plan["parts"]), plan["input"],
                         "the parts are the prompt, byte for byte")
        self.assertLessEqual({"task", "persona", "instructions"}, {part["part"] for part in plan["parts"]})
        [assess] = request("GET", turn_path(run_id, entries["assess"]))[1]["attempts"]
        self.assertEqual("".join(part["text"] + "\n" for part in assess["parts"]), assess["input"])

        parts = terminal.turn_files(terminal.run_dir(run_id), terminal.turn_name("plan", 1, 1))["parts"]
        with open(parts, encoding="utf-8") as fh:
            recorded_parts = json.load(fh)
        # The bytes alone are not enough: a part under a name no prompt has is not one of the prompt's parts.
        unknown = [dict(part, part="secret") if part["part"] == "task" else part for part in recorded_parts]
        for changed in (json.dumps(recorded_parts[:-1]), "not json", json.dumps({"part": "task"}),
                        json.dumps(unknown), None):
            if changed is None:
                os.remove(parts)
            else:
                with open(parts, "w", encoding="utf-8") as fh:
                    fh.write(changed)
            status, record = request("GET", turn_path(run_id, entries["plan"]))
            self.assertEqual(status, 200, record)
            [plan] = record["attempts"]
            self.assertNotIn("parts", plan, changed)
            self.assertEqual(plan["input"], self.agent.calls[0]["prompt"], "the prompt, unsplit")

    def test_a_lost_sessions_retry_records_its_own_parts_beside_its_own_prompt(self):
        """A session lost on resume is retried in a fresh one with the whole task again: a prompt composed anew,
        whose parts are its own, never the first attempt's."""
        patch, _ = configured_review_first("PATCH", "name the test")
        self.host, self.agent = E.host([
            ("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, patch),
            ("plan-e1-2", 1, "No conversation found with session ID\n"), ("plan-e1-2-rehydrated", 0, "revised\n"),
            ("assess-e1-2", 0, configured_review_resumed("PASS"))], git=FakeWorktrees())
        self.host.runner = recorded(self.agent)
        run_id = self.start("a session lost on resume")
        body = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        [entry] = [entry for entry in body["timeline"] if entry["stage"] == "plan" and entry["round"] == 2]
        first, retry = request("GET", turn_path(run_id, entry))[1]["attempts"]
        self.assertEqual((first["attempt"], retry["attempt"]), ("original", "retried with a new session"))
        self.assertEqual((first["input"], retry["input"]), (self.agent.calls[2]["prompt"], self.agent.calls[3]["prompt"]))
        for attempt in (first, retry):
            self.assertEqual("".join(part["text"] + "\n" for part in attempt["parts"]), attempt["input"],
                             attempt["attempt"])
        self.assertIn("task", [part["part"] for part in first["parts"]],
                      "a resumed turn refreshes its contract before session-loss recovery too")
        self.assertIn("task", [part["part"] for part in retry["parts"]], "the fresh session is given the task again")

    def test_the_runs_history_holds_each_judged_tree_and_each_accepted_answer(self):
        """Every review's tree, whatever its verdict, and every answer the run accepted — with its words and when
        — read back from the run's own Temporal history; an answer the workflow refused is none of them."""
        git = Moving()
        patch, _ = configured_review_first("PATCH", "name the test")
        self.host, self.agent = E.host([
            ("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, patch),
            ("plan-e1-2", 0, "revised\n"), ("assess-e1-2", 0, configured_review_resumed("PASS")),
            ("plan-e2-1", 0, "split\n"), ("assess-e2-1", 0, configured_review_resumed("PASS")),
            ("build-e3-1", 1, ""), ("build-e3-1", 0, "built\n"), ("verify-e3-1", 0, configured_review_resumed("PASS")),
            ("closeout-e4-1", 0, "closed out\n")],
            git=git)
        self.host.runner = moving(git, self.agent)
        run_id = self.start("a run with every answer")
        answered = []

        def answer(reason, action, **more):
            stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == reason
                                 and body["stop"]["id"] not in answered)["stop"]
            status, body = request("POST", "/api/runs/%s/answer" % run_id, dict(more, stop=stop["id"], action=action))
            self.assertEqual(status, 200, body)
            answered.append(stop["id"])

        answer("approval", "revise", text="split it in two")
        stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval"
                             and body["stop"]["id"] not in answered)["stop"]
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id, {"stop": stop["id"], "action": "merge"})[0],
                         422, "refused by the workflow")
        answer("approval", "approve")
        answer("failed", "continue")
        answer("final", "discard", confirm=True)
        self.wait_for(run_id, lambda body: body["state"]["status"] == "DISCARDED")

        status, history = request("GET", "/api/runs/%s/history" % run_id)
        self.assertEqual(status, 200, history)
        status, accounting = request("GET", "/api/runs/%s/accounting" % run_id)
        self.assertEqual(status, 200, accounting)
        self.assertFalse(accounting["cost"]["available"], "no keys or paid services in a test")
        self.assertEqual(len(accounting["attempts"]), len(history["turns"]) + 1, "the failed attempt is visible")
        self.assertEqual(accounting["execution"], "COMPLETED")
        self.assertEqual([(turn["stage"], turn["episode"], turn["round"], turn.get("tree")) for turn in history["turns"]],
                         [("plan", 1, 1, None), ("assess", 1, 1, "tree-1"), ("plan", 1, 2, None),
                          ("assess", 1, 2, "tree-2"), ("plan", 2, 1, None), ("assess", 2, 1, "tree-3"),
                          ("build", 3, 1, None), ("verify", 3, 1, "tree-4"), ("closeout", 4, 1, "tree-5")],
                         "every completed turn once — the failed build is no turn — every review's tree, and the "
                         "one the closeout left")
        for turn in history["turns"]:
            self.assertLessEqual(turn["started"], turn["ended"])
        self.assertEqual({"%s:%d:%d" % (turn["stage"], turn["episode"], turn["round"]): turn["change"]
                          for turn in history["turns"] if "change" in turn},
                         {"plan:1:1": {"base": "base-tip-0", "tree": "tree-1", "turns": ["plan:1:1"]},
                          "plan:1:2": {"base": "tree-1", "tree": "tree-2", "turns": ["plan:1:2"]},
                          "plan:2:1": {"base": "tree-2", "tree": "tree-3", "turns": ["plan:2:1"]},
                          "build:3:1": {"base": "tree-3", "tree": "tree-4", "turns": ["build:3:1"]},
                          "closeout:4:1": {"base": "tree-4", "tree": "tree-5", "turns": ["closeout:4:1"]}},
                         "each engineer turn's own change, the failed build's attempt none")
        self.assertEqual([(each["stop"], each["action"], each.get("text"), each["after"], each["phase"])
                          for each in history["answers"]],
                         [(answered[0], "revise", "split it in two", "assess:1:2", "plan"),
                          (answered[1], "approve", None, "assess:2:1", "plan"),
                          (answered[2], "continue", None, "assess:2:1", "build"),
                          (answered[3], "discard", None, "closeout:4:1", "closeout")],
                         "each accepted answer in the phase of the step it answered — the Continue the failed "
                         "build's, which is no turn — the refused merge none of them, the discard no turn followed")
        times = [each["at"] for each in history["answers"]]
        self.assertEqual(times, sorted(times))
        self.assertLess(history["turns"][3]["ended"], times[0], "an answer is when the run accepted it")
        self.assertLess(times[0], history["turns"][4]["started"])
        self.assertEqual(request("GET", "/api/runs/no-such-run/history")[0], 404)

    def test_start_list_review_and_answer_a_run(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1),
                                        ("build-e2-1", 0, "built\n"),
                                        ("verify-e2-1", 0, configured_review_resumed("PASS")),
                                        ("closeout-e3-1", 0, "closed out\n")],
                                       git=git)
        self.assertEqual(request("POST", "/api/runs", {"task": ""})[0], 400)
        status, started = request("POST", "/api/runs", {"task": "a workbench run", "repo": self.repo})
        self.assertEqual(status, 200, started)
        run_id = started["run_id"]
        self.addCleanup(lambda: E.Run.cleanup(type("R", (), {"run_id": run_id})()))

        body = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        self.assertEqual(body["links"]["temporal"].rsplit("/", 1)[1], run_id)
        # The time-skipping server implements no listing; what is listed is Temporal's, what is shown is ours.
        saved_runs = runs.runs

        async def listing(client, limit=200, cursor=None):
            return ([{"run_id": run_id, "execution": "RUNNING", "started": "2026-09-17T10:00:00",
                      "closed": None}], None)
        runs.runs = listing
        self.addCleanup(setattr, runs, "runs", saved_runs)
        page = request("GET", "/api/runs")[1]
        self.assertIsNone(page["cursor"], "no older page when the listing ended")
        listed = [run for run in page["runs"] if run["run_id"] == run_id]
        self.assertEqual((listed[0]["state"], listed[0]["stop"]["reason"]), ("waiting", "approval"))
        self.assertEqual(listed[0]["goal"], "a workbench run")

        approval = body["stop"]["id"]
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id, {"stop": approval, "action": "merge"})[0], 422,
                         "an answer the stop does not offer is the workflow's refusal")
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id, {"action": "approve"})[0], 400)
        status, answered = request("POST", "/api/runs/%s/answer" % run_id, {"stop": approval, "action": "approve"})
        self.assertEqual((status, answered["answered"]), (200, approval))

        body = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "final")
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id, {"stop": approval, "action": "approve"})[0],
                         409, "an answer for a stop the run has left is refused")
        self.assertEqual([verdict["verdict"] for verdict in body["timeline"] if verdict.get("verdict")], ["PASS", "PASS"])

        worktree = "/fake/worktree/%s" % run_id
        status, diff = request("GET", "/api/runs/%s/diff" % run_id)
        self.assertEqual((status, diff["base"], diff["against"], diff["tree"], diff["offset"]),
                         (200, "base-tip-0", "tip", "c" * 40, 0), "read against the tip the run stands on")
        self.assertEqual((diff["total"], diff["next"]), (len(diff["patch"]), len(diff["patch"])),
                         "a change read whole says so")
        self.assertIn(("review_diff", worktree, 0, "base-tip-0", None, None, None), git.calls,
                      "the change now, a new snapshot: what the worktree holds against the base the run stands on")
        snapshot = {"base": diff["base"], "tree": diff["tree"]}
        status, part = request("GET", "/api/runs/%s/diff?%s" % (run_id, urllib.parse.urlencode(dict(snapshot, offset=5))))
        self.assertEqual((status, part["offset"]), (200, 5), "the rest of a change too large for one payload")
        self.assertIn(("review_diff", worktree, 5, diff["base"], diff["tree"], None, None), git.calls,
                      "from its snapshot")
        status, one = request("GET", "/api/runs/%s/diff?%s" % (run_id, urllib.parse.urlencode(
            dict(snapshot, file="dir/a b.txt"))))
        self.assertEqual((status, one["file"]["path"]), (200, "dir/a b.txt"), one)
        self.assertIn(("review_diff", worktree, 0, diff["base"], diff["tree"], "dir/a b.txt", None), git.calls)
        status, more = request("GET", "/api/runs/%s/diff?%s" % (run_id, urllib.parse.urlencode(
            dict(snapshot, files_from=2000))))
        self.assertEqual(status, 200, more)
        self.assertIn(("review_diff", worktree, 0, diff["base"], diff["tree"], None, 2000), git.calls,
                      "the rest of a long list, from the same snapshot")
        self.assertEqual(set(git.read_beside), {body["state"]["repo_path"]},
                         "every read names the run's repository too, where a snapshot outlives its worktree")
        self.assertEqual(request("GET", "/api/runs/%s/diff?files_from=x" % run_id)[0], 400)
        git.diff_refusal = "nope is not a file of this change"
        status, refused = request("GET", "/api/runs/%s/diff?%s" % (run_id, urllib.parse.urlencode(
            dict(snapshot, file="nope"))))
        self.assertEqual(status, 400, refused)
        self.assertIn("nope is not a file of this change", refused["error"], "its host's git said why")
        git.diff_refusal = None
        self.assertEqual(request("GET", "/api/runs/%s/diff?offset=x" % run_id)[0], 400)

        status, view = request("GET", "/api/worktrees?repo=" + urllib.parse.quote(self.repo))
        self.assertEqual(status, 200, view)
        self.assertEqual([(row["branch"], row["state"]) for row in view["rows"]],
                         [("one", "unmerged"), ("two", "merged")], "D2: the worktrees and their merge state")
        self.assertEqual(view["base_branch"], "develop")

        described = E.run(E.client().get_workflow_handle(run_id).describe())
        self.assertEqual(described.status.name, "RUNNING", "reading the change left the run at its gate")
        final = body["stop"]["id"]
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id,
                                 {"stop": final, "action": "discard", "confirm": False})[0], 422)
        # As the page sends it: the action the stop published, and no words when none were written.
        status, refused = request("POST", "/api/runs/%s/answer" % run_id, {"stop": final, "action": "revise:architect"})
        self.assertEqual(status, 422, refused)
        self.assertIn("needs the feedback", refused["error"], "the role-named action reached the workflow's check")
        status, _ = request("POST", "/api/runs/%s/answer" % run_id, {"stop": final, "action": "merge", "text": "merge"})
        self.assertEqual(status, 200)
        # The query can observe Git's result before Temporal publishes workflow closure.
        closed = self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        self.assertEqual((closed["view"]["state"], closed["view"]["status"]), ("closed", "MERGED"))
        self.assertEqual(request("GET", "/api/runs/no-such-run")[0], 404)

    def test_the_operators_words_reach_the_role_they_are_for(self):
        """A revise sent as the page sends it — the action, with the note typed beside it — reaches the
        engineer's next plan, word for word."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        a2, _ = configured_review_first("PASS", "Direction: B.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1),
                                        ("plan-e2-1", 0, "planned again\n"), ("assess-e2-1", 0, a2)],
                                       git=FakeWorktrees())
        run_id = self.start("a run whose plan is sent back with words")
        stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["stop"]
        status, body = request("POST", "/api/runs/%s/answer" % run_id,
                               {"stop": stop["id"], "action": "revise", "text": "split the change in two"})
        self.assertEqual(status, 200, body)
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["id"] != stop["id"])
        replanned = [call for call in self.agent.calls if call["name"] == "plan-e2-1"]
        self.assertEqual(len(replanned), 1, [call["name"] for call in self.agent.calls])
        self.assertIn("split the change in two", replanned[0]["prompt"])

    def test_stop_ends_a_run_and_a_closed_run_refuses_it(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run to stop")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        status, body = request("POST", "/api/runs/%s/stop" % run_id, {})
        self.assertEqual(status, 200, body)
        closed = self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")["view"]
        self.assertEqual((closed["status"], closed["execution"]), ("STOPPED", "CANCELED"))
        self.assertEqual([call[0] for call in git.calls], ["create"], "a Stop runs no git")
        status, body = request("POST", "/api/runs/%s/stop" % run_id, {})
        self.assertEqual(status, 409, body)

    def test_force_terminate_asks_for_its_confirmation_and_ends_a_run_at_once(self):
        release = threading.Event()
        self.addCleanup(release.set)
        self.host, self.agent = E.host([], git=FakeWorktrees())

        def working(worktree, argv, rdir, name, prompt, timeout, env, *, kind):
            release.wait(60)
            return 1, ""
        self.host.runner = working
        run_id = self.start("a run to terminate")
        self.wait_for(run_id, lambda body: body["view"]["stage"] == "plan")
        status, body = request("POST", "/api/runs/%s/terminate" % run_id, {})
        self.assertEqual(status, 400, body)
        self.assertIn("confirm", body["error"])
        self.assertEqual(E.run(E.client().get_workflow_handle(run_id).describe()).status.name, "RUNNING",
                         "unconfirmed, nothing happened")
        status, body = request("POST", "/api/runs/%s/terminate" % run_id, {"confirm": True})
        self.assertEqual(status, 200, body)
        self.assertEqual(E.run(E.client().get_workflow_handle(run_id).describe()).status.name, "TERMINATED")
        status, body = request("POST", "/api/runs/%s/terminate" % run_id, {"confirm": True})
        self.assertEqual(status, 409, body)

    def test_what_a_stopped_run_kept_is_listed_and_removed_through_its_hosts_git_once_confirmed(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")

        class Kept(FakeWorktrees):
            rows = []

            def view(self, repo, base, remote=None):
                return self.rows
        git = Kept()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run whose work is kept")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        git.rows = [{"path": "/fake/worktree/%s" % run_id, "branch": run_id, "state": "unmerged"},
                    {"path": "/fake/repo", "branch": "develop", "state": "base"}]
        rows = request("GET", "/api/worktrees?repo=" + urllib.parse.quote(self.repo))[1]["rows"]
        self.assertEqual([(row["run"], row["removable"]) for row in rows], [("RUNNING", False), (None, False)],
                         "an open run's worktree is its own")
        status, refused = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})
        self.assertEqual(status, 400, refused)
        self.assertIn("stop it first", refused["error"])

        self.assertEqual(request("POST", "/api/runs/%s/stop" % run_id, {})[0], 200)
        self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        view = request("GET", "/api/runs/%s" % run_id)[1]["view"]
        # What its Worktrees view opens: a repository given by its path, by the path its host resolved — never
        # by the name of its folder, which repos.json may give another repository.
        self.assertEqual((view["kept"], view["worktrees_of"]), (True, "/fake/repo"))
        rows = request("GET", "/api/worktrees?repo=" + urllib.parse.quote(self.repo))[1]["rows"]
        self.assertEqual([(row["run"], row["removable"]) for row in rows], [("CANCELED", True), (None, False)])
        status, recorded = request("GET", "/api/worktrees?run=" + run_id)
        self.assertEqual(status, 200, recorded)
        self.assertEqual(recorded["recorded"], {"path": "/fake/repo", "target": "wsl"})
        self.assertEqual(recorded["rows"], rows)
        original = git.rows
        other_path = "/another/worktree/" + run_id
        git.rows = [{"path": other_path, "branch": run_id, "state": "unmerged"}]
        other = request("GET", "/api/worktrees?repo=" + urllib.parse.quote(self.repo))[1]["rows"][0]
        self.assertEqual((other["run"], other["removable"]), (None, False))
        git.rows = original
        displayed = {"path": original[0]["path"], "target": "wsl", "queue": E.WSL_QUEUE}
        for expected in (dict(displayed, path=other_path), dict(displayed, target="windows"),
                         dict(displayed, queue="target:wsl:another-host")):
            status, body = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True, "worktree": expected})
            self.assertEqual(status, 400, body)
            self.assertNotIn("discard", [call[0] for call in git.calls])
        bounds, saved = [], runs.status

        async def unanswered(client, run_id, timeout=None):
            bounds.append(timeout)
            await asyncio.sleep(timeout.total_seconds() if timeout else 3600)
            raise RuntimeError("no worker polls its workflow queue")
        runs.status = unanswered
        try:
            began = time.monotonic()
            rows = request("GET", "/api/worktrees?repo=" + urllib.parse.quote(self.repo))[1]["rows"]
        finally:
            runs.status = saved
        self.assertLess(time.monotonic() - began, 15, "a moment for its status, not the page's minutes")
        self.assertEqual((bounds, rows[0]["removable"]), ([workbench.STATUS_SECONDS], False),
                         "a status not read in time is not removable")
        self.assertEqual(request("POST", "/api/runs/%s/remove" % run_id, {})[0], 400, "unconfirmed")
        self.assertNotIn("discard", [call[0] for call in git.calls], "nothing was removed unconfirmed")
        status, body = request("POST", "/api/runs/%s/remove" % run_id,
                               {"confirm": True, "worktree": displayed})
        self.assertEqual((status, body), (200, {"removed": run_id}))
        self.assertEqual([call for call in git.calls if call[0] == "discard"], [("discard", run_id)],
                         "removed once, by its host's git, as a discard removes it")

    def test_a_removal_its_hosts_git_refuses_says_why_and_runs_again_only_when_asked_again(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")

        class Locked(FakeWorktrees):
            refusals = ["fatal: '/fake/worktree' is locked, use 'git worktree unlock' first"]

            def discard(self, repo, worktree, run_id):
                super().discard(repo, worktree, run_id)
                if self.refusals:
                    raise RuntimeError(self.refusals.pop(0))
        git = Locked()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run whose removal git refuses")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        self.assertEqual(request("POST", "/api/runs/%s/stop" % run_id, {})[0], 200)
        self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")

        def discards():
            return [call for call in git.calls if call[0] == "discard"]
        status, body = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})
        self.assertEqual(status, 400, body)
        self.assertIn("is locked", body["error"], "git's own word on why")
        self.assertEqual(len(discards()), 1, "tried once, never again by itself")
        self.assertTrue(request("GET", "/api/runs/%s" % run_id)[1]["view"]["kept"], "and it is still there to remove")
        self.assertEqual(request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True}), (200, {"removed": run_id}))
        self.assertFalse(request("GET", "/api/runs/%s" % run_id)[1]["view"]["kept"])
        status, body = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})
        self.assertEqual(status, 400, body)
        self.assertIn("removed already", body["error"])
        self.assertEqual(len(discards()), 2)

    def close(self, run_id):
        """Whatever a failing test left open ends here, so its stage never runs on a later test's fakes."""
        handle = E.client().get_workflow_handle(run_id)
        if E.run(handle.describe()).close_time is None:
            E.run(handle.terminate("the test is over"))

    def row(self, run_id):
        """The run as the list shows it. The test server lists no executions, so Temporal's listing of this one
        is its own description of it."""
        listed, saved = E.run(runs.execution(E.client(), run_id)), runs.runs

        async def only_this(client, limit=200, cursor=None):
            return [listed], None
        runs.runs = only_this
        try:
            status, body = request("GET", "/api/runs")
        finally:
            runs.runs = saved
        self.assertEqual(status, 200, body)
        return next(run for run in body["runs"] if run["run_id"] == run_id)

    def test_reject_ends_a_run_removes_what_it_kept_and_keeps_its_history(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        self.host.runner = recorded(self.agent)
        run_id = self.start("a run to reject")
        self.addCleanup(self.close, run_id)
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        status, body = request("POST", "/api/runs/%s/reject" % run_id, {})
        self.assertEqual(status, 400, body)
        self.assertIn("confirm", body["error"])
        self.assertEqual(E.run(E.client().get_workflow_handle(run_id).describe()).status.name, "RUNNING",
                         "unconfirmed, nothing happened")
        self.assertEqual([call[0] for call in git.calls], ["create"], "and no git ran")

        status, body = request("POST", "/api/runs/%s/reject" % run_id, {"confirm": True})
        self.assertEqual((status, body.get("rejected"), body.get("pending"), body.get("removed"), body.get("kept")),
                         (200, run_id, False, True, False), body)
        self.assertEqual((body.get("execution"), body.get("status")), ("CANCELED", "REJECTED"),
                         "and how the run ended, as Temporal and the run itself say it")
        view = request("GET", "/api/runs/%s" % run_id)[1]["view"]
        self.assertEqual((view["state"], view["status"], view["execution"]), ("closed", "REJECTED", "CANCELED"))
        self.assertEqual((view["kept"], view["cleanup"]), (False, None), "rejected, and cleaned up")
        self.assertEqual([call for call in git.calls if call[0] == "discard"], [("discard", run_id)],
                         "removed once, by its host's git, as a discard removes it")
        # Its history stays: the turns Temporal recorded, and each one's record on its host.
        status, record = request("GET", "/api/runs/%s/history" % run_id)
        self.assertEqual((status, [turn["stage"] for turn in record["turns"]]), (200, ["plan", "assess"]))
        for turn in record["turns"]:
            status, read = request("GET", turn_path(run_id, turn))
            self.assertEqual((status, bool(read["attempts"])), (200, True), "its %s turn still reads" % turn["stage"])
        row = self.row(run_id)
        self.assertEqual((row["status"], row["cleanup"]), ("REJECTED", None), "and the list says the same")
        status, body = request("POST", "/api/runs/%s/reject" % run_id, {"confirm": True})
        self.assertEqual(status, 409, "a closed run is refused, as a Stop of one is: %s" % (body,))

    def test_reject_while_a_role_works_ends_the_run_rejected_and_removes_its_work(self):
        release = threading.Event()
        self.addCleanup(release.set)
        git = FakeWorktrees()
        self.host, self.agent = E.host([], git=git)

        def working(worktree, argv, rdir, name, prompt, timeout, env, *, kind):
            release.wait(60)
            return 1, ""
        self.host.runner = working
        run_id = self.start("a run rejected at work")
        self.addCleanup(self.close, run_id)
        self.wait_for(run_id, lambda body: body["view"]["stage"] == "plan")
        began = time.monotonic()
        status, body = request("POST", "/api/runs/%s/reject" % run_id, {"confirm": True})
        self.assertEqual((status, body.get("removed"), body.get("kept")), (200, True, False), body)
        self.assertLess(time.monotonic() - began, 45, "it waited for the run to close, never for its turn to end")
        view = request("GET", "/api/runs/%s" % run_id)[1]["view"]
        self.assertEqual((view["state"], view["status"], view["kept"], view["cleanup"]),
                         ("closed", "REJECTED", False, None))
        self.assertEqual([call[0] for call in git.calls], ["create", "discard"])

    def test_a_reject_whose_removal_is_refused_says_why_and_the_run_says_cleanup_required_until_it_is_removed(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")

        class Locked(FakeWorktrees):
            refusals = ["fatal: '/fake/worktree' is locked, use 'git worktree unlock' first"]

            def discard(self, repo, worktree, run_id):
                super().discard(repo, worktree, run_id)
                if self.refusals:
                    raise RuntimeError(self.refusals.pop(0))
        git = Locked()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run rejected whose removal git refuses")
        self.addCleanup(self.close, run_id)
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")

        def discards():
            return [call for call in git.calls if call[0] == "discard"]
        status, body = request("POST", "/api/runs/%s/reject" % run_id, {"confirm": True})
        self.assertEqual((status, body.get("pending"), body.get("removed"), body.get("kept")),
                         (200, False, False, True), "the run closed, rejected: only its removal is outstanding: %s" % body)
        self.assertIn("is locked", body["said"], "the removal's own words on why")
        self.assertEqual(len(discards()), 1, "tried once, never again by itself")
        view = request("GET", "/api/runs/%s" % run_id)[1]["view"]
        self.assertEqual((view["status"], view["kept"], view["cleanup"]), ("REJECTED", True, "required"),
                         "rejected is what the operator did; that its work is still there is said beside it")
        self.assertEqual(self.row(run_id)["cleanup"], "required", "and in the list")
        asked = runs.removal

        async def unread(client, run_id):
            raise RPCError("deadline exceeded", RPCStatusCode.DEADLINE_EXCEEDED, b"")
        runs.removal = unread
        try:
            row = self.row(run_id)
        finally:
            runs.removal = asked
        self.assertEqual((row["status"], row["cleanup"]), ("REJECTED", "unknown"),
                         "a removal that cannot be read just now is said unknown, never taken for cleaned up")
        self.assertEqual(self.row(run_id)["cleanup"], "required", "and read again, not kept from that read")
        self.assertEqual(request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True}),
                         (200, {"removed": run_id}), "the removal that exists finishes it")
        self.assertEqual((request("GET", "/api/runs/%s" % run_id)[1]["view"]["cleanup"], self.row(run_id)["cleanup"]),
                         (None, None), "cleaned up — in the list too, which kept no row from before the removal")

    def test_a_reject_whose_run_does_not_close_in_time_removes_nothing_and_says_so(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run rejected whose worker does not hear it")
        self.addCleanup(self.close, run_id)
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        listed, bound = runs.execution, runs.REJECTED_WITHIN

        async def still_open(client, run_id):
            # As Temporal lists a run whose Stop no worker has read yet.
            return dict(await listed(client, run_id), execution="RUNNING")
        self.addCleanup(setattr, runs, "execution", listed)
        self.addCleanup(setattr, runs, "REJECTED_WITHIN", bound)
        runs.execution, runs.REJECTED_WITHIN = still_open, datetime.timedelta(seconds=1)
        status, body = request("POST", "/api/runs/%s/reject" % run_id, {"confirm": True})
        runs.execution, runs.REJECTED_WITHIN = listed, bound
        self.assertEqual((status, body.get("pending"), body.get("removed"), body.get("kept")), (200, True, False, True),
                         "still open as far as Temporal says: its end is pending, and nothing says it was rejected "
                         "yet — unlike a closed run whose removal was refused: %s" % body)
        self.assertIn("has not closed", body["said"])
        self.assertIn("nothing was removed", body["said"])
        self.assertEqual([call[0] for call in git.calls], ["create"], "nothing was removed under an open run")
        # Its Stop was recorded all the same, saying what it was: the run ends rejected, its work still there.
        self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        view = request("GET", "/api/runs/%s" % run_id)[1]["view"]
        self.assertEqual((view["status"], view["cleanup"]), ("REJECTED", "required"))

    def test_a_force_terminate_during_a_rejects_wait_is_the_ending_the_reject_reports(self):
        """A Reject waits for its run to close, and a force terminate pressed meanwhile closes it first. The
        removal still runs — the run is closed, and keeps work — and the answer says how the run really ended,
        never that it was rejected."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run force terminated while its reject waits")
        self.addCleanup(self.close, run_id)
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        # The Stop's cleanup on the run's host is held, as a busy host holds it: the run is stopping meanwhile.
        cleaning, let_go, closing = threading.Event(), threading.Event(), terminal.close_run
        self.addCleanup(setattr, terminal, "close_run", closing)
        self.addCleanup(let_go.set)

        def held(*args, **kwargs):
            cleaning.set()
            let_go.wait(60)
            return closing(*args, **kwargs)
        terminal.close_run = held
        answered = []
        pressed = threading.Thread(daemon=True, target=lambda: answered.append(
            request("POST", "/api/runs/%s/reject" % run_id, {"confirm": True})))
        pressed.start()
        self.assertTrue(cleaning.wait(30), "the Reject's Stop was heard, and its cleanup began")
        self.assertEqual(request("GET", "/api/runs/%s" % run_id)[1]["view"]["state"], "stopping")
        self.assertEqual(request("POST", "/api/runs/%s/terminate" % run_id, {"confirm": True}),
                         (200, {"terminated": run_id}))
        let_go.set()
        pressed.join(60)
        self.assertEqual(len(answered), 1, "the Reject answered once its run had closed")
        status, body = answered[0]
        self.assertEqual((status, body.get("pending"), body.get("removed"), body.get("kept")),
                         (200, False, True, False), "its work is removed all the same: %s" % body)
        self.assertEqual((body.get("execution"), body.get("status")), ("TERMINATED", "STOPPING"),
                         "the ending is Temporal's termination, and the run's own word stayed where that cut it: "
                         "nothing here says rejected")
        self.assertEqual([call[0] for call in git.calls], ["create", "discard"])
        view = request("GET", "/api/runs/%s" % run_id)[1]["view"]
        self.assertEqual((view["execution"], view["status"], view["kept"], view["cleanup"]),
                         ("TERMINATED", "STOPPING", False, None), "as the run's own page says it")
        self.assertEqual(self.row(run_id)["status"], "STOPPING", "and its row, which is not listed as rejected")

    def test_a_second_removal_while_one_runs_is_refused(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        discarding, let_go = threading.Event(), threading.Event()
        self.addCleanup(let_go.set)

        class Slow(FakeWorktrees):
            def discard(self, repo, worktree, run_id):
                super().discard(repo, worktree, run_id)
                discarding.set()
                let_go.wait(60)
        git = Slow()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run removed twice at once")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        self.assertEqual(request("POST", "/api/runs/%s/stop" % run_id, {})[0], 200)
        self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        first = []
        pressed = threading.Thread(target=lambda: first.append(
            request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})))
        pressed.start()
        self.assertTrue(discarding.wait(30), "the first removal is under way")
        status, body = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})
        self.assertEqual(status, 400, body)
        self.assertIn("being removed already", body["error"])
        let_go.set()
        pressed.join(60)
        self.assertEqual(first, [(200, {"removed": run_id})])
        self.assertEqual([call for call in git.calls if call[0] == "discard"], [("discard", run_id)])

    def test_an_answer_or_a_change_read_while_no_worker_can_read_the_run_is_refused_at_once(self):
        """The page keeps a stop's buttons while its run cannot be read; pressing one is refused at once,
        naming the worker, rather than waiting for a query no worker answers."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=FakeWorktrees())
        run_id = self.start("a run whose worker goes down at its stop")
        stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["stop"]
        asked = []

        async def unanswered(client, run_id, timeout=None):
            asked.append(run_id)
            await asyncio.sleep(30)                 # as a query no worker answers waits
        self.addCleanup(setattr, runs, "status", runs.status)
        runs.status, runs.preflight = unanswered, self.preflight
        self.workers_down("wsl")
        began = time.monotonic()
        status, body = request("POST", "/api/runs/%s/answer" % run_id, {"stop": stop["id"], "action": "approve"})
        self.assertEqual(status, 400, body)
        self.assertIn("the wsl worker is not running", body["error"])
        status, body = request("GET", "/api/runs/%s/diff" % run_id)
        self.assertEqual(status, 400, body)
        self.assertIn("the wsl worker is not running", body["error"])
        self.assertEqual(asked, [], "its status was never asked")
        self.assertLess(time.monotonic() - began, 10)

    def test_stop_and_force_terminate_are_taken_while_no_worker_can_read_the_run(self):
        """Temporal records a Stop and a termination with no worker polling: neither waits on one, nor is
        refused for want of one."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1),
                                        ("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1)], git=FakeWorktrees())
        stopped = self.start("a run stopped while its workers are down")
        self.wait_for(stopped, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        terminated = self.start("a run terminated while its workers are down")
        self.wait_for(terminated, lambda body: body["stop"] and body["stop"]["reason"] == "approval")

        async def unanswered(client, run_id, timeout=None):
            await asyncio.sleep(30)                 # as a query no worker answers waits
        self.addCleanup(setattr, runs, "status", runs.status)
        runs.status, runs.preflight = unanswered, self.preflight
        self.workers_down("wsl", "windows")
        began = time.monotonic()
        status, body = request("POST", "/api/runs/%s/stop" % stopped, {})
        self.assertEqual((status, body), (200, {"stopping": stopped}))
        status, body = request("POST", "/api/runs/%s/terminate" % terminated, {"confirm": True})
        self.assertEqual((status, body), (200, {"terminated": terminated}))
        self.assertLess(time.monotonic() - began, 10, "neither waited on a worker")
        self.assertEqual(E.run(E.client().get_workflow_handle(terminated).describe()).status.name, "TERMINATED")
        deadline = time.monotonic() + 60
        handle = E.client().get_workflow_handle(stopped)
        while E.run(handle.describe()).close_time is None and time.monotonic() < deadline:
            time.sleep(0.2)
        self.assertEqual(E.run(handle.describe()).status.name, "CANCELED")

    def test_an_answer_whose_run_does_not_answer_in_time_is_refused_naming_its_worker(self):
        """The preflight counts a worker dead for under a minute and a half as polling: a status that does not
        come in time is refused all the same, naming that worker, never waited on for the page's minutes."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1)], git=FakeWorktrees())
        run_id = self.start("a run whose worker has just died")
        stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["stop"]
        bounds = []

        async def late(client, run_id, timeout=None):
            bounds.append(timeout)
            raise RPCError("deadline exceeded", RPCStatusCode.DEADLINE_EXCEEDED, b"")
        self.addCleanup(setattr, runs, "status", runs.status)
        runs.status = late
        status, body = request("POST", "/api/runs/%s/answer" % run_id, {"stop": stop["id"], "action": "approve"})
        self.assertEqual(status, 400, body)
        self.assertIn("the wsl worker may be down", body["error"])
        self.assertEqual(bounds, [runs.READ], "asked for its status once, and for a bounded time")

    def test_the_list_shows_each_run_while_its_worker_is_down_and_reads_it_again_after(self):
        """A run's status is a query only its workflow worker answers: the list waits a moment for each,
        shows the run from its listing, blocked by that worker — and once the worker is back reads it
        again: a closed run's end is never kept as unknown."""
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        open_run, closed_run = "listed-open-%s" % os.urandom(3).hex(), "listed-closed-%s" % os.urandom(3).hex()
        listed = [{"run_id": open_run, "execution": "RUNNING", "started": now, "closed": None,
                   "task_queue": E.WORKFLOW_QUEUE},
                  {"run_id": closed_run, "execution": "CANCELED", "started": now, "closed": now,
                   "task_queue": E.WORKFLOW_QUEUE}]

        async def listing(client, limit=200, cursor=None):
            return [dict(run) for run in listed], None

        async def unanswered(client, run_id, timeout=None):
            await asyncio.sleep(timeout.total_seconds() if timeout else 3600)
            raise RuntimeError("no worker polls its workflow queue")
        self.addCleanup(setattr, runs, "runs", runs.runs)
        self.addCleanup(setattr, runs, "status", runs.status)
        runs.runs, runs.status = listing, unanswered
        self.workers_down("wsl")
        began = time.monotonic()
        status, body = request("GET", "/api/runs")
        self.assertEqual(status, 200, body)
        self.assertLess(time.monotonic() - began, 15, "a moment for each status, not the page's minutes")
        shown = {run["run_id"]: run for run in body["runs"]}
        self.assertEqual(shown[open_run]["blocked_by"], ["wsl"], "blocked by the worker its listing names")
        self.assertEqual((shown[closed_run]["state"], shown[closed_run]["status"]), ("closed", None))

        async def answered(client, run_id, timeout=None):
            return {"state": {"status": "STOPPED", "task": "a run"}, "stop": None, "queue": None,
                    "workflow_queue": E.WORKFLOW_QUEUE}
        runs.status = answered
        self.workers_down()
        shown = {run["run_id"]: run for run in request("GET", "/api/runs")[1]["runs"]}
        self.assertEqual(shown[closed_run]["status"], "STOPPED", "read once it could be, never kept unread")

    def test_a_removal_while_no_worker_can_read_the_run_is_refused_at_once_naming_that_worker(self):
        """A closed run's status is a query only a worker of its workflow queue answers; with none polling
        it the query would wait, so the removal is refused before asking it."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run whose worker is down")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        self.assertEqual(request("POST", "/api/runs/%s/stop" % run_id, {})[0], 200)
        self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        asked = []

        async def unanswered(client, run_id, timeout=None):
            asked.append(run_id)
            await asyncio.sleep(30)                 # as a query no worker answers waits
        self.addCleanup(setattr, runs, "status", runs.status)
        runs.status, runs.preflight = unanswered, self.preflight
        self.workers_down("wsl")
        began = time.monotonic()
        status, body = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})
        self.assertEqual(status, 400, body)
        self.assertIn("the wsl worker is not running", body["error"])
        self.assertEqual(asked, [], "its status was never asked")
        self.assertLess(time.monotonic() - began, 10)
        self.assertNotIn("discard", [call[0] for call in git.calls])

    def test_a_status_no_worker_answers_ends_at_its_bound_as_a_refusal_naming_the_worker(self):
        """Temporal's own query, not a stand-in: on a workflow queue no worker polls, a status read ends when
        its bound does and is refused naming the worker. The preflight is passed as it is by a worker dead
        for under a minute and a half."""
        run_id = "unread-%s" % os.urandom(4).hex()
        queue = "orchestration:gone-%s" % run_id
        E.run(E.client().start_workflow(WF.FeatureRun.run, {"task": "never read"}, id=run_id, task_queue=queue))
        self.addCleanup(lambda: E.run(E.client().get_workflow_handle(run_id).terminate("test over")))

        async def passes(client, needed):
            return None
        for name, stand_in in (("preflight", passes), ("READ", datetime.timedelta(seconds=2))):
            self.addCleanup(setattr, runs, name, getattr(runs, name))
            setattr(runs, name, stand_in)
        began = time.monotonic()
        with self.assertRaisesRegex(runs.Refusal, "status did not come .*: the wsl worker may be down"):
            E.run(runs.readable_status(E.client(), run_id))
        self.assertLess(time.monotonic() - began, 10, "ended at its bound")

    def test_a_removal_whose_run_does_not_answer_in_time_is_refused_naming_its_worker(self):
        """A worker dead for under a minute and a half still counts as polling: a closed run's status that does
        not come in time refuses its removal all the same, naming that worker, never waited on for minutes."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)], git=git)
        run_id = self.start("a run whose worker has just died")
        self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")
        self.assertEqual(request("POST", "/api/runs/%s/stop" % run_id, {})[0], 200)
        self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        bounds = []

        async def late(client, run_id, timeout=None):
            bounds.append(timeout)
            raise RPCError("deadline exceeded", RPCStatusCode.DEADLINE_EXCEEDED, b"")
        self.addCleanup(setattr, runs, "status", runs.status)
        runs.status = late
        status, body = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})
        self.assertEqual(status, 400, body)
        self.assertIn("the wsl worker may be down", body["error"])
        self.assertEqual(bounds, [runs.READ], "asked for its status once, and for a bounded time")
        self.assertNotIn("discard", [call[0] for call in git.calls])

    def test_a_run_that_merged_kept_nothing_to_remove(self):
        a1, _ = configured_review_first("PASS", "Direction: A.")
        git = FakeWorktrees()
        self.host, self.agent = E.host([("plan-e1-1", 0, "p\n"), ("assess-e1-1", 0, a1), ("build-e2-1", 0, "b\n"),
                                        ("verify-e2-1", 0, configured_review_resumed("PASS")),
                                        ("closeout-e3-1", 0, "c\n")], git=git)
        run_id = self.start("a run that merges")
        stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["stop"]
        request("POST", "/api/runs/%s/answer" % run_id, {"stop": stop["id"], "action": "approve"})
        stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "final")["stop"]
        request("POST", "/api/runs/%s/answer" % run_id, {"stop": stop["id"], "action": "merge"})
        self.wait_for(run_id, lambda body: body["state"]["status"] == "MERGED")
        status, body = request("POST", "/api/runs/%s/remove" % run_id, {"confirm": True})
        self.assertEqual(status, 400, body)
        self.assertIn("nothing of it was kept", body["error"])

    def test_an_answer_to_a_run_that_has_closed_is_refused_as_not_waiting(self):
        """A closed run still answers its status query with the stop it closed at, from its
        history, so the page offers the answer; the Update then finds no open run. That is a
        refusal, not a failure of the page."""
        a1, _ = configured_review_first("PASS", "Direction: A.")
        self.host, self.agent = E.host([("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, a1)],
                                       git=FakeWorktrees())
        status, started = request("POST", "/api/runs", {"task": "a run closed at its gate", "repo": self.repo})
        self.assertEqual(status, 200, started)
        run_id = started["run_id"]
        self.addCleanup(lambda: E.Run.cleanup(type("R", (), {"run_id": run_id})()))
        stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["stop"]
        E.run(E.client().get_workflow_handle(run_id).terminate("closed by the test"))

        self.assertEqual(request("GET", "/api/runs/%s" % run_id)[1]["stop"]["id"], stop["id"],
                         "the precondition: the closed run still shows the stop it closed at")
        status, body = request("POST", "/api/runs/%s/answer" % run_id, {"stop": stop["id"], "action": "approve"})
        self.assertEqual(status, 409, body)


if __name__ == "__main__":
    unittest.main()


class Transcript(Scenario):
    """A run's history read back through the page's route after real runs of the workflow, in each flow and order a
    run can take: every engineer turn's change is the one between the trees the reviews around it judged — the
    worktree's tree moves only with an engineer turn, or where someone typed — and every answer follows the turn
    it came after, in the phase of the step it answered."""

    setUp = Runs.setUp
    workers_down = Runs.workers_down
    start = Runs.start
    wait_for = Runs.wait_for

    def run_through(self, script, answers, typed_during=(), flow=None, closes=True):
        """Run `script` on a moving worktree, giving each of `answers` — (reason, action, words) — at its stop in
        turn, then read the run's history."""
        git = Moving()
        self.host, self.agent = E.host(script, git=git)
        self.host.runner = moving(git, self.agent, typed_during)
        if flow:
            status, started = request("POST", "/api/runs", {"task": "a transcript", "repo": self.repo, "flow": flow})
            self.assertEqual(status, 200, started)
            run_id = started["run_id"]
            self.addCleanup(lambda: E.Run.cleanup(type("R", (), {"run_id": run_id})()))
        else:
            run_id = self.start("a transcript")
        given = []
        for reason, action, words in answers:
            stop = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == reason
                                 and body["stop"]["id"] not in given)["stop"]
            body = dict(stop=stop["id"], action=action, **({"text": words} if words else {}))
            if action == "discard":
                body["confirm"] = True
            status, sent = request("POST", "/api/runs/%s/answer" % run_id, body)
            self.assertEqual(status, 200, sent)
            given.append(stop["id"])
        if closes:
            self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        else:
            self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["id"] not in given)
        status, history = request("GET", "/api/runs/%s/history" % run_id)
        self.assertEqual(status, 200, history)
        changes = {"%s:%d:%d" % (turn["stage"], turn["episode"], turn["round"]): turn["change"]
                   for turn in history["turns"] if "change" in turn}
        return changes, [(answer["action"], answer["after"], answer["phase"]) for answer in history["answers"]]

    def test_patch_loops_in_both_phases_then_a_revise_to_each_role_and_the_merge(self):
        review = configured_review_resumed
        changes, answers = self.run_through([
            ("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, configured_review_first("PATCH", "name the test")[0]),
            ("plan-e1-2", 0, "named\n"), ("assess-e1-2", 0, review("PASS")),
            ("build-e2-1", 0, "built\n"), ("verify-e2-1", 0, review("PATCH", "cover the edge")),
            ("build-e2-2", 0, "covered\n"), ("verify-e2-2", 0, review("PASS")), ("closeout-e3-1", 0, "closed out\n"),
            ("build-e4-1", 0, "fixed\n"), ("verify-e4-1", 0, review("PASS")), ("closeout-e5-1", 0, "closed out\n"),
            ("verify-e6-1", 0, review("PASS")), ("closeout-e7-1", 0, "closed out\n")],
            [("approval", "approve", None), ("final", "revise:engineer", "rename it"),
             ("final", "revise:architect", "check the rename"), ("final", "merge", None)])
        self.assertEqual(changes, {
            "plan:1:1": {"base": "base-tip-0", "tree": "tree-1", "turns": ["plan:1:1"]},
            "plan:1:2": {"base": "tree-1", "tree": "tree-2", "turns": ["plan:1:2"]},
            "build:2:1": {"base": "tree-2", "tree": "tree-3", "turns": ["build:2:1"]},
            "build:2:2": {"base": "tree-3", "tree": "tree-4", "turns": ["build:2:2"]},
            "closeout:3:1": {"base": "tree-4", "tree": "tree-5", "turns": ["closeout:3:1"]},
            # Sent back, the change is reopened: the engineer's next change starts from the tree the architect
            # verified, not from the closeout's.
            "build:4:1": {"base": "tree-4", "tree": "tree-6", "turns": ["build:4:1"]},
            "closeout:5:1": {"base": "tree-6", "tree": "tree-7", "turns": ["closeout:5:1"]},
            "closeout:7:1": {"base": "tree-6", "tree": "tree-8", "turns": ["closeout:7:1"]}},
            "after each PATCH, only what the engineer changed in answer to it; each closeout, what it changed "
            "since the architect's verification")
        self.assertEqual(answers, [("approve", "assess:1:2", "plan"), ("revise", "closeout:3:1", "closeout"),
                                   ("revise", "closeout:5:1", "closeout"), ("merge", "closeout:7:1", "closeout")])

    def test_research_first_then_a_blocker_answered_with_guidance_then_a_discard(self):
        brief, _ = configured_first_message("Brief: the scheduler.")
        review = configured_review_resumed
        changes, answers = self.run_through([
            ("research-e1-1", 0, brief),
            ("plan-e2-1", 0, "planned\n"), ("assess-e2-1", 0, review("BLOCKER", "the premise is wrong")),
            ("plan-e3-1", 0, "replanned\n"), ("assess-e3-1", 0, review("PASS")),
            ("build-e4-1", 0, "built\n"), ("verify-e4-1", 0, review("PASS")), ("closeout-e5-1", 0, "closed out\n")],
            [("approval", "approve", None), ("blocker", "guide", "keep one queue"), ("approval", "approve", None),
             ("final", "discard", None)], flow="architect-research")
        self.assertEqual(changes, {
            "plan:2:1": {"base": "base-tip-0", "tree": "tree-1", "turns": ["plan:2:1"]},
            "plan:3:1": {"base": "tree-1", "tree": "tree-2", "turns": ["plan:3:1"]},
            "build:4:1": {"base": "tree-2", "tree": "tree-3", "turns": ["build:4:1"]},
            "closeout:5:1": {"base": "tree-3", "tree": "tree-4", "turns": ["closeout:5:1"]}},
            "research owns no change; the blocker's tree is the replanned plan's base")
        self.assertEqual(answers, [("approve", "research:1:1", "research"), ("guide", "assess:2:1", "plan"),
                                   ("approve", "assess:3:1", "plan"), ("discard", "closeout:5:1", "closeout")])

    def test_a_plan_changed_after_its_pass_is_assessed_again_and_its_change_is_no_turns(self):
        git = Moving()
        review = configured_review_resumed
        self.host, self.agent = E.host([
            ("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, configured_review_first("PASS", "Direction: A.")[0]),
            ("assess-e2-1", 0, review("PASS")),
            ("build-e3-1", 0, "built\n"), ("verify-e3-1", 0, review("PASS")), ("closeout-e4-1", 0, "closed out\n")],
            git=git)
        self.host.runner = moving(git, self.agent)
        run_id = self.start("a plan edited before its approval")
        first = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval")["stop"]
        git.changes += 1                                  # typed into the plan after its pass
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id, {"stop": first["id"], "action": "approve"})[0],
                         200)
        second = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "approval"
                               and body["stop"]["id"] != first["id"])["stop"]
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id, {"stop": second["id"], "action": "approve"})[0],
                         200)
        final = self.wait_for(run_id, lambda body: body["stop"] and body["stop"]["reason"] == "final")["stop"]
        self.assertEqual(request("POST", "/api/runs/%s/answer" % run_id,
                                 {"stop": final["id"], "action": "discard", "confirm": True})[0], 200)
        self.wait_for(run_id, lambda body: body["view"]["state"] == "closed")
        history = request("GET", "/api/runs/%s/history" % run_id)[1]
        changes = {"%s:%d:%d" % (turn["stage"], turn["episode"], turn["round"]): turn["change"]
                   for turn in history["turns"] if "change" in turn}
        self.assertEqual(changes, {"plan:1:1": {"base": "base-tip-0", "tree": "tree-1", "turns": ["plan:1:1"]},
                                   "build:3:1": {"base": "tree-2", "tree": "tree-3", "turns": ["build:3:1"]},
                                   "closeout:4:1": {"base": "tree-3", "tree": "tree-4", "turns": ["closeout:4:1"]}},
                         "the edit after the pass is in no turn's change")
        self.assertEqual([(answer["action"], answer["after"], answer["phase"]) for answer in history["answers"]],
                         [("approve", "assess:1:1", "plan"), ("approve", "assess:2:1", "plan"),
                          ("discard", "closeout:4:1", "closeout")])

    def test_a_review_typed_under_records_no_tree_and_the_turns_around_it_are_shown_once(self):
        review = configured_review_resumed
        changes, answers = self.run_through([
            ("plan-e1-1", 0, "planned\n"), ("assess-e1-1", 0, configured_review_first("PATCH", "name the test")[0]),
            ("plan-e1-2", 0, "named\n"), ("assess-e1-2", 0, review("PASS"))],
            [], typed_during=("assess-e1-1",), closes=False)
        self.assertEqual(changes, {
            "plan:1:1": {"with": "plan:1:2"},
            "plan:1:2": {"base": "base-tip-0", "tree": "tree-3", "turns": ["plan:1:1", "plan:1:2"]}},
            "a PATCH review the worktree moved under judged no one tree: the two plans' change, once, on the later")
        self.assertEqual(answers, [])
