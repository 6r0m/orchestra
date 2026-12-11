"""The operator's workbench: one localhost page over every run and the stack they run on.

    python -m app.interfaces.workbench.server

It serves `static/` beside it and a small JSON API over `app.application` on `http://127.0.0.1:<workbench_port>`:
the stack's reading and its start, stop and restart; the runs and what each is doing now, a run's
status and timeline, its recorded turn inputs and outputs, its change; starting a run, answering its
stop, stopping, rejecting or force-terminating
it, and removing what a closed run kept; and the settings, read and applied through
`app.application.settings`, which reach only the runs started after them. The page opens each run's agent terminals directly on the
worker of the run's host (`app.agents.terminal`). It holds no state of its own: stopping it changes
no run and stops no part of the stack. WSL's systemd runs it (`orchestra-workbench.service`); it
never manages its own process.

Every API request carries the page's token in `X-Workbench-Token`; a request whose Host is not
this server's loopback address, or whose Origin is another site, is refused, so neither another
page in the browser nor a DNS-rebound name can use it.
"""
import asyncio
import base64
import concurrent.futures
import datetime
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.application import client as runs
from app.application import settings
from app.application import stack
from app.foundation import flows
from app.foundation import paths
from app.foundation import policy as P
from app.foundation import stages
from app.workspace import repos
from app.agents import adapters
from app.agents import nodes
from app.agents import terminal

# The page is this server's own, served from beside it.
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
TEMPORAL_UI = os.environ.get("TEMPORAL_UI", "http://localhost:8080")
JS = "text/javascript; charset=utf-8"
# Every file the page loads, and nothing else: its modules each by name, served as the type a browser runs.
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", JS),
          "/api.js": ("api.js", JS),
          "/ui.js": ("ui.js", JS),
          "/stack.js": ("stack.js", JS),
          "/picker.js": ("picker.js", JS),
          "/repository-editor.js": ("repository-editor.js", JS),
          "/start.js": ("start.js", JS),
          "/skills.js": ("skills.js", JS),
          "/rail.js": ("rail.js", JS),
          "/run.js": ("run.js", JS),
          "/accounting.js": ("accounting.js", JS),
          "/change.js": ("change.js", JS),
          "/diff.js": ("diff.js", JS),
          "/terminals.js": ("terminals.js", JS),
          "/terminal-cache.js": ("terminal-cache.js", JS),
          "/markdown.js": ("markdown.js", JS),
          "/worktrees.js": ("worktrees.js", JS),
          "/settings.js": ("settings.js", JS),
          # The tab's icon — the engineer's colour, the architect's and yours: named by the page, so no
          # browser asks for a `/favicon.ico` this server does not hold.
          "/favicon.svg": ("favicon.svg", "image/svg+xml"),
          "/vendor/xterm.js": ("vendor/xterm/xterm.js", JS),
          "/vendor/xterm-serialize.js": ("vendor/xterm-serialize/addon-serialize.js", JS),
          "/vendor/xterm.css": ("vendor/xterm/xterm.css", "text/css; charset=utf-8"),
          "/vendor/markdown-it.js": ("vendor/markdown-it/markdown-it.esm.min.mjs", JS)}
RUN_ID = re.compile(r"^[\w-]{1,64}$")
MAX_BODY = 1 << 20
MAX_TURN_FILE = 8 << 20
ANSWER_KEYS = {"stop", "action", "text", "confirm", "landing"}
# The page reads the stack three ways every few seconds, and a Windows worker's process takes about
# half a second to read: every request shares one reading at most this old, and a stack action drops it.
READING_SECONDS = 3
# A run's status is a query its own workflow worker answers; while that worker is down the page still
# shows the run, from its listing, after waiting this long for the answer.
STATUS_SECONDS = datetime.timedelta(seconds=5)


def agent_prompt(view, rdir=None):
    """Whether the active turn has reported a vendor dialog still waiting in its terminal, as its kind reads
    the turn's events — those of its retry in a fresh session when that is this turn's and the newer."""
    if view.get("state") != "running" or view.get("stage") not in stages.STAGE_ROLE:
        return False
    episode, round_number = view.get("episode"), view.get("round")
    if not isinstance(episode, int) or episode < 1 or not isinstance(round_number, int) or round_number < 0:
        return False
    rdir = rdir or terminal.run_dir(view["run_id"])
    name = terminal.turn_name(view["stage"], episode, round_number + 1)
    files = [attempt["events"] for attempt in terminal.turn_attempts(rdir, name)]
    if os.path.islink(rdir) or os.path.islink(os.path.dirname(files[0])):
        return False
    try:
        path = max((path for path in files if not os.path.islink(path) and os.path.isfile(path)),
                   key=os.path.getmtime)
        with open(path, "rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 65536))
            lines = stream.read().splitlines()
    except (FileNotFoundError, OSError, ValueError):
        return False
    events = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        # Only a hook's object is an event; a line cut by the tail, or anything else, is not.
        if isinstance(event, dict):
            events.append(event)
    return adapters.waiting(events)


def role_reply(status, rdir):
    """What the role the operator talked with last answered them in its terminal since its turn — what they settled
    there — while the run waits at a stop that takes guidance, for the page to send on as the operator's guidance
    with one press: {"role", "text"}, or None. That role remembers the talk in its own session, and the page sends
    its words to whichever role the operator picks. Each role's newest turn record is where its talk lands, and the
    answer given last decides: by when its hook recorded it, never by when its record last changed, since a record
    gains events that answer no one."""
    stop = status.get("stop") or {}
    sessions = (status.get("state") or {}).get("agent_sessions") or {}
    if "guide" not in (stop.get("actions") or []):
        return None
    said = [found for found in (_said(rdir, role, sessions.get(role)) for role in ("architect", "engineer"))
            if found]
    if not said:
        return None
    *_, role, text = max(said)
    return {"role": role, "text": text}


def _said(rdir, role, session):
    """(stamped, when, role, text): `role`'s last answer to the operator in its newest turn record, read by the kind
    whose events they are — a reply to words they typed, in its own session, never its turn's own answer — or None.
    `when` is the time its hook recorded it. An answer recorded before the hook stamped events has only its file's
    time, and comes before any stamped one — every agent's hook runs the one script of this checkout — so a stamped
    answer ranks first, and files' times decide only between two unstamped answers."""
    if not session:
        return None
    logs = os.path.join(rdir, "logs")
    try:
        if os.path.islink(rdir) or os.path.islink(logs):
            return None
        names = [name[:-len(".events")] for name in os.listdir(logs) if name.endswith(".events")
                 and stages.STAGE_ROLE.get(name.split("-", 1)[0]) == role]
        files = terminal.turn_files(rdir, max(names, key=lambda name: os.path.getmtime(
            terminal.turn_files(rdir, name)["events"])))
        if os.path.islink(files["events"]) or os.path.islink(files["prompt"]):
            return None
        when = os.path.getmtime(files["events"])
        with open(files["prompt"], "rb") as fh:
            prompt = fh.read(MAX_TURN_FILE + 1).decode("utf-8")
        with open(files["events"], "rb") as stream:
            # Each of its events carries the talk's inputs so far: its tail holds the newest whole.
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - MAX_TURN_FILE))
            lines = stream.read().splitlines()
    except (OSError, ValueError):
        return None
    events = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    said = adapters.reply(events, prompt, session)
    if not said:
        return None
    text, at = said
    return (at is not None, at if at is not None else when, role, text)


def turn_parts(path, prompt):
    """The parts a turn's prompt was built from, as recorded beside it — only while each is a part a prompt has
    and they render to that prompt, byte for byte; None for a turn with none, or with parts that are unreadable or
    no longer its prompt's."""
    if prompt is None or os.path.islink(path):
        return None
    try:
        with open(path, "rb") as fh:
            saved = fh.read(MAX_TURN_FILE + 1)
        parts = json.loads(saved.decode("utf-8")) if len(saved) <= MAX_TURN_FILE else None
    except (OSError, ValueError):
        return None
    if not isinstance(parts, list) or not all(
            isinstance(part, dict) and set(part) == {"part", "text"} and part["part"] in nodes.PARTS
            and isinstance(part["text"], str) for part in parts):
        return None
    return parts if nodes.render(parts) == prompt else None


class Loop:
    """One event loop in a thread of its own, holding the Temporal client every request uses."""

    def __init__(self, connect=runs.connect):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, name="workbench-temporal", daemon=True).start()
        self._connect, self._client = connect, None

    def call(self, work, timeout=120):
        async def attempt():
            if self._client is None:
                self._client = await self._connect()
            return await work(self._client)
        done = asyncio.run_coroutine_threadsafe(attempt(), self.loop)
        try:
            return done.result(timeout)
        except concurrent.futures.TimeoutError:
            # Its answer is no longer awaited, so the work is cancelled rather than left to finish unseen; a
            # call it already sent — a Stop, an answer — may still take effect in Temporal.
            done.cancel()
            raise


def trace_links():
    """A function from a trace id to its Langfuse page, when this machine has the keys; else None."""
    try:
        from app.observability import telemetry
        langfuse = telemetry.resolve()
    except Exception:                               # noqa: BLE001 - a link is optional
        return None
    if langfuse is None:
        return None
    return lambda trace_id: telemetry.trace_url(langfuse, trace_id)


def make_handler(call, policy, token, links=None, root=paths.REPO, environ=os.environ, accounting=None):
    """The page and its API over `call`, the Temporal client's loop, for the stack of `policy`. The settings
    the page reads and applies are the checkout's at `root`, as `environ` names them."""
    port = policy["workbench_port"]
    # What a run that Temporal no longer runs said the last time it was read: it says nothing else now,
    # and the list is read again every few seconds.
    finished = {}
    reading = {"at": None, "value": None}
    reading_lock = threading.Lock()

    def stack_reading():
        """The stack's reading, shared by the requests of a few seconds."""
        with reading_lock:
            if reading["at"] is None or time.monotonic() - reading["at"] > READING_SECONDS:
                try:
                    reading["value"] = call(lambda client: stack.status(policy, client))
                except runs.Refusal as exc:
                    # No Temporal to ask; the processes are still read.
                    reading["value"] = asyncio.run(stack.status(policy, None, str(exc)))
                reading["at"] = time.monotonic()
            return reading["value"]

    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}
    origins = terminal.allowed_origins(port)
    config = {"token": token, "temporal_ui": TEMPORAL_UI,
              "repositories_writable": repos.writable(root, environ),
              "terminal_ports": {name: target["terminal_port"] for name, target in policy["targets"].items()},
              "terminal_size": {"cols": terminal.COLS, "rows": terminal.ROWS,
                                "min_rows": terminal.MIN_ROWS, "max_rows": terminal.MAX_ROWS}}

    def descriptors():
        return repos.load(root=root, environ=environ)

    class Handler(BaseHTTPRequestHandler):
        server_version = "workbench"

        def log_message(self, fmt, *args):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

        def _send(self, status, body, kind="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; "
                             "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            try:
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                self.log_message("client disconnected before the response finished")

        def _refused(self, api):
            if self.headers.get("Host") not in hosts:
                return "unknown host"
            origin = self.headers.get("Origin")
            if origin is not None and origin not in origins:
                return "origin not allowed"
            if api and self.headers.get("X-Workbench-Token") != token:
                return "token required"
            return None

        def _error(self, exc):
            if isinstance(exc, repos.ReadOnly):
                return self._send(HTTPStatus.FORBIDDEN, {"error": str(exc)})
            if isinstance(exc, repos.Stale):
                return self._send(HTTPStatus.CONFLICT, {"error": str(exc)})
            if isinstance(exc, (runs.NotWaiting, stack.Busy)):
                return self._send(HTTPStatus.CONFLICT, {"error": str(exc)})
            if isinstance(exc, (runs.Refusal, repos.Refused, P.InvalidPolicy, flows.InvalidFlow)):
                return self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            self.log_error("request failed: %r", exc)
            return self._send(HTTPStatus.BAD_GATEWAY, {"error": "%s: %s" % (type(exc).__name__, exc)})

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path).path
            api = path.startswith("/api/")
            refusal = self._refused(api)
            if refusal:
                return self._send(HTTPStatus.FORBIDDEN, {"error": refusal})
            if not api:
                if path not in STATIC:
                    return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
                name, kind = STATIC[path]
                with open(os.path.join(PAGE, name), "rb") as fh:
                    data = fh.read()
                if name == "index.html":
                    data = data.replace(b"{{CONFIG}}", json.dumps(config).replace("<", "\\u003c").encode("utf-8"))
                return self._send(HTTPStatus.OK, data, kind)
            parts = [part for part in path.split("/") if part][1:]
            try:
                if parts == ["health"]:
                    return self._send(HTTPStatus.OK, stack_reading())
                if parts == ["runs"]:
                    query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    return self._send(HTTPStatus.OK, self._run_page((query.get("cursor") or [None])[0]))
                if parts == ["worktrees"]:
                    query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    run_id = (query.get("run") or [None])[0]
                    if run_id is not None and not RUN_ID.fullmatch(run_id):
                        raise repos.Refused("Enter a valid run ID.")
                    return self._send(HTTPStatus.OK, self._worktrees((query.get("repo") or [None])[0], run_id))
                if parts == ["landing"]:
                    query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    configured = settings.load(root=root, environ=environ)
                    catalog = descriptors()
                    return self._send(HTTPStatus.OK, call(lambda client: runs.landing_options(
                        client, repo=(query.get("repo") or [None])[0], descriptors=catalog, settings=configured)))
                if parts == ["skills"]:
                    query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    run_id = (query.get("run") or [None])[0]
                    catalog = None if run_id else descriptors()
                    configured = None if run_id else settings.load(root=root, environ=environ)
                    return self._send(HTTPStatus.OK, call(lambda client: runs.skill_catalog(
                        client, repo=(query.get("repo") or [None])[0], run_id=run_id,
                        descriptors=catalog, settings=configured)))
                if parts == ["repos"]:
                    return self._send(HTTPStatus.OK, [{"id": name, "target": repos.effective_target(entry)}
                        for name, entry in descriptors().items()])
                if parts == ["repos", "editor"]:
                    query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    catalog = repos.catalog(root, environ)
                    entry = catalog["entries"].get((query.get("name") or [None])[0])
                    return self._send(HTTPStatus.OK, dict(catalog, fields=repos.editor_fields(),
                                                          **repos.editor_metadata(entry)))
                if parts == ["settings"]:
                    return self._send(HTTPStatus.OK, settings.read(root, environ))
                if parts == ["flows"]:
                    # Read each time the page asks, as the files are: a flow edited shows at once.
                    return self._send(HTTPStatus.OK, {"default": settings.load(root=root, environ=environ).get(
                        "default_flow"),
                                                      "flows": flows.available()})
                if len(parts) >= 2 and parts[0] == "runs" and RUN_ID.match(parts[1]):
                    run_id = parts[1]
                    if len(parts) == 2:
                        return self._send(*self._run(run_id))
                    if parts[2:] == ["landing"]:
                        return self._send(HTTPStatus.OK, call(lambda client: runs.landing_options(client, run_id=run_id)))
                    if parts[2:] == ["turn"]:
                        return self._send(*self._turn(run_id))
                    if parts[2:] == ["history"]:
                        record = call(lambda client: runs.history(client, run_id))
                        if record is None:
                            return self._send(HTTPStatus.NOT_FOUND, {"error": "no run %r" % run_id})
                        return self._send(HTTPStatus.OK, record)
                    if parts[2:] == ["milestone"]:
                        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                        first = (query.get("from") or [""])[0]
                        last = (query.get("through") or [""])[0]
                        return self._send(HTTPStatus.OK, call(lambda client: runs.review_milestone(
                            client, run_id, first, last)))
                    if parts[2:] == ["accounting"]:
                        timing = call(lambda client: runs.timings(client, run_id))
                        if timing is None:
                            return self._send(HTTPStatus.NOT_FOUND, {"error": "no such run"})
                        cost = accounting.read(timing.pop("trace_id", None)) if accounting is not None else {
                            "available": False, "reason": "Langfuse accounting is not configured."}
                        return self._send(HTTPStatus.OK, dict(timing, cost=cost))
                    if parts[2:] == ["diff"]:
                        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=True)
                        asked, files_from = ((query.get(key) or [default])[0]
                                             for key, default in (("offset", "0"), ("files_from", None)))
                        if not asked.isdigit() or not (files_from is None or files_from.isdigit()):
                            return self._send(HTTPStatus.BAD_REQUEST,
                                              {"error": "offset and files_from must be whole numbers"})
                        # Which snapshot, and which of its files: its host's git checks every one of them.
                        base, tree, file = ((query.get(key) or [None])[0] for key in ("base", "tree", "file"))
                        return self._send(HTTPStatus.OK, call(lambda client: runs.review_diff(
                            client, run_id, int(asked), base=base, tree=tree, file=file,
                            files_from=None if files_from is None else int(files_from))))
                return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except Exception as exc:                # noqa: BLE001 - every failure is answered
                return self._error(exc)

        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path
            refusal = self._refused(True)
            if refusal:
                return self._send(HTTPStatus.FORBIDDEN, {"error": refusal})
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "too large"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("a JSON object is expected")
            except ValueError as exc:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            parts = [part for part in path.split("/") if part][1:]
            try:
                if parts == ["runs"]:
                    if body.get("mode") == "interactive":
                        handle = call(lambda client: runs.start_interactive(
                            client, body.get("repo"), body.get("workspace"), body.get("request_id"), body.get("title"),
                            settings_root=root, settings_environ=environ))
                        return self._send(HTTPStatus.OK, {"run_id": handle.id})
                    task = (body.get("task") or "").strip()
                    if not task:
                        return self._send(HTTPStatus.BAD_REQUEST, {"error": "a task is required"})
                    handle = call(lambda client: runs.start(client, task, repo=body.get("repo") or None,
                                                            auto_proceed=bool(body.get("auto_proceed")),
                                                            flow=body.get("flow") or None,
                                                            short_name=body.get("short_name"),
                                                            merge_preference=body.get("merge_preference"),
                                                            repository_revision=body.get("repository_revision"),
                                                            settings_root=root, settings_environ=environ))
                    return self._send(HTTPStatus.OK, {"run_id": handle.id})
                if parts == ["repos", "editor"]:
                    return self._edit_repository(body)
                if (len(parts) == 3 and parts[0] == "runs" and RUN_ID.match(parts[1])
                        and parts[2] in ("close-session", "resume-session")):
                    call(lambda client: runs.control_interactive(client, parts[1], parts[2].split("-")[0]))
                    return self._send(HTTPStatus.OK, {"accepted": True})
                if len(parts) == 3 and parts[0] == "runs" and RUN_ID.match(parts[1]) and parts[2] == "answer":
                    answer = {key: value for key, value in body.items() if key in ANSWER_KEYS}
                    if not answer.get("stop"):
                        return self._send(HTTPStatus.BAD_REQUEST, {"error": "the answer names the stop it is for"})
                    stop = call(lambda client: runs.answer(client, parts[1], answer))
                    return self._send(HTTPStatus.OK, {"answered": stop["id"], "action": answer.get("action")})
                if len(parts) == 3 and parts[0] == "runs" and RUN_ID.match(parts[1]) and parts[2] == "stop":
                    call(lambda client: runs.stop(client, parts[1]))
                    return self._send(HTTPStatus.OK, {"stopping": parts[1]})
                if len(parts) == 3 and parts[0] == "runs" and RUN_ID.match(parts[1]) and parts[2] == "terminate":
                    if body.get("confirm") is not True:
                        return self._send(HTTPStatus.BAD_REQUEST, {"error": "force terminate ends the run with no "
                                                                            "cleanup, so it must be confirmed"})
                    call(lambda client: runs.force_terminate(client, parts[1], "force terminated from the Workbench"))
                    return self._send(HTTPStatus.OK, {"terminated": parts[1]})
                if len(parts) == 3 and parts[0] == "runs" and RUN_ID.match(parts[1]) and parts[2] == "remove":
                    if body.get("confirm") is not True:
                        return self._send(HTTPStatus.BAD_REQUEST, {"error": "removing what a run kept deletes its "
                                                                            "unmerged work, so it must be confirmed"})
                    displayed = body.get("worktree")
                    if "worktree" in body and not isinstance(displayed, dict):
                        return self._send(HTTPStatus.BAD_REQUEST, {"error": "Invalid displayed worktree."})
                    call(lambda client: runs.remove_worktree(client, parts[1], displayed=displayed),
                         timeout=runs.REMOVAL.total_seconds() + 60)
                    return self._send(HTTPStatus.OK, {"removed": parts[1]})
                if len(parts) == 3 and parts[0] == "runs" and RUN_ID.match(parts[1]) and parts[2] == "reject":
                    if body.get("confirm") is not True:
                        return self._send(HTTPStatus.BAD_REQUEST, {"error": "reject ends the run and deletes its "
                                                                            "worktree and branch, so it must be confirmed"})
                    return self._send(HTTPStatus.OK, call(
                        lambda client: runs.reject(client, parts[1]),
                        timeout=(runs.REJECTED_WITHIN + runs.REMOVAL).total_seconds() + 60))
                if parts == ["settings"]:
                    return self._apply(body)
                if parts == ["stack"]:
                    action = body.get("action")
                    if action not in stack.ACTIONS:
                        return self._send(HTTPStatus.BAD_REQUEST, {"error": "the action is one of: %s"
                                                                            % ", ".join(stack.ACTIONS)})
                    try:
                        results = stack.ACTIONS[action](policy, body.get("component") or None)
                    finally:
                        with reading_lock:
                            reading["at"] = None
                    return self._send(HTTPStatus.OK, {"results": results, "health": stack_reading()})
                return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except runs.NotAccepted as exc:
                return self._send(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})
            except Exception as exc:                # noqa: BLE001 - every failure is answered
                return self._error(exc)

        def _apply(self, body):
            """The Settings view's Apply: what it read, as it is now; 409 when the settings changed since it read
            them, 403 where no Apply writes them, else a refusal with the JSON Pointer of its setting."""
            try:
                return self._send(HTTPStatus.OK, settings.apply(body.get("changes"), body.get("revision"),
                                                                root, environ))
            except P.InvalidPolicy as exc:
                status = (HTTPStatus.CONFLICT if isinstance(exc, settings.Stale)
                          else HTTPStatus.FORBIDDEN if isinstance(exc, settings.ReadOnly) else HTTPStatus.BAD_REQUEST)
                return self._send(status, {"error": exc.reason, "pointer": exc.pointer})

        def _run_page(self, cursor):
            """One page of runs with each one's state, and the cursor for the page of older runs."""
            try:
                # Strictly, so a cursor this page did not hand out is refused here rather than
                # reaching Temporal, which answers a bad page token with an opaque retry error.
                token = base64.urlsafe_b64decode(cursor.encode("ascii")) if cursor else None
                if cursor and base64.urlsafe_b64encode(token).decode() != cursor:
                    raise ValueError(cursor)
            except Exception:                       # noqa: BLE001 - a cursor we did not write
                raise runs.Refusal("that is not a cursor this page handed out")

            health = stack_reading()

            async def read(client):
                listed, older = await runs.runs(client, cursor=token)

                async def one(run):
                    if run["run_id"] in finished:
                        return finished[run["run_id"]]   # a finished run's state never changes again
                    try:
                        status = await runs.status(client, run["run_id"], STATUS_SECONDS)
                    except Exception:               # noqa: BLE001 - a run whose status fails still lists
                        return runs.view(run, None, health)
                    shown = runs.view(run, status, health)
                    # Where a rejected run's cleanup stands: the one thing of a closed run that a later
                    # removal still changes, so its removal is asked after until nothing of it is left.
                    shown["cleanup"] = None
                    if shown["status"] == "REJECTED":
                        try:
                            shown["cleanup"] = runs.cleanup(run, status, await runs.removal(client, run["run_id"]))
                        except Exception:           # noqa: BLE001 - not read now: said so, never guessed
                            shown["cleanup"] = "unknown"
                    shown["agent_prompt"] = agent_prompt(shown)
                    if run["execution"] != "RUNNING" and shown["cleanup"] is None:
                        finished[run["run_id"]] = shown
                    return shown
                return (list(await asyncio.gather(*(one(run) for run in listed))), older)

            shown, older = call(read)
            return {"runs": shown, "cursor": base64.urlsafe_b64encode(older).decode() if older else None}

        def _edit_repository(self, body):
            if not repos.writable(root, environ):
                raise repos.ReadOnly("This repository list is managed outside the Workbench.")
            current = repos.catalog(root, environ)
            if body.get("revision") != current["revision"]:
                raise repos.Stale("The repository list changed. Close and reopen the editor.")
            if not {"original", "name", "entry"} <= body.keys():
                raise repos.Refused("The editor must specify which repository to save or remove.")
            original, name, entry = (body[key] for key in ("original", "name", "entry"))
            if name is None and body.get("confirm") is not True:
                raise repos.Refused("Removing a saved repository requires confirmation.")
            candidate = repos.changed(current, original, name, entry)
            if name is not None:
                configured = settings.load(root=root, environ=environ)
                call(lambda client: runs.worktrees_of(client, repo=name, descriptors=candidate, settings=configured))
            saved = repos.save(candidate, current["revision"], root, environ)
            return self._send(HTTPStatus.OK, {"name": name, "revision": saved["revision"]})

        def _worktrees(self, repo, run_id=None):
            """Every worktree of one repository and its merge state, read by that repository's own host,
            with the run whose recorded worktree it matches, and whether that run has closed."""
            catalog = None if run_id else descriptors()
            configured = None if run_id else settings.load(root=root, environ=environ)

            async def read(client):
                selected, view = await runs.worktrees_of(client, repo=repo, descriptors=catalog,
                                                         settings=configured, run_id=run_id)
                rows = []
                for row in view["rows"]:
                    listed = (await runs.execution(client, row["branch"])
                              if row["state"] != "base" and row["branch"] and RUN_ID.match(row["branch"]) else None)
                    kept = False
                    if listed:
                        try:
                            current = await runs.status(client, row["branch"], STATUS_SECONDS)
                            displayed = {"target": selected["target"], "path": row["path"], "queue": view["target_queue"]}
                            if not await runs.matches_worktree(client, current, displayed):
                                listed = None
                            elif listed["execution"] != "RUNNING":
                                kept = runs.not_kept(listed, current, await runs.removal(client, row["branch"])) is None
                        except Exception:           # noqa: BLE001 - its worker down: removable is not known
                            listed = None
                    rows.append(dict(row, run=listed and listed["execution"], removable=kept))
                return selected, view, rows
            selected, view, rows = call(read)
            result = {"repo": selected["id"], "target": selected["target"], "target_queue": view["target_queue"],
                      "base_branch": view["base_branch"], "rows": rows}
            if run_id:
                result["recorded"] = {"path": selected["path"], "target": selected["target"]}
            elif repo in catalog:
                result["descriptor_revision"] = repos.repository_revision(catalog[repo])
            return result

        def _run(self, run_id):
            health = stack_reading()

            async def read(client):
                execution = await runs.execution(client, run_id)
                try:
                    return await runs.status(client, run_id, STATUS_SECONDS), execution, None
                except Exception as exc:            # noqa: BLE001 - its workflow worker down, or not answering
                    return None, execution, "its status cannot be read now: %s" % exc
            status, execution, unreadable = call(read)
            if status is None and (execution is None or unreadable is None):
                return HTTPStatus.NOT_FOUND, {"error": "no run %r" % run_id}
            removal = None
            interactive = (execution or {}).get("mode") == "interactive"
            if execution and execution["execution"] != "RUNNING" and not unreadable and not interactive:
                removal = call(lambda client: runs.removal(client, run_id))
            # A run whose worker is down is still shown, from its listing: what blocks it is the point.
            status = status or {"state": {}, "stop": None, "lines": [], "timeline": [], "queue": None}
            status["unreadable"] = unreadable
            status["view"] = runs.view(execution or {"run_id": run_id, "execution": None, "started": None,
                                                     "closed": None, "task_queue": None},
                                       None if unreadable else status, health)
            status["view"]["agent_prompt"] = agent_prompt(status["view"])
            status["view"]["reply"] = None if unreadable else role_reply(status, terminal.run_dir(run_id))
            status["view"]["kept"] = not interactive and not unreadable and runs.not_kept(execution, status, removal) is None
            status["view"]["cleanup"] = None if unreadable else runs.cleanup(execution, status, removal)
            if status["view"]["kept"]:
                # What its Worktrees view is opened on: the repository as the worktree view takes it again.
                state = status["state"]
                status["view"]["worktrees_of"] = repos.selector(state.get("repo"), state.get("repo_path"),
                                              state.get("target"))
            trace_id = status["state"].get("trace_id")
            status["links"] = {"temporal": "%s/namespaces/%s/workflows/%s" % (TEMPORAL_UI, runs.NAMESPACE, run_id),
                               "trace": links(trace_id) if links and trace_id else None}
            return HTTPStatus.OK, status

        def _turn(self, run_id):
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            stage = (query.get("stage") or [""])[0]
            episode = (query.get("episode") or [""])[0]
            round_number = (query.get("round") or [""])[0]
            if (stage not in stages.STAGE_ROLE
                    or not episode.isdecimal() or not round_number.isdecimal()
                    or len(episode) > 9 or len(round_number) > 9
                    or int(episode) < 1 or int(round_number) < 1):
                return HTTPStatus.BAD_REQUEST, {"error": "name a completed turn by stage, episode and round"}
            start = call(lambda client: runs.started(client, run_id))
            if start is None:
                return HTTPStatus.NOT_FOUND, {"error": "no run %r" % run_id}
            # A profile can change at a stop. Each activity records its own agent; the start is the
            # fallback for histories lacking that evidence, never the run's currently selected agent.
            role = ((start.get("policy") or {}).get("roles") or {}).get(stages.STAGE_ROLE[stage])
            recorded = call(lambda client: runs.history(client, run_id))
            for attempt in reversed((recorded or {}).get("attempts", [])):
                if (attempt["stage"] == stage and attempt["episode"] == int(episode) and
                        attempt["round"] == int(round_number) and attempt.get("agent")):
                    role = attempt["agent"]
                    break
            try:
                kind = adapters.for_role(role) if role else None
            except adapters.Refused:
                kind = None

            rdir = terminal.run_dir(run_id)
            name = terminal.turn_name(stage, int(episode), int(round_number))
            logs = os.path.dirname(terminal.turn_files(rdir, name)["prompt"])
            if os.path.islink(rdir) or os.path.islink(logs):
                raise runs.Refusal("the turn's log directory cannot be followed through a link")
            attempts = []
            for index, files in enumerate(terminal.turn_attempts(rdir, name)):
                record = {"attempt": "retried with a new session" if index else "original"}
                for key, ext in (("input", "prompt"), ("output", "out")):
                    path = files[ext]
                    if os.path.islink(path):
                        raise runs.Refusal("a turn log cannot be followed through a link")
                    try:
                        with open(path, "rb") as fh:
                            saved = fh.read(MAX_TURN_FILE + 1)
                        if len(saved) > MAX_TURN_FILE:
                            raise runs.Refusal("this turn's %s is too large for the page; read its local log" % key)
                        record[key] = saved.decode("utf-8")
                    except FileNotFoundError:
                        record[key] = None
                if record["output"] is not None and kind is not None:
                    message = kind.final_message(record["output"])
                    if message != record["output"]:
                        record["message"] = message
                parts = turn_parts(files["parts"], record["input"])
                if parts is not None:
                    record["parts"] = parts
                if record["input"] is not None or record["output"] is not None:
                    attempts.append(record)
            return HTTPStatus.OK, {"attempts": attempts}

    return Handler


def serve(policy, call, links=None, host="127.0.0.1", accounting=None):
    server = ThreadingHTTPServer((host, policy["workbench_port"]),
                                 make_handler(call, policy, terminal.token(), links, accounting=accounting))
    server.daemon_threads = True
    return server


def main():
    from app.observability import accounting, telemetry
    policy = settings.load()
    server = serve(policy, Loop().call, trace_links(), accounting=accounting.Reader(telemetry.resolve()))
    print("workbench on http://127.0.0.1:%d" % policy["workbench_port"], flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
