"""Live agent terminals on this host, and a role turn run in one.

A run's role has one terminal on its target host, from its first turn until the run is
merged, discarded or otherwise ended. The terminal is this worker's: it records every byte the
agent draws to `tmp/orchestration/<run-id>/terminals/<role>.out`, and serves the record and
the live bytes on the worker's WebSocket, `ws://127.0.0.1:<terminal_port>/<run-id>/<role>`,
taking keystrokes back. Whoever holds the page can watch, press Esc and type at any time.

A controller turn replaces the agent process under the terminal: the previous one ends,
and the agent's CLI starts again in the worktree with the role's session resumed by exact id
and the prompt delivered through its adapter. That process runs under `ptyhost.py`, launched through
`launch.py`'s tree, so the turn's own failure ends it with everything it started and the
worker's death ends every terminal's agent. The turn ends on the agent's own completion of
that prompt, which its hooks write through `turn_hook.py` into the turn's own events file and
its kind's adapter reads there (`app.agents.adapters`): completions of anything the operator
typed, of a background task finishing later, or of a turn of the agent's own never end it;
neither does an interrupt, which completes nothing. A successful turn leaves the agent
running, live.
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from http import HTTPStatus

from app.agents import adapters
from app.agents import launch
from app.foundation import paths
from app.foundation import policy as P
from app.foundation import stages

# Both are launched by path, by us and by the vendors' own hooks, and neither imports
# anything of ours: they are found beside this module, not through the checkout root.
HERE = os.path.dirname(os.path.abspath(__file__))
PTYHOST = os.path.join(HERE, "ptyhost.py")
TURN_HOOK = os.path.join(HERE, "turn_hook.py")
# Where a turn's events file is named in its agent's environment; turn_hook.py, which imports nothing of ours,
# reads the same name.
TURN_EVENTS = "ORCHESTRA_TURN_EVENTS"
# The page's token, shared by the workbench and both workers through the one checkout.
TOKEN_FILE = os.path.join(paths.SECRETS, "workbench.token")
COLS, ROWS = 160, 48
# A terminal's rows follow a maximized page — as a console window's do — within these bounds; its columns stay
# COLS, the width the agents lay their screens out for. The PTY host takes a size in its stdin as a sequence no key
# makes (ptyhost.py), and the record marks each size where it began, so a page replays each part at its own.
MIN_ROWS, MAX_ROWS = 24, 200
RESIZE = b"\x1b_orchestra-size;%d;%d\x1b\\"
SIZE_MARK = b"\x1b]5379;%d;%d\x07"
TICK_SECONDS = 1.0
# How long a turn whose kind reads a held start (`held`) may go without an event before what its screen shows is
# read, and how much of the screen: its CLI starts and submits the prompt within seconds (measured, both hosts) —
# the rest is the operator's, to answer the dialog in the role's terminal — and a dialog that holds it is drawn last.
BEGIN_SECONDS = 120
HELD_TAIL = 64 * 1024
# How long a begun turn whose kind reads a stop for the operator (`halted`) may record no new event and draw
# nothing before its screen is read: as long as a start, the rest the operator's to answer in the role's terminal.
HALT_SECONDS = 120
# The page's subprotocol. The token is offered beside it, in the handshake's own header, so it
# never appears in a URL the browser prints to its console or a proxy writes to a log.
PROTOCOL = "workbench.v1"
STREAM_PROTOCOL = "workbench.v2"
STREAM_CHUNK = 65536
TOKEN_PROTOCOL = "token."
# A turn tried again in a fresh session, its first one lost, keeps its files under its name and this.
RETRIED = "-rehydrated"
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][0-9A-B]|\x1b[=>]")


def run_dir(run_id):
    return os.path.join(paths.RUNTIME_ROOT, run_id)


def record_path(run_id, role):
    return os.path.join(run_dir(run_id), "terminals", "%s.out" % role)


def turn_name(stage, episode, attempt):
    """The name a turn's files take in its run's logs: its stage, its episode, and its attempt — the round
    it is, from 1."""
    return "%s-e%d-%d" % (stage, episode, attempt)


def turn_files(rdir, name):
    """The files a turn named `name` leaves in the logs of the run at `rdir`, by what each holds: the prompt
    it was given and the parts it was built from, what it answered, its errors and its events."""
    logs = os.path.join(rdir, "logs")
    files = {ext: os.path.join(logs, "%s.%s" % (name, ext)) for ext in ("prompt", "out", "err", "events")}
    files["parts"] = os.path.join(logs, "%s.parts.json" % name)
    return files


def record_parts(rdir, name, parts):
    """Keep the parts a turn's prompt is built from beside the prompt the turn named `name` is given."""
    path = turn_files(rdir, name)["parts"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        json.dump(parts, fh, ensure_ascii=False)


def turn_attempts(rdir, name):
    """The files of each attempt the turn named `name` made: its first, then its retry in a fresh session while
    that retry is this turn's. A Continue runs a turn again under its name and writes its prompt anew, so a
    retry older than that prompt is the attempt before's: it stays where it is, and is not this turn's."""
    first, retry = turn_files(rdir, name), turn_files(rdir, name + RETRIED)

    def written(path):
        try:
            return os.stat(path, follow_symlinks=False).st_mtime
        except OSError:
            return None

    began = written(first["prompt"])
    retried = [stamp for stamp in map(written, retry.values()) if stamp is not None]
    if retried and (began is None or max(retried) >= began):
        return [first, retry]
    return [first]


def token():
    """The workbench's token, made once: random, never logged, never in the repository's history."""
    try:
        with open(TOKEN_FILE, encoding="utf-8") as fh:
            value = fh.read().strip()
        if value:
            return value
    except FileNotFoundError:
        pass
    import secrets
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    try:
        fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        # Another process made it first: that one is the token.
        return token()
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(secrets.token_urlsafe(32))
    return token()


def allowed_origins(workbench_port):
    return {"http://127.0.0.1:%d" % workbench_port, "http://localhost:%d" % workbench_port}


def plain(data):
    """What a terminal's bytes say, without the escape sequences that draw them."""
    return _ANSI.sub("", data.decode("utf-8", "replace")).replace("\r", "")


class _Agent:
    """One agent process under a terminal, in its own contained tree."""

    def __init__(self, terminal, argv, cwd, env, rows=ROWS, name=None, cleanup=None):
        self.tree = launch._Tree(name) if name else launch._Tree()
        self.tail_only = name is not None
        self.proc = self.tree.start([sys.executable, PTYHOST, str(COLS), str(rows), "--"] + list(argv), cwd,
                                    subprocess.PIPE, subprocess.PIPE, subprocess.DEVNULL, env)
        self.output = bytearray()
        # When it last drew anything: a CLI at work keeps redrawing — its spinner, its timer — and one stopped for
        # the operator draws nothing (measured, Claude).
        self.heard = time.monotonic()
        self.lock = threading.Lock()
        self.ended = False
        self.expiry_timer = None
        self.cleanup = cleanup
        self.interactive_exit = None
        self.verify_conversation = None
        self.conversation_changed = False
        self.pump = threading.Thread(target=self._pump, args=(terminal,), daemon=True)
        self.pump.start()

    def _pump(self, terminal):
        while True:
            data = self.proc.stdout.read1(65536) if hasattr(self.proc.stdout, "read1") else self.proc.stdout.read(4096)
            if not data:
                break
            if self.verify_conversation and not self.verify_conversation():
                self.conversation_changed = True
                try:
                    self.end()
                except (launch.ExecutorError, OSError, subprocess.SubprocessError) as exc:
                    if self.interactive_exit:
                        self.interactive_exit("The CLI left the managed conversation and its process exit could not be verified.")
                    print(f"Interactive terminal cleanup for {terminal.run_id}: {exc}", file=sys.stderr, flush=True)
                    self.proc.stdout.close()
                    return
                break
            self.output += data
            if self.tail_only and len(self.output) > HELD_TAIL:
                del self.output[:-HELD_TAIL]
            self.heard = time.monotonic()
            terminal.emit(data)
        self.proc.stdout.close()
        self.proc.wait()
        # The agent is done; anything it left behind goes with it, and the terminal stops being live.
        terminal.agent_gone(self)

    def write(self, data):
        if self.verify_conversation and not self.verify_conversation():
            return
        try:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def resize(self, rows):
        # One write, so the PTY host reads the sequence whole.
        self.write(RESIZE % (rows, COLS))

    def returncode(self):
        return self.proc.poll()

    def end(self):
        with self.lock:
            if self.ended:
                return
            self.ended = True
        if self.expiry_timer:
            self.expiry_timer.cancel()
        try:
            if self.proc.poll() is None:
                self.tree.stop(self.proc)
            self.tree.kill()
        finally:
            self.tree.close()
            if self.cleanup:
                self.cleanup()
            try:
                self.proc.stdin.close()
            except OSError:
                pass


class Terminal:
    """A role's terminal: its record, its viewers, and the agent process currently under it."""

    def __init__(self, run_id, role):
        self.run_id, self.role = run_id, role
        self.path = record_path(run_id, role)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.lock = threading.Lock()
        self.viewers = []
        self.agent = None
        self.interactive_lock = threading.Lock()
        self.interactive_basis = None
        self.conversation = None
        self.expiry = None
        self.record = None
        # Its rows, the one size every viewer draws: until a Restore or the worker's restart, a turn starting
        # at the size the last Maximize set.
        self.rows = ROWS

    def state(self):
        """What a viewer is told of it: whether an agent is under it, and its size — whose presence also says this
        worker takes a resize."""
        return json.dumps({"live": self.live(), "size": [COLS, self.rows]})

    def emit(self, data):
        with self.lock:
            if self.record is None:
                # The terminal is the sole writer. Keep its file position across writes instead
                # of asking the mount to find EOF for every chunk while viewers read the record.
                self.record = open(self.path, "r+b", opener=lambda path, flags: os.open(path, flags | os.O_CREAT))
                self.record.seek(0, os.SEEK_END)
            self.record.write(data)
            self.record.flush()
            viewers = list(self.viewers)
        for deliver in viewers:
            deliver(data)

    def announce(self):
        """Tell every viewer whether an agent is under this terminal now, so none is told it is live when it is not,
        and its size."""
        state = self.state()
        with self.lock:
            viewers = list(self.viewers)
        for deliver in viewers:
            deliver(state)

    def attach(self, deliver, *, replay=True):
        """Subscribe before optionally taking the record's snapshot; streaming viewers only need notifications."""
        with self.lock:
            try:
                if replay:
                    with open(self.path, "rb") as fh:
                        backlog = fh.read()
                else:
                    backlog = b""
            except FileNotFoundError:
                backlog = b""
            self.viewers.append(deliver)
        return backlog

    def detach(self, deliver):
        with self.lock:
            if deliver in self.viewers:
                self.viewers.remove(deliver)

    def type(self, data):
        # Keys carry no size: the sequence that resizes the PTY host is the worker's alone.
        if RESIZE[:RESIZE.index(b";")] in data:
            return
        agent = self.agent
        if agent is not None:
            agent.write(data)

    def resize(self, rows):
        """Its rows, asked for by a page's Maximize or Restore: held for the turns to come, given to the agent under
        it, marked in the record where the new size begins — which every viewer draws — and announced. Raises
        ValueError outside MIN_ROWS..MAX_ROWS, the size left as it was."""
        if not isinstance(rows, int) or isinstance(rows, bool) or not MIN_ROWS <= rows <= MAX_ROWS:
            raise ValueError("a terminal takes %d to %d rows, not %r" % (MIN_ROWS, MAX_ROWS, rows))
        if rows == self.rows:
            return
        self.rows = rows
        self.emit(SIZE_MARK % (COLS, rows))
        agent = self.agent
        if agent is not None:
            agent.resize(rows)
        self.announce()

    def start(self, argv, cwd, env, name=None, cleanup=None):
        self.end_agent()
        # The size every turn begins at, marked again: a page that drew the record at another size — before a
        # worker's restart — draws this turn at the turn's.
        self.emit(SIZE_MARK % (COLS, self.rows))
        self.agent = _Agent(self, argv, cwd, env, self.rows, name=name, cleanup=cleanup)
        self.announce()
        return self.agent

    def end_agent(self):
        """End the agent under this terminal; an end its tree cannot prove is raised, after the terminal is
        told it has no agent."""
        agent, self.agent = self.agent, None
        if agent is not None:
            try:
                agent.end()
            finally:
                agent.pump.join(timeout=launch.GRACE_SECONDS)
                self.announce()

    def agent_gone(self, agent):
        """That agent's process ended by itself: it leaves the terminal, which stops being live."""
        current = self.agent is agent
        if current:
            self.agent = None
        try:
            agent.end()
        finally:
            self.announce()
            if current and getattr(agent, "interactive_exit", None):
                agent.interactive_exit("The CLI left the managed conversation. Resume to reopen it."
                                       if agent.conversation_changed else "The session terminal exited. Resume or close it.")

    def close(self):
        try:
            self.end_agent()
        finally:
            with self.lock:
                if self.record is not None:
                    self.record.close()
                    self.record = None
                viewers, self.viewers = list(self.viewers), []
            # Each viewer's connection closes, so a page attaches again to whatever terminal comes next.
            for deliver in viewers:
                deliver(None)

    def live(self):
        agent = self.agent
        return agent is not None and agent.returncode() is None


_terminals = {}
_terminals_lock = threading.Lock()


def get(run_id, role):
    with _terminals_lock:
        return _terminals.get((run_id, role))


def open_terminal(run_id, role):
    with _terminals_lock:
        terminal = _terminals.get((run_id, role))
        if terminal is None:
            terminal = _terminals[(run_id, role)] = Terminal(run_id, role)
        return terminal


def close_run(run_id):
    """End every terminal of a run on this host; their records stay. Each closes even when another's agent
    could not be proved ended, and that failure is raised once all have: what comes next — a merge, a
    discard — must not go on as though the worktree were free."""
    with _terminals_lock:
        closing = [_terminals.pop(key) for key in list(_terminals) if key[0] == run_id]
    failed = None
    for terminal in closing:
        try:
            terminal.close()
        except Exception as exc:                    # noqa: BLE001 - raised below, once every terminal is closed
            failed = failed or exc
    if failed is not None:
        raise failed


def end_agent(run_id, role):
    """End a role's agent on this host, keeping its terminal and record: its turn failed."""
    terminal = get(run_id, role)
    if terminal is not None:
        terminal.end_agent()


def open_interactive(run_id, argv, workspace, env, adapter, prompt, resume, timeout, cleanup, basis=None, *,
                     owner=None, timely=None, profile=None, on_exit=None):
    """Hand a ready native conversation to the worker's terminal registry."""
    term = owner if owner is not None else open_terminal(run_id, "engineer")
    name = "orchestra-" + run_id
    with term.interactive_lock:
        if get(run_id, "engineer") is not term:
            raise launch.ExecutorError("the interactive session was closed during startup")
        if timely:
            timely()
        if term.live() and term.conversation and resume in (None, term.conversation):
            cleanup()
            return dict(term.interactive_basis, session=term.conversation, expires=term.expiry)
        launch.wait_interactive_tree_exit(name)
        events = os.path.join(run_dir(run_id), "session-start.events")
        try:
            os.unlink(events)
        except FileNotFoundError:
            pass
        argv, extra = adapter.interactive(argv, prompt, events,
                                          lambda label, source, events="-": sink(events, label, source),
                                          **({"profile": profile} if profile is not None else {}))
        term.interactive_basis = None
        term.conversation = None
        if timely:
            timely()
        agent = term.start(argv, workspace, dict(env, **extra, **{TURN_EVENTS: events}), name=name, cleanup=cleanup)
        try:
            deadline = time.monotonic() + min(BEGIN_SECONDS, timeout)
            while time.monotonic() < deadline and agent.returncode() is None:
                if timely:
                    timely()
                for event in _events(events):
                    if event.get("_hook") != "SessionStart":
                        continue
                    identity = event.get("session_file") or event.get("session_id")
                    if not isinstance(identity, str) or not identity or (resume and resume != identity):
                        raise launch.ExecutorError("the CLI did not confirm the requested native conversation")
                    term.interactive_basis = dict(basis or {})
                    if hasattr(adapter, "interactive_metadata"):
                        term.interactive_basis.update(adapter.interactive_metadata(event, extra))
                    term.conversation = identity
                    term.expiry = time.time() + timeout
                    agent.interactive_exit = on_exit
                    if not getattr(adapter, "BLOCKS_INTERACTIVE_SWITCH", False):
                        agent.verify_conversation = _watch_conversation(events, identity)
                        if not agent.verify_conversation():
                            raise launch.ExecutorError("the CLI left the managed conversation during startup")

                    def expire():
                        with term.interactive_lock:
                            if term.agent is agent:
                                term.end_agent()

                    timer = threading.Timer(timeout, expire)
                    timer.daemon = True
                    agent.expiry_timer = timer
                    timer.start()
                    if on_exit and not term.live():
                        on_exit("The session terminal exited. Resume or close it.")
                    return dict(term.interactive_basis, session=identity, expires=term.expiry)
                _activity_tick("interactive-start")
                time.sleep(0.2)
            raise launch.ExecutorError("the CLI did not confirm interactive startup; see its terminal")
        except BaseException:
            term.end_agent()
            raise


def _watch_conversation(events, identity):
    previous_size = None

    def unchanged():
        nonlocal previous_size
        try:
            size = os.path.getsize(events)
            if size == previous_size:
                return True
            recent = _events(events)
        except OSError:
            return False
        starts = [event for event in recent if event.get("_hook") == "SessionStart"]
        if not starts or any(event.get("session_id") != identity for event in starts):
            return False
        previous_size = size
        return True

    return unchanged


def release_interactive_start(owner):
    with owner.interactive_lock:
        if owner.agent is None and owner.conversation is None and get(owner.run_id, "engineer") is owner:
            close_run(owner.run_id)


def recover_interactive(run_id):
    term = get(run_id, "engineer")
    if term:
        with term.interactive_lock:
            if term.live() and term.conversation and term.interactive_basis:
                return dict(term.interactive_basis, session=term.conversation, expires=term.expiry)
    raise launch.ExecutorError("the worker has no live startup it can verify; close this session")


def close_interactive(run_id):
    term = open_terminal(run_id, "engineer")
    with term.interactive_lock:
        close_run(run_id)
        launch.wait_interactive_tree_exit("orchestra-" + run_id)


def close_interactive_terminals():
    with _terminals_lock:
        owned = [run_id for (run_id, role), term in _terminals.items()
                 if role == "engineer" and term.agent and re.fullmatch(r"interactive-[0-9a-f]{32}", run_id)]
    for run_id in owned:
        try:
            close_interactive(run_id)
        except (launch.ExecutorError, OSError, subprocess.SubprocessError) as exc:
            print(f"Interactive cleanup for {run_id}: {exc}", file=sys.stderr, flush=True)


# ---- a role turn -------------------------------------------------------------------------

def sink(events, label, source):
    """The program an agent calls with each event of its turn: `turn_hook.py`, writing into the turn's own
    events file. `source` is where the agent puts the payload — `stdin`, or `argument`, its last."""
    return [sys.executable.replace("\\", "/"), TURN_HOOK.replace("\\", "/"), events.replace("\\", "/"), label,
            source]


def _events(path):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except FileNotFoundError:
        return []
    events = []
    for line in lines:
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    return events


def _activity_tick(name):
    from temporalio import activity
    from temporalio.exceptions import CancelledError
    if not activity.in_activity():
        return
    activity.heartbeat(name)
    if activity.is_cancelled():
        raise CancelledError("role-run %s cancelled" % name)


def run_turn(worktree, argv, rdir, name, prompt, timeout, env, on_tick=None, *, kind):
    """The execution seam: one role turn in the role's live terminal; returns (exit status, output).

    The turn is `kind`'s: its adapter wires the turn's end into the turn's own events file, reads the turn's
    completion from it, and says what the finished turn leaves for the role-run to read. Logs under the
    run's directory keep the prompt, that output, the turn's events, and — as its error text — what the
    terminal showed during the turn.
    """
    # The run already decided which agent this turn is; re-deriving it from the command would be a second
    # authority, and a kind this host cannot load is refused before the turn leaves anything behind.
    try:
        adapter = adapters.load(kind)
    except adapters.Refused as exc:
        raise launch.ExecutorError(str(exc)) from exc

    paths = turn_files(rdir, name)
    os.makedirs(os.path.dirname(paths["prompt"]), exist_ok=True)
    with open(paths["prompt"], "w", encoding="utf-8", newline="") as fh:
        fh.write(prompt)
    executable = shutil.which(argv[0])
    if not executable:
        raise launch.ExecutorError("%s is not installed on this host" % argv[0])
    if os.path.exists(paths["events"]):
        os.remove(paths["events"])
    argv = [executable] + list(argv[1:])
    if hasattr(adapter, "in_worktree"):
        argv = adapter.in_worktree(argv, worktree)
    session = adapter.session_in(argv)
    # The turn's events file is also in the agent's environment, for a kind whose hook names it as `-`: one hook
    # definition on every turn, which a vendor that trusts a hook by its exact definition — the operator trusting
    # it, at the vendor's own review in the role's terminal — trusts once.
    env = dict(os.environ if env is None else env, **{TURN_EVENTS: paths["events"]})
    argv = adapter.wire(argv, paths["events"],
                        lambda label, source, events=paths["events"]: sink(events, label, source))
    supplied = prompt
    if hasattr(adapter, "prompt_input"):
        supplied, extra = adapter.prompt_input(prompt, paths)
        env.update(extra)
    # Options such as `--add-dir` take several values; `--` keeps the prompt from becoming one of them.
    argv += ["--", supplied]

    run_id = os.path.basename(os.path.normpath(rdir))
    role = stages.STAGE_ROLE[name.split("-")[0]]
    terminal = open_terminal(run_id, role)
    tick = on_tick or (lambda: _activity_tick(name))
    agent = terminal.start(argv, worktree, env)

    def finish(rc, out):
        with open(paths["out"], "w", encoding="utf-8", newline="") as fh:
            fh.write(out)
        with open(paths["err"], "w", encoding="utf-8", newline="") as fh:
            fh.write(plain(bytes(agent.output)))
        if rc != 0:
            # A failed turn is a failed step: its agent does not stay behind.
            terminal.end_agent()
        return rc, out

    try:
        deadline = time.monotonic() + timeout
        begun_by = time.monotonic() + BEGIN_SECONDS
        seen, quiet_since = 0, time.monotonic()
        while True:
            events = _events(paths["events"])
            if len(events) != seen:
                seen, quiet_since = len(events), time.monotonic()
            done = adapter.completion(events, prompt, session)
            if done is not None:
                ok, message, session = done
                return finish(0 if ok else 1, adapter.output(message, session))
            # A start its CLI holds on a dialog for the operator, unanswered, fails the step saying why, rather than
            # waiting out the turn's limit; nothing here ever answers it. Read only once the turn should long have
            # begun: before, the screen may show the prompt itself, which can quote any dialog.
            if not events and hasattr(adapter, "held") and time.monotonic() >= begun_by:
                why = adapter.held(plain(bytes(agent.output[-HELD_TAIL:])))
                if why:
                    finish(1, "")
                    raise launch.ExecutorError("the turn did not begin within %ds: %s" % (BEGIN_SECONDS, why))
            # So does a begun turn its CLI stopped for the operator without a hook — read only once it has gone
            # silent, no hook and nothing drawn: what it drew is a stream, not its screen as it stands, so a line
            # in it is a stop only when nothing has moved since, as nothing does under a CLI that stopped and
            # always does under one at work.
            silent = time.monotonic() - max(quiet_since, agent.heard)
            if events and hasattr(adapter, "halted") and silent >= HALT_SECONDS:
                why = adapter.halted(plain(bytes(agent.output[-HELD_TAIL:])), events)
                if why:
                    finish(1, "")
                    raise launch.ExecutorError("the turn went silent for %ds: %s" % (HALT_SECONDS, why))
            rc = agent.returncode()
            if rc is not None:
                agent.pump.join(timeout=launch.GRACE_SECONDS)
                if adapter.completion(_events(paths["events"]), prompt, session) is None:
                    return finish(rc or 1, "")
                continue
            tick()
            if time.monotonic() >= deadline:
                finish(1, "")
                raise launch.RoleTimeout("role-run did not finish within %ds" % timeout)
            time.sleep(TICK_SECONDS)
    except BaseException:
        terminal.end_agent()
        raise


# ---- the WebSocket ---------------------------------------------------------------------

def serve(port, workbench_port, host="127.0.0.1", feeds=None):
    """Serve this host's terminals on `ws://127.0.0.1:<port>/<run-id>/<role>`, in a thread of its own, and each
    of `feeds` on `ws://127.0.0.1:<port>/<run-id>/<name>`.

    A connection needs the workbench page's origin and its token, offered as the subprotocol
    `token.<token>` beside `workbench.v1`: in the handshake's own header, never in the URL. It first
    receives whether an agent is under the terminal now and its size, and the terminal's record, then its
    live bytes, and is told again whenever an agent starts or ends or the size changes; what it sends as
    text is typed into the terminal, and a binary frame `{"rows": n}` resizes it. A run with no terminal on
    this host — closed, or the worker restarted — is sent its record and closed, its size unnamed.

    A feed is what the worker hands this socket to say about a run as it changes, which this module knows
    nothing of: `feed(run_id, memo)` returns a message to send as JSON, or None, and how long until it is
    asked again — None to end the watch. It is asked in a thread, for each watcher, with that watcher's own
    `memo`; one that fails tells its watcher why and ends the watch. A feed may not take a role's name.
    Returns once the socket listens; the server ends with this process.
    """
    from websockets.asyncio.server import serve as ws_serve
    from websockets.exceptions import ConnectionClosed
    feeds = dict(feeds or {})
    if set(feeds) & set(P.ROLES):
        raise ValueError("a feed may not take a role's name: %s" % ", ".join(sorted(set(feeds) & set(P.ROLES))))
    ready, failure = threading.Event(), []
    origins = allowed_origins(workbench_port)
    expected = token()

    def check(connection, request):
        parsed = urllib.parse.urlsplit(request.path)
        if request.headers.get("Origin") not in origins:
            return connection.respond(HTTPStatus.FORBIDDEN, "origin not allowed\n")
        offered = [part.strip() for part in (request.headers.get("Sec-WebSocket-Protocol") or "").split(",")]
        if TOKEN_PROTOCOL + expected not in offered:
            return connection.respond(HTTPStatus.FORBIDDEN, "token required\n")
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) != 2 or (parts[1] not in P.ROLES and parts[1] not in feeds) \
                or not re.fullmatch(r"[\w-]+", parts[0]):
            return connection.respond(HTTPStatus.NOT_FOUND, "no such terminal\n")
        return None

    def look(name, run_id, memo):
        """One look of a feed, in a daemon thread of its own: a look is a read with nothing to finish, so one still
        waiting when the worker ends never keeps the process alive — a pooled thread would, until it returned
        (measured: as long as the look took)."""
        loop = asyncio.get_running_loop()
        answer = loop.create_future()

        def settle(how, value):
            if not answer.done():
                how(value)

        def run():
            try:
                found = feeds[name](run_id, memo)
            except BaseException as exc:            # noqa: BLE001 - handed to the watcher's own handler
                loop.call_soon_threadsafe(settle, answer.set_exception, exc)
            else:
                loop.call_soon_threadsafe(settle, answer.set_result, found)
        threading.Thread(target=run, name="feed-%s-%s" % (name, run_id), daemon=True).start()
        return answer

    async def follow(connection, run_id, name):
        memo = {}
        while True:
            try:
                message, wait = await look(name, run_id, memo)
            except Exception as exc:                 # noqa: BLE001 - told to its watcher, and logged here
                print("the %s feed of run %s failed: %r" % (name, run_id, exc), file=sys.stderr, flush=True)
                await connection.send(json.dumps({"error": "%s: %s" % (type(exc).__name__, exc)}))
                return
            if message is not None:
                await connection.send(json.dumps(message))
            if wait is None:
                return
            try:
                # Waiting on the watcher, so one that goes ends its watch at once rather than at the next look;
                # what it sends is ignored.
                await asyncio.wait_for(connection.recv(), wait)
            except asyncio.TimeoutError:
                pass
            except ConnectionClosed:
                return

    async def stream(connection, run_id, role, terminal):
        # The record owns the bytes. A slow viewer holds one bounded read, never a growing output queue
        # and never backpressure on the agent. A confirmed cursor also makes reconnects inexpensive.
        loop, wake = asyncio.get_running_loop(), asyncio.Event()
        closed, pending, expected_cursor = terminal is None, None, None
        path = record_path(run_id, role)

        def changed(ended):
            nonlocal closed
            if ended:
                closed = True
            wake.set()

        def deliver(data):
            loop.call_soon_threadsafe(changed, data is None)

        def state():
            return terminal.state() if terminal is not None else json.dumps({"live": False})

        if terminal is not None:
            terminal.attach(deliver, replay=False)

        async def send():
            nonlocal pending, expected_cursor
            previous = None
            while True:
                wake.clear()
                current = state()
                if current != previous:
                    if previous is None:
                        first = json.loads(current)
                        try:
                            first["replay"] = os.path.getsize(path)
                        except FileNotFoundError:
                            first["replay"] = 0
                        await connection.send(json.dumps(first))
                    else:
                        await connection.send(current)
                    previous = current
                if pending is not None:
                    try:
                        with open(path, "rb") as record:
                            if pending > os.fstat(record.fileno()).st_size:
                                await connection.close(1008, "terminal record changed")
                                return
                            record.seek(pending)
                            data = record.read(STREAM_CHUNK)
                    except FileNotFoundError:
                        if pending:
                            await connection.close(1008, "terminal record changed")
                            return
                        data = b""
                    if data:
                        expected_cursor = pending + len(data)
                        pending = None
                        await connection.send(data)
                    elif closed:
                        await connection.close()
                        return
                await wake.wait()

        async def safely_send():
            try:
                await send()
            except ConnectionClosed:
                pass
            except OSError as exc:
                print("terminal record of run %s could not be read: %r" % (run_id, exc), file=sys.stderr, flush=True)
                await connection.close(1011, "terminal record could not be read")

        sender = asyncio.create_task(safely_send())
        try:
            async for message in connection:
                if isinstance(message, str):
                    if terminal is not None:
                        terminal.type(message.encode("utf-8"))
                    continue
                try:
                    control = json.loads(message.decode("utf-8"))
                    if isinstance(control, dict) and "read" in control:
                        cursor = control["read"]
                        try:
                            length = os.path.getsize(path)
                        except FileNotFoundError:
                            length = 0
                        if (set(control) != {"read"} or type(cursor) is not int or cursor < 0 or cursor > length
                                or pending is not None or (expected_cursor is not None and cursor != expected_cursor)):
                            await connection.close(1008, "invalid terminal cursor")
                            return
                        pending = cursor
                        wake.set()
                    elif terminal is not None:
                        terminal.resize(control["rows"])
                except (ValueError, KeyError, TypeError):
                    await connection.close(1008, "invalid terminal control")
                    return
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)
            if terminal is not None:
                terminal.detach(deliver)

    async def handler(connection):
        parsed = urllib.parse.urlsplit(connection.request.path)
        run_id, role = [part for part in parsed.path.split("/") if part]
        if role in feeds:
            return await follow(connection, run_id, role)
        terminal = get(run_id, role)
        if connection.subprotocol == STREAM_PROTOCOL:
            return await stream(connection, run_id, role, terminal)
        if terminal is None:
            await connection.send(json.dumps({"live": False}))
            try:
                with open(record_path(run_id, role), "rb") as fh:
                    await connection.send(fh.read())
            except FileNotFoundError:
                pass
            return
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()

        def deliver(data):
            loop.call_soon_threadsafe(queue.put_nowait, data)

        backlog = terminal.attach(deliver)
        # Live is whether an agent is under the terminal now: between turns and after a failed step
        # the terminal is the run's, but what is typed into it would reach nobody.
        await connection.send(terminal.state())
        if backlog:
            await connection.send(backlog)

        async def send():
            while True:
                data = await queue.get()
                if data is None:
                    await connection.close()
                    return
                await connection.send(data)

        sender = asyncio.create_task(send())
        try:
            async for message in connection:
                if isinstance(message, str):
                    terminal.type(message.encode("utf-8"))
                    continue
                # A binary frame is a page's Maximize or Restore asking for rows, never keys: the page sends its
                # keys as text.
                try:
                    terminal.resize(json.loads(message.decode("utf-8"))["rows"])
                except (ValueError, KeyError, TypeError):
                    pass
        finally:
            sender.cancel()
            terminal.detach(deliver)

    def main():
        async def run():
            try:
                server = await ws_serve(handler, host, port, process_request=check, max_size=2 ** 20,
                                        # Answer with the page's own subprotocol, never the token beside it.
                                        select_subprotocol=lambda connection, offered:
                                        STREAM_PROTOCOL if STREAM_PROTOCOL in offered else
                                        PROTOCOL if PROTOCOL in offered else None)
            except OSError as exc:
                failure.append(exc)
                ready.set()
                return
            ready.set()
            await server.serve_forever()
        asyncio.run(run())

    threading.Thread(target=main, name="terminal-websocket", daemon=True).start()
    ready.wait()
    if failure:
        raise failure[0]
