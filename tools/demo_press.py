"""Press one of the Workbench's own buttons in a headless browser, as the operator would.

    python tools/demo_press.py <workbench url> <run id | stack | start | page> <button label | task | refused:repo:task | answered:status | markdown | markdown-safety | change:words | change-rows | change-idle | terminal-fit:role | terminal-rows:role | handoff | approval-notes | hints | terminal:role | turn:stage | turn-then:stage:label | file:path | round:stage:path | history | hold:role:label | type-after:role:label:line | layout:WIDTHxHEIGHT | absent:label,...> <what the page should say> [note]

The Windows side of `make demo` (WSL cannot reach Windows' loopback, and Windows reaches the
Workbench's): headless Edge, driven over the DevTools protocol, opens the page, opens the run by its
link, presses the run's button with that label — an answer to its stop, Stop run, Force terminate, or the
start of the worker it is blocked by — or, given `stack` for the run, the one in the stack's popover,
opened from its chips; the page's own confirmation answered yes, and each question it asked printed;
given a note, it types it into the stop's own note first, as an answer's words are, the page hearing it typed —
so a button that then names the note, *Approve with note*, is pressed by that name. Given `start`, it
opens New run and types the task into the page's own form, with the first repository it offers, and
presses Start run; given `refused:<repo>:<task>` for it, it starts the run on that listed repository and
reads the window the page opens once the run is refused: its exit code says whether the window says the
words expected, stays open through the page's reads and a move to another view, and closes on its Close;
given `answered:<status>`, the page's start is answered in the page itself with that HTTP status, or with no
answer at all for `none`, and no write of the page's reaches any server: its exit code says whether the window
then names the words expected and the form's alert says the same kind of thing — refused, or not confirmed.
Given `markdown`, it presses nothing: it opens the run and reads its decision's evidence as the page draws
it, and exits 0 when a table there holds the words expected and no table is left as rows of pipes. Given
`markdown-safety` for the run `page`, it presses nothing either: it has the page's own renderer draw a fixed
Markdown text, hostile parts among it, and exits 0 when every part is drawn as it should be and nothing
outside the renderer's own elements is made, no link leads off the web and nothing is loaded.
Given `change:<words>`, it presses nothing but a file: it opens the run and waits for its change, live, to
list the file expected, then opens that file: it exits 0 when the change comes before the terminals with
nothing pressed to read it, lists that file, and its diff shows the words — and then presses *Copy all changes*,
the clipboard stood in for, until what it copied names that file with those words. Given `change-rows`, the page's
socket for the run's change and its reads of a file's diff are stood in for before the page loads, and three
summaries are sent: it exits 0 when a file opened stays open and is not read again while another file comes,
and is read once more, and only it, when it changes. Given `change-idle`, the same stand-in watches the run's
page: it exits 0 when the page, its run waiting with no role at work, opens no socket for the change. Given
`terminal-fit:<role>`, in a window as narrow as an operator's, what the page sends that role's agent is recorded and
dropped from before it loads, and its terminal read: it exits 0 when its text and scrollbar fit its box, a drag of
the scrollbar's thumb scrolls it back and selects nothing, Maximize fills the window drawn larger and Restore puts it
back, and Ctrl+C on a selection copies it and sends nothing — with nothing selected, a live agent's still. Given
`terminal-rows:<role>`, in a window taller than wide, as a portrait display's, through the worker's own socket: it
exits 0 when Maximize has the agent's terminal take as many rows as fill the window, and Restore puts back its
usual rows. Given `handoff`, the run's status is stood in for from before the page loads — a blocker taking guidance to either role,
with what an agent last answered the operator — and the page's answers caught, none reaching the Workbench: it
exits 0 when the card names the agent that answered and offers the other first, is drawn anew when the other
answers the same words, and each of its four presses — the answer sent to either role, a note guiding either —
sends exactly its action with exactly its words. Given `approval-notes`, the same stands in an approval, first one
whose stop says it takes a note, then one that does not, as a worker from before notes publishes it: it exits 0
when Approve says the note goes with it and sends it at the first, and at the second keeps Approve, sends nothing
while a note is written — saying why at the note — and sends Approve alone once the note is cleared. Given
`hints`, it presses nothing but the stack's chips: it visits New run, Settings and — for a run other than `page`
— that run's page, and exits 0 when every button shown outside a dialog says on hover what it does.
Given `terminal:<role>`, it presses nothing: it opens that role's terminal, if it is
closed, and reads its screen as the page shows it, live from its host. Given `turn:<stage>`, it presses
nothing either: it opens the run's latest turn of that stage in its history and reads what the page shows it
produced, from that turn's record. Given `file:<path>`, it opens that file of the run's change and reads the
lines its diff shows; given `round:<stage>:<path>`, the same file in the change since the review before the run's
latest turn of that stage; given `history`, it reads the run's history: each exits 0 once what it reads holds the
words expected. Given `turn-then:<stage>:<label>`, it opens that turn first, presses the button, and reads the
turn again in the same page once what it produced is said anew: its exit code also says whether it is said
there, not pointed to the decision above. It waits for the page to report
what came of the press — the status line, or the alert, beside the control — and its exit code says
whether the page's words begin as expected; for a terminal, whether it shows them. Given
`hold:<role>:<label>`, it first opens that role's terminal — its record, while the run's worker holds no
terminal for the role — selects its first line and leaves it open past the page's old fifteen-second
retry, then presses the button with that label and waits for the role's next turn to reach the terminal:
its exit code also says whether the terminal was never drawn again — one connection until the turn, the
selection kept, the record not written twice. Given `type-after:<role>:<label>:<line>`, it presses the button
and then types the line, with Enter, into whatever the press left the keyboard in, clicking nothing: its
exit code also says whether the keyboard was in that role's terminal and no other terminal was opened, and
the note is what that terminal's screen must then show. Given `layout:<width>x<height>`, it presses nothing:
it opens the run in a window of that size and reads how the page is laid out — the run's pinned controls
seen whole at the top of the page and with the page scrolled to its history, nothing that takes the keyboard
left under them, each list of runs scrolling inside itself only past five runs — and, for each `list:run`
the expected words name, that the run is in that list; `none` names none. Given `absent:` and labels, it presses nothing
either: its exit code says whether the run's view, once shown, offers none of those buttons. Nothing is
shown on screen. Given `accounting`, it reads a priced run, verifies zero/tiny/unknown/partial and
API-equivalent presentation, disclosure focus across cost refresh, tab USD, and responsive layouts
through 320 pixels and 200% CSS zoom; its cropped screenshot goes only to ignored `tmp/`.
Given `engineer-selection`, it reads a paused run's native configuration and visible facts; the expected
model is `what the page should say` and the expected per-turn hours are `note`. It starts no turn.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

from websockets.sync.client import connect

EDGE = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                    "Microsoft", "Edge", "Application", "msedge.exe")


def wait(probe, seconds, what):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            found = probe()
        except OSError:
            found = None
        if found:
            return found
        time.sleep(0.3)
    raise SystemExit("gave up waiting for %s" % what)


class Page:
    """One page, driven over the DevTools protocol: commands out, their replies in, events skipped."""

    def __init__(self, socket):
        self.socket, self.next = socket, 0

    def call(self, method, **params):
        self.next += 1
        self.socket.send(json.dumps({"id": self.next, "method": method, "params": params}))
        while True:
            reply = json.loads(self.socket.recv())
            if reply.get("id") == self.next:
                if "error" in reply:
                    raise SystemExit("%s failed: %s" % (method, reply["error"]))
                return reply.get("result", {})

    def value(self, expression):
        return self.call("Runtime.evaluate", expression=expression, returnByValue=True)["result"].get("value")


# A run opened as its link in the list opens it: by the URL's fragment.
OPEN = "(id => { location.hash = '#run=' + encodeURIComponent(id); return true; })(%s)"
OPENED = "document.getElementById('run-task').textContent.length > 0"


def button(scope, label, *, accessible=False):
    """The button with that label in `scope`, once it is shown and enabled."""
    name = "b.getAttribute('aria-label')" if accessible else "b.textContent.trim()"
    return ("[...document.querySelectorAll('%s button')].find((b) => %s === %s"
            " && !b.disabled && b.offsetParent !== null)" % (scope, name, json.dumps(label)))


# Whether the run's view shows a button with that label, enabled or not.
SHOWN = ("(label => [...document.querySelectorAll('#run button')].some((b) => b.textContent.trim() === label"
         " && b.offsetParent !== null))(%s)")

# A role's terminal opened, as a click on its summary opens it, and brought into sight, as the operator reads
# it — xterm draws only a terminal on screen — and its screen as the page shows it.
OPEN_TERMINAL = ("(role => { const box = document.getElementById('terminal-' + role);"
                 " if (!box.open) box.querySelector('summary').click(); box.scrollIntoView(); return true; })(%s)")
SCREEN = ("(role => { const rows = document.querySelector('#term-' + role + ' .xterm-rows');"
          " return rows ? rows.innerText : ''; })(%s)")

# A stage's latest turn in the run's history, opened as a click on its summary opens it, and what the page then
# shows it produced, from its record.
LATEST_TURN = ("const turns = document.querySelectorAll("
               "'#timeline details.turn[data-history-detail^=\"turn:' + stage + ':\"]');"
               " const turn = turns[turns.length - 1];")
OPEN_TURN = ("(stage => { " + LATEST_TURN + " if (!turn) return false;"
             " if (!turn.open) turn.querySelector('summary').click(); turn.scrollIntoView(); return true; })(%s)")
TURN_SAID = ("(stage => { " + LATEST_TURN + " const field = turn && turn.querySelector('.produced');"
             " if (!field) return ''; field.querySelectorAll('details.turn-output').forEach((d) => { d.open = true; });"
             " return field.innerText.replace(/\\s+/g, ' '); })(%s)")
# A changed file opened as a click on its row opens it — in the run's change, or in a turn's change since the review
# before it, that change opened first — and the lines its diff then shows.
OPEN_FILE = ("((scope, path) => { const box = typeof scope === 'string' ? document.querySelector(scope) : scope;"
             " const change = box && box.closest('details.change'); if (change) change.open = true;"
             " const file = box && [...box.querySelectorAll('details.file')]"
             ".find((f) => f.dataset.path === path && f.checkVisibility());"
             " if (!file) return false; if (!file.open) file.querySelector('summary').click(); file.scrollIntoView();"
             " return true; })(%s, %s)")
FILE_LINES = ("((scope, path) => { const box = document.querySelector(scope);"
              " const file = box && [...box.querySelectorAll('details.file')]"
              ".find((f) => f.dataset.path === path && f.checkVisibility());"
              " return file ? [...file.querySelectorAll('.diff .ln')].map((l) => l.innerText.replace(/\\s+/g, ' ')"
              ".trim()) : []; })(%s, %s)")
OPEN_ROUND = ("(stage => { " + LATEST_TURN + " if (!turn) return false;"
              " if (!turn.open) turn.querySelector('summary').click();"
              " const change = turn.querySelector('details.round-change'); if (!change) return false;"
              " if (!change.open) change.querySelector('summary').click(); change.scrollIntoView();"
              " if (!turn.id) turn.id = 'pressed-turn'; return '#' + turn.id; })(%s)")
HISTORY_SAID = "document.getElementById('timeline').innerText.replace(/\\s+/g, ' ')"

# Observe the terminal before the page can warm either role. Match the role by its mount.
HOLD_STAND_IN = """(role => {
  const held = window.__held = {role, sockets: 0, term: null, first: null};
  window.WebSocket = class extends window.WebSocket {
    constructor(url, protocols) {
      super(url, protocols);
      if (String(url).endsWith('/' + role)) held.sockets += 1;
    }
  };
  let terminalClass;
  Object.defineProperty(window, 'Terminal', {configurable: true, get: () => terminalClass, set: value => {
    terminalClass = class extends value {
      open(node) {
        if (node.parentElement?.id === 'term-' + role) held.term = this;
        super.open(node);
      }
    };
  }});
})(%s);"""
# Its record in: the page says it is recorded, and a line of it is in the buffer.
HELD_READY = ("(h => { if (!h.term || !document.getElementById('state-' + h.role).textContent.startsWith('recorded'))"
              " return false; const buffer = h.term.buffer.active;"
              " for (let i = 0; i < buffer.length; i++) if (buffer.getLine(i).translateToString(true).trim()) return true;"
              " return false; })(window.__held)")
# The operator reads back: the view at the top, the record's first line selected.
HELD_SELECT = ("(h => { const buffer = h.term.buffer.active; let row = 0;"
               " while (row < buffer.length - 1 && !buffer.getLine(row).translateToString(true).trim()) row += 1;"
               " h.first = buffer.getLine(row).translateToString(true);"
               " h.term.scrollToTop(); h.term.select(0, row, h.first.length); return h.term.getSelection(); })(window.__held)")
HELD_READ = ("(h => { const buffer = h.term.buffer.active; let first = 0;"
             " for (let i = 0; i < buffer.length; i++) if (buffer.getLine(i).translateToString(true) === h.first) first += 1;"
             " return { sockets: h.sockets, row: buffer.baseY + buffer.cursorY, top: buffer.viewportY,"
             " selection: h.term.getSelection(), first: first,"
             " state: document.getElementById('state-' + h.role).textContent }; })(window.__held)")
# Longer than the page's old retry of a recorded terminal, which drew it again from its record every 15 s.
HOLD_SECONDS = 18

# The status line beside a control: in the nearest part of the page around it that has one. What the
# page says of a press is there — `answered: ...`, `stopping`, `terminated`, `done: ...`, `started <run
# id>`, `removed` — or, for a refusal, in the alert beside it: `not accepted: ...`, `refused: ...`.
REGION = ("(b => { let node = b.parentElement; while (node && !node.querySelector('.result[role=status], [role=alert]'))"
          " node = node.parentElement; if (!node.id) node.id = 'pressed-' + Date.now(); return node.id; })(%s)")
SAID = ("(id => [...document.getElementById(id).querySelectorAll('.result[role=status], [role=alert]')]"
        ".map((n) => n.textContent.trim()).find((t) => t && t !== 'sending…' && t !== 'starting…') || '')(%s)")

# After a press that leaves the keyboard in a role's terminal: whether it is there, and whether the other
# role's terminal was left closed.
KEYBOARD_IN = "(role => document.getElementById('term-' + role).contains(document.activeElement))(%s)"
OTHERS_CLOSED = ("(role => [...document.querySelectorAll('details.terminal')]"
                 ".every((box) => box.dataset.role === role || !box.open))(%s)")

# The run's page as it is laid out now: each control of its pinned strip — whether it is whole inside the
# window and nothing lies over it — and how far the page is scrolled.
CONTROLS = ("(() => [...document.querySelectorAll('#run-strip button, #run-strip a.button')]"
            ".filter((b) => b.offsetParent !== null).map((b) => { const r = b.getBoundingClientRect();"
            " const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
            " return { label: b.textContent.trim(), scrolled: Math.round(scrollY),"
            " seen: r.width > 0 && r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth"
            " && (hit === b || b.contains(hit)) }; }))()")
# The page scrolled to its end, then the keyboard given to a control it had scrolled past: how far below the
# pinned strip that control then is — never under it.
FOCUS_BELOW = ("(() => { scrollTo(0, document.documentElement.scrollHeight);"
               " const first = [...document.querySelectorAll('#run .run-head button, #run .run-head a[href],"
               " #agents summary')].find((control) => control.checkVisibility() && !control.disabled);"
               " if (!first) throw new Error('No visible run control to focus'); first.focus();"
               " if (document.activeElement !== first) throw new Error('The run control did not take focus');"
               " return Math.round(first.getBoundingClientRect().top"
               " - document.getElementById('run-strip').getBoundingClientRect().bottom); })()")
# Each list of runs: how many it holds, whether it scrolls inside itself, and which runs it holds.
LISTS = ("(() => Object.fromEntries(['runs-waiting', 'runs-running', 'runs-finished', 'runs-rejected'].map((id) => {"
         " const list = document.getElementById(id); const rows = [...list.querySelectorAll('a.row')];"
         " return [id, { rows: rows.length, scrolls: list.scrollHeight - list.clientHeight > 1,"
         " runs: rows.map((row) => row.dataset.run) }]; })))()")

# The page's window saying a run was refused, while it is open: what it says, its parts in order.
REFUSAL = ("(d => d && d.open ? [...d.querySelectorAll('h2, p, pre')].filter((n) => !n.hidden)"
           ".map((n) => n.textContent.trim()).filter(Boolean).join(' | ') : '')(document.getElementById('refusal'))")

# The page's own confirmation, when it asks one: its question, and its yes.
ASKED = ("(d => d.open ? [document.getElementById('confirm-title').textContent,"
         " document.getElementById('confirm-body').textContent].filter(Boolean).join(' ') : '')"
         "(document.getElementById('confirm'))")
YES = "document.getElementById('confirm-yes').click(); true"


def laid_out(page, run_id, size, said):
    """The run's page at the window size it was opened at: its pinned controls seen whole at the top of the
    run's page and with the page scrolled to its history; nothing that takes the keyboard left under them;
    history collapsed at first, then shown with one sidebar scrollbar at most; and each run
    `said` names, as `list:run`, in that list — `none` names none. Prints what it saw; 0 when all of it holds."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    time.sleep(6)                                   # two of the page's reads of the run and of the list
    wrong = []
    narrow = page.value("innerWidth <= 1000")
    if narrow and not page.value(
            "(() => { const panel = document.getElementById('runs-panel');"
            " const strip = document.getElementById('run-strip').getBoundingClientRect();"
            " return panel.hidden && document.getElementById('runs-toggle').checkVisibility()"
            " && strip.bottom <= innerHeight; })()"):
        wrong.append("the run controls do not fit in the first view with the run list collapsed")
    page.value("document.getElementById('run-strip').scrollIntoView(); true")
    time.sleep(0.5)
    top = page.value(CONTROLS)
    page.value("document.getElementById('history').scrollIntoView(); true")
    time.sleep(0.5)
    scrolled = page.value(CONTROLS)
    for where, controls in (("at the top", top), ("scrolled to the history", scrolled)):
        wrong += ["%s is not seen whole %s" % (control["label"], where) for control in controls if not control["seen"]]
    below = page.value(FOCUS_BELOW)
    if below < 0:
        wrong.append("what took the keyboard is %d px under the pinned controls" % -below)
    page.value("if (document.getElementById('runs-panel').hidden) document.getElementById('runs-toggle').click(); true")
    if page.value("document.getElementById('runs-rejected').closest('details').open"):
        wrong.append("rejected history did not start collapsed")
    page.value("document.querySelectorAll('.run-history:not([open]) > summary').forEach(summary => summary.click()); true")
    lists = page.value(LISTS)
    for name, found in lists.items():
        if found["scrolls"]:
            wrong.append("%s scrolls inside the run list" % name)
    if not any(found["rows"] > 5 for found in lists.values()):
        wrong.append("no list holds enough runs to exercise the full sidebar")
    overflow = page.value("getComputedStyle(document.querySelector('.rail')).overflowY")
    if overflow != "auto":
        wrong.append("unexpected sidebar overflow mode %s" % overflow)
    for placed in filter(None, said.split(",")) if said != "none" else ():
        name, run = placed.split(":", 1)
        if run not in lists.get(name, {}).get("runs", ()):
            wrong.append("run %s is not listed under %s" % (run, name))
    print("laid the page out at %s: its controls %s, seen whole at the top and with the page scrolled %d px; what "
          "took the keyboard is %s px below them; the lists hold %s runs and their sidebar overflow is %s"
          % (size, ", ".join(control["label"] for control in top) or "none, the run being closed",
             max([control["scrolled"] for control in scrolled] or [0]), below,
             ", ".join("%s %d" % (name[len("runs-"):], found["rows"]) for name, found in lists.items()), overflow))
    for text in wrong:
        print("wrong: %s" % text)
    return 1 if wrong else 0


def refused(page, repo, task, said):
    """A run started as the operator starts one, on the listed repository `repo`, which its host refuses: the
    window the page then opens — whether it says `said`, stays open through the page's reads and a move to
    another view, and closes on its own Close. Prints what it saw; 0 when all of it holds."""
    page.value("location.hash = '#new'; true")
    wait(lambda: page.value("!document.getElementById('start-destination').disabled"), 30,
         "the first repository's destination")
    page.value("document.querySelector('#start-source .picker-button').click(); true")
    choice = "[...document.querySelectorAll('#repo-results button')].find(button => button.title === %s)" % json.dumps(repo)
    wait(lambda: page.value(choice + " !== undefined"), 30, "the page offering the repository %s" % repo)
    page.value(choice + ".click(); true")
    page.value("document.getElementById('start-name').value='demo-change';"
               " document.getElementById('start-task').value = %s; true" % json.dumps(task))
    wait(lambda: page.value("document.getElementById('start-landing').textContent.includes(%s)" % json.dumps(said)),
         30, "the host's refusal in the destination preview")
    page.value(ANSWER_STARTS % json.dumps("400"))
    pressed = button("#start", "Start run")
    wait(lambda: page.value(pressed + " !== undefined"), 60, "the 'Start run' button")
    region = page.value(REGION % pressed)
    page.value(pressed + ".click(); true")
    started = wait(lambda: page.value(SAID % json.dumps(region)), 60, "the page's word on the start")
    print("pressed 'Start run' on %s in the Workbench: the page said %r" % (repo, started))
    window = wait(lambda: page.value(REFUSAL), 120, "the page's window saying why the run was refused")
    print("a window opened: %r" % window)
    time.sleep(6)                                   # two of the page's reads of the runs and of the run it opened
    stayed = page.value(REFUSAL) == window
    page.value("location.hash = '#worktrees'; true")
    time.sleep(1)
    moved = page.value(REFUSAL) == window
    page.value("document.getElementById('refusal-close').click(); true")
    shut = not page.value(REFUSAL)
    print("it %s open through the page's reads, %s open once the page moved to Worktrees, and %s on its Close"
          % ("stayed" if stayed else "did NOT stay", "stayed" if moved else "did NOT stay",
             "closed" if shut else "did NOT close"))
    sent = page.value("window.__starts")
    return 0 if started.startswith("refused: ") and said in window and stayed and moved and shut and sent == 0 else 1


# Every write of the page's answered in the page, so none reaches the Workbench: its start with `status` — an
# HTTP status, or none at all for `none` — and any other write refused outright. Its reads still go through.
ANSWER_STARTS = ("(answer => { const real = window.fetch; window.__starts = 0;"
                 " window.fetch = (path, options) => {"
                 " if (!(options && options.method === 'POST')) return real(path, options);"
                 " if (path !== '/api/runs') return Promise.reject(new TypeError('this check sends no other write'));"
                 " window.__starts += 1;"
                 " if (answer === 'none') return Promise.reject(new TypeError('Failed to fetch'));"
                 " return Promise.resolve(new Response(JSON.stringify({ error: 'answered ' + answer + ' by the check' }),"
                 " { status: Number(answer), headers: { 'Content-Type': 'application/json' } })); };"
                 " return true; })(%s)")


def answered(page, status, said):
    """A start the page sends, answered in the page with `status` — or with no answer, for `none` — so nothing is
    started anywhere: whether the window then says `said`, the form's alert says the same kind of thing — a 4xx
    is refused, anything else not confirmed — the page sent the start once, and the window closes on its Close.
    Prints what it saw; 0 when all of it holds."""
    page.value("location.hash = '#new'; true")
    wait(lambda: page.value("!document.getElementById('start-destination').disabled"), 30,
         "an available destination")
    page.value(ANSWER_STARTS % json.dumps(status))
    page.value("document.getElementById('start-name').value='demo-change'; document.getElementById('start-task').value = %s; true" % json.dumps("A start answered " + status))
    pressed = button("#start", "Start run")
    wait(lambda: page.value(pressed + " !== undefined"), 60, "the 'Start run' button")
    region = page.value(REGION % pressed)
    page.value(pressed + ".click(); true")
    window = wait(lambda: page.value(REFUSAL), 30, "the page's window on the start answered %s" % status)
    alert = wait(lambda: page.value(SAID % json.dumps(region)), 10, "the form's word on it")
    sent = page.value("window.__starts")
    page.value("document.getElementById('refusal-close').click(); true")
    shut = not page.value(REFUSAL)
    kind = "refused: " if status.isdigit() and 400 <= int(status) < 500 else "not confirmed: "
    print("the start answered %s in the page, sent %s time(s): the window said %r; the form said %r; the window %s "
          "on its Close" % (status, sent, window, alert, "closed" if shut else "did NOT close"))
    return 0 if said in window and alert.startswith(kind) and sent == 1 and shut else 1


# The decision's evidence as the page draws it: its tables' cells, and whether a Markdown table's rule row is left
# in its text as pipes.
EVIDENCE = ("(() => { const box = document.getElementById('stop-evidence');"
            " if (!box || !box.offsetParent || !box.textContent.trim()) return null;"
            " return { cells: [...box.querySelectorAll('table th, table td')].map((c) => c.textContent.trim()),"
            " strong: box.querySelectorAll('strong').length, pipes: /\\|\\s*:?-{3,}/.test(box.innerText),"
            " text: box.innerText.replace(/\\s+/g, ' ').slice(0, 300) }; })()")


def markdown(page, run_id, said):
    """The run's decision, its evidence drawn as Markdown: 0 when a table there holds `said` and no table is left
    as rows of pipes. Prints what it saw."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    shown = wait(lambda: page.value(EVIDENCE), 60, "the run's decision and its evidence")
    print("the decision's evidence in the Workbench: %d table cells %s, %d bold, %s; it reads %r"
          % (len(shown["cells"]), shown["cells"][:8], shown["strong"],
             "a table left as rows of pipes" if shown["pipes"] else "no table left as pipes", shown["text"]))
    return 0 if any(said in cell for cell in shown["cells"]) and not shown["pipes"] else 1


# Markdown an agent could write, hostile parts among it: raw HTML, a script, an event attribute, a `javascript:`
# link, an image, a path on the agent's host, and what an answer is made of.
SAMPLE = "\n".join([
    "## Heading", "", "| Capability | Verdict |", "|:--|--:|", "| **audio** | `keep` |", "", "- one", "- two", "",
    "> quoted", "", "```js", "let a = 1;", "```", "",
    "See https://example.com/a and [docs](https://example.com/b).", "",
    "[local](C:/path/to/repo/Source/File.h:35) [bad](javascript:alert(1)) ![pic](https://example.com/p.png)", "",
    "<img src=x onerror=alert(1)> <script>alert(1)</script> <b onclick=alert(1)>raw</b>"])
# The page's renderer imported in the page and given SAMPLE: what it made of each part.
SAFETY = ("import('/markdown.js').then((m) => { const box = m.markdown(%s); const all = [...box.querySelectorAll('*')];"
          " return { tags: [...new Set(all.map((n) => n.tagName.toLowerCase()))].sort(),"
          " cells: box.querySelectorAll('table th, table td').length,"
          " aligned: [...box.querySelectorAll('th, td')].map((c) => c.style.textAlign),"
          " links: [...box.querySelectorAll('a')].map((a) => [a.getAttribute('href'), a.target, a.rel]),"
          " local: [...box.querySelectorAll('[title]')].map((n) => [n.textContent, n.title]),"
          " events: all.filter((n) => [...n.attributes].some((x) => /^on/i.test(x.name))).length,"
          " text: box.textContent, line: (l => ({ tags: [...l.querySelectorAll('*')].map((n) => n.tagName.toLowerCase()),"
          " text: l.textContent }))(m.markdownLine(%s, 'first-line')) }; })")
# A summary's one line, drawn inline: its emphasis drawn, its link and raw HTML its words.
LINE = "**gist** with [a link](https://example.com/c) and <b onclick=alert(1)>raw</b>"
# Every element the renderer may make, and no other.
ALLOWED = {"div", "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "table", "thead",
           "tbody", "tr", "th", "td", "strong", "em", "s", "code", "pre", "hr", "br", "a", "span"}


def markdown_safety(page):
    """The page's renderer given SAMPLE: 0 when the table, list, quote, code and links are drawn, the path stays
    words with its target on hover, and nothing outside ALLOWED is made — no image, script or event attribute,
    no link off the web — the raw HTML kept as its words. Prints what it saw."""
    found = page.call("Runtime.evaluate", expression=SAFETY % (json.dumps(SAMPLE), json.dumps(LINE)),
                      awaitPromise=True, returnByValue=True)
    if "exceptionDetails" in found:
        print("the page's renderer could not be used: %s" % found["exceptionDetails"].get("exception", {})
              .get("description", found["exceptionDetails"].get("text")))
        return 1
    seen = found["result"]["value"]
    wrong = []
    if set(seen["tags"]) - ALLOWED:
        wrong.append("it made %s" % sorted(set(seen["tags"]) - ALLOWED))
    for tag in ("table", "ul", "blockquote", "pre", "code", "strong", "h2"):
        if tag not in seen["tags"]:
            wrong.append("no %s" % tag)
    if seen["cells"] != 4 or seen["aligned"] != ["left", "right", "left", "right"]:
        wrong.append("the table is %d cells aligned %s" % (seen["cells"], seen["aligned"]))
    web = [["https://example.com/a", "_blank", "noopener noreferrer"],
           ["https://example.com/b", "_blank", "noopener noreferrer"]]
    if seen["links"] != web:
        wrong.append("its links are %s" % seen["links"])
    if ["local", "C:/path/to/repo/Source/File.h:35"] not in seen["local"]:
        wrong.append("the path is not its words with its target on hover: %s" % seen["local"])
    if seen["events"]:
        wrong.append("%d element(s) carry an event attribute" % seen["events"])
    for words in ("[bad](javascript:alert(1))", "<img src=x onerror=alert(1)>", "<script>alert(1)</script>", "pic"):
        if words not in seen["text"]:
            wrong.append("%r is not kept as its words" % words)
    line = seen["line"]
    if line["tags"] != ["strong"] or line["text"] != "gist with a link and <b onclick=alert(1)>raw</b>":
        wrong.append("a summary's line is %s reading %r" % (line["tags"], line["text"]))
    print("the page's renderer drew the sample as %s; links %s; on hover %s; a summary's line as %s, reading %r"
          % (", ".join(seen["tags"]), seen["links"], seen["local"], line["tags"], line["text"]))
    for text in wrong:
        print("wrong: %s" % text)
    return 1 if wrong else 0


# The run's change as the page shows it: whether it comes before the terminals, whether its read was asked for —
# the button shown — its line, and the paths it lists.
CHANGE = ("(() => { const box = document.getElementById('change'); if (!box || box.hidden) return null;"
          " return { first: Boolean(box.compareDocumentPosition(document.getElementById('agents'))"
          " & Node.DOCUMENT_POSITION_FOLLOWING), button: !document.getElementById('diff-load').hidden,"
          " said: document.getElementById('change-said').innerText,"
          " paths: [...box.querySelectorAll('details.file')].map((f) => f.dataset.path) }; })()")


def change(page, run_id, path, words):
    """The run's change, live: 0 when it comes first on the run's page, lists `path` with nothing pressed to
    read it, and that file's diff, opened, shows `words`. Prints what it saw."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    wait(lambda: page.value("!document.getElementById('change').hidden"), 30, "the change disclosure")
    page.value("document.getElementById('change').open = true; true")
    shown = wait(lambda: (lambda seen: seen if seen and path in seen["paths"] else None)(page.value(CHANGE)), 90,
                 "the run's change to list %s" % path)
    wait(lambda: page.value(OPEN_FILE % (json.dumps("#change"), json.dumps(path))), 30, "the file %s" % path)
    lines = wait(lambda: [line for line in page.value(FILE_LINES % (json.dumps("#change"), json.dumps(path)))
                          if words in line], 60, "the diff of %s to show %r" % (path, words))
    # The whole change copied by its own button, read by the press itself, while the run works.
    page.value(button("#change", "Copy all changes") + ".click(); true")
    copied = wait(lambda: next((text for text in page.value("window.__copied") or [] if path in text and words in text),
                               None), 60, "Copy all changes to copy the patch of %s" % path)
    print("the run's change in the Workbench, %s: %r, listing %s, nothing pressed to read it%s; %s opened: %r; Copy all "
          "changes copied a patch of %d characters naming it"
          % ("first on its page" if shown["first"] else "NOT before its terminals", " ".join(shown["said"].split()),
             shown["paths"], " — yet its button is shown" if shown["button"] else "", path, lines[0], len(copied)))
    return 0 if shown["first"] and not shown["button"] else 1


# Before the page loads: what it puts on the clipboard recorded in place of the clipboard, written whole or as an
# item whose text comes later.
CLIPBOARD_STAND_IN = """(() => {
  const copied = window.__copied = [];
  if (!navigator.clipboard) return;
  navigator.clipboard.writeText = (text) => { copied.push(text); return Promise.resolve(); };
  navigator.clipboard.write = async (items) => {
    for (const item of items) copied.push(await (await item.getType("text/plain")).text());
  };
})();"""

LEGACY_CHANGE_HISTORY = """(() => {
  const real = window.fetch;
  window.fetch = async (path, options) => {
    if (!new URL(String(path), location.href).pathname.endsWith("/history")) return real(path, options);
    const response = await real(path, options);
    const record = await response.json();
    delete record.review;
    return new Response(JSON.stringify(record), {status: response.status, headers: response.headers});
  };
})();"""


# Before the page loads: its socket for a run's change stood in for — the summaries a test sends it in place of the
# worker's — and its reads of a file's diff answered here, each counted by the file it names; nothing else changed.
FEED_STAND_IN = """(() => {
  const Real = window.WebSocket, realFetch = window.fetch;
  const feed = window.__feed = { socket: null, opened: 0, reads: {} };
  window.WebSocket = function (url, protocols) {
    if (!String(url).endsWith("/change")) return new Real(url, protocols);
    feed.opened += 1;
    feed.socket = { readyState: 1, close() { this.readyState = 3; }, send() {} };
    return feed.socket;
  };
  Object.assign(window.WebSocket, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
  feed.say = (message) => feed.socket.onmessage({ data: JSON.stringify(message) });
  window.fetch = (path, options) => {
    const url = new URL(String(path), location.href);
    const file = url.pathname.endsWith("/diff") && url.searchParams.get("file");
    if (!file) return realFetch(path, options);
    feed.reads[file] = (feed.reads[file] || 0) + 1;
    return Promise.resolve(new Response(JSON.stringify({ base: "b", tree: "t", file: { path: file, status: "A" },
      patch: "@@ -0,0 +1 @@\\n+read " + feed.reads[file] + "\\n", whole: true }),
      { status: 200, headers: { "Content-Type": "application/json" } }));
  };
})();"""
# Each row of the run's change, and which are open; and how many times each file's diff was read.
ROWS = ("({ paths: [...document.querySelectorAll('#change details.file')].map((f) => f.dataset.path),"
        " open: [...document.querySelectorAll('#change details.file[open]')].map((f) => f.dataset.path),"
        " reads: window.__feed.reads })")


def summary(*files):
    """A summary as the worker sends one: each file `(path, added, stamp)`."""
    return {"base": "b", "files_total": len(files), "read": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "files": [{"path": path, "old": None, "status": "A", "added": added, "removed": 0, "binary": False,
                       "stamp": stamp} for path, added, stamp in files]}


def change_rows(page, run_id):
    """The run's change, live, as summaries come: 0 when a file opened stays open and is not read again while
    another file comes, and is read once more — it alone — when it changes. Prints what it saw."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    wait(lambda: page.value("Boolean(window.__feed.socket && window.__feed.socket.onmessage)"), 60,
         "the page watching the run's change")

    def say(message, path):
        page.value("window.__feed.say(%s); true" % json.dumps(message))
        return wait(lambda: (lambda rows: rows if path in rows["paths"] else None)(page.value(ROWS)), 30,
                    "the change to list %s" % path)
    say(summary(("a.txt", 1, "1:1")), "a.txt")
    wait(lambda: page.value(OPEN_FILE % (json.dumps("#change"), json.dumps("a.txt"))), 30, "a.txt opened")
    wait(lambda: page.value(FILE_LINES % (json.dumps("#change"), json.dumps("a.txt"))), 30, "a.txt's diff")
    say(summary(("a.txt", 1, "1:1"), ("b.txt", 2, "1:2")), "b.txt")
    time.sleep(2)                                   # time for any read the new summary would start
    came = page.value(ROWS)
    say(summary(("a.txt", 2, "2:3"), ("b.txt", 2, "1:2")), "a.txt")
    wait(lambda: page.value(ROWS)["reads"].get("a.txt") == 2, 30, "a.txt read again once it changed")
    time.sleep(2)
    changed = page.value(ROWS)
    print("the run's change, live: with b.txt come, %s open and a.txt read %d time(s); with a.txt changed, %s open, "
          "reads %s" % (came["open"], came["reads"].get("a.txt", 0), changed["open"], changed["reads"]))
    return 0 if (came["open"] == ["a.txt"] and came["reads"] == {"a.txt": 1}
                 and changed["open"] == ["a.txt"] and changed["reads"] == {"a.txt": 2}) else 1


CHANGE_DISCLOSURE_STAND_IN = FEED_STAND_IN + LEGACY_CHANGE_HISTORY + """(() => {
  const real = window.fetch;
  window.fetch = async (path, options) => {
    const url = new URL(String(path), location.href);
    if (url.pathname.endsWith('/diff') && !url.search) {
      window.__feed.snapshots=(window.__feed.snapshots || 0)+1;
      const files=Array.from({length:181},(_,i)=>({path:'file-'+String(i).padStart(3,'0')+'.txt',status:'A',added:1,removed:0}));
      return new Response(JSON.stringify({base:'b'.repeat(40),tree:'t',against:'tip',files:files,files_total:files.length,
        patch:'@@ -0,0 +1 @@\\n+fixture\\n',total:25,next:25}),{status:200,headers:{'Content-Type':'application/json'}});
    }
    if (/^\\/api\\/runs\\/[^/]+$/.test(url.pathname)) {
      const response = await real(path, options), status = await response.json();
      status.stop = null;
      Object.assign(status.view, {state:'running', role:'engineer', stop:null, worktree:'/path/to/repo'});
      return new Response(JSON.stringify(status), {status:200,headers:{'Content-Type':'application/json'}});
    }
    return real(path, options);
  };
})();"""


def engineer_selection(page, run_id, model, hours):
    """The selected run's native configuration and visible facts agree, with no write or model call."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 30, "the run")
    observed = page.call("Runtime.evaluate", expression="""(async () => {
      const {api}=await import('/api.js');
      const status=await api('/api/runs/'+encodeURIComponent(%s));
      return {configuration:status.configuration,stop:status.stop};
    })()""" % json.dumps(run_id), awaitPromise=True, returnByValue=True)["result"].get("value")
    if not observed or not observed.get("stop"):
        raise SystemExit("the run must remain paused")
    configuration = observed.get("configuration") or {}
    engineer = configuration.get("engineer") or {}
    if engineer.get("model") != model or configuration.get("timeout_seconds") != int(hours) * 3600:
        raise SystemExit("the native run configuration does not match the requested engineer and limit")
    facts = wait(lambda: page.value("Object.fromEntries([...document.querySelectorAll('#run-facts > div')]"
                                   ".map(pair=>[pair.querySelector('dt').textContent,pair.querySelector('dd').textContent]))"),
                 10, "the run facts")
    if (not all(value in facts.get("Engineer", "") for value in
                (engineer.get("launcher") or engineer.get("kind") or engineer.get("brain"), engineer.get("provider"), model)
                if value) or not re.search(r"\b%s\s*(?:hr|hour)" % re.escape(hours), facts.get("Turn limit", ""))):
        raise SystemExit("the visible engineer or turn limit disagrees with the native configuration: %r" % facts)
    print("PASS: paused run shows its effective engineer (%s) and %s-hour per-turn limit; no turn started" % (model, hours))
    return 0


def change_disclosure(page, run_id):
    """A large change stays compact until opened, through live updates and keyboard interaction."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 30, "the run")
    wait(lambda: page.value("Boolean(window.__feed.socket && window.__feed.socket.onmessage)"), 30, "the change feed")
    files = [("file-%03d.txt" % i, 1, "1:1") for i in range(181)]
    page.value("window.__feed.say(%s); true" % json.dumps(summary(*files)))
    if not page.value("document.getElementById('change').tagName==='DETAILS' && !document.getElementById('change').open"):
        raise SystemExit("the large Change block is not collapsed by default")
    if not page.value("document.getElementById('change-count').textContent==='181 files changed' && "
                      "!document.getElementById('diff-files').checkVisibility() && "
                      "document.getElementById('change').getBoundingClientRect().height === "
                      "document.querySelector('#change > summary').getBoundingClientRect().height"):
        raise SystemExit("the collapsed change must show its count and hide its files: %r" % page.value(
            "({count:document.getElementById('change-count').textContent, "
            "outer:document.getElementById('change').getBoundingClientRect().height, "
            "summary:document.querySelector('#change > summary').getBoundingClientRect().height, "
            "files:document.getElementById('diff-files').getBoundingClientRect().height, "
            "visible:document.getElementById('diff-files').checkVisibility()})"))
    page.value("window.__changeSummary=document.querySelector('#change > summary'); window.__changeSummary.focus(); true")
    if not page.value("document.activeElement===window.__changeSummary"):
        raise SystemExit("change summary cannot take keyboard focus: %r" % page.value(
            "({active:document.activeElement.tagName,id:document.activeElement.id,hidden:document.getElementById('change').hidden})"))
    def key(name, code, number):
        page.call("Input.dispatchKeyEvent", type="keyDown", key=name, code=code, windowsVirtualKeyCode=number,
                  nativeVirtualKeyCode=number, text="\r" if name == "Enter" else name)
        page.call("Input.dispatchKeyEvent", type="keyUp", key=name, code=code, windowsVirtualKeyCode=number,
                  nativeVirtualKeyCode=number)
    key("Enter", "Enter", 13)
    wait(lambda: page.value("document.getElementById('change').open"), 5, "Enter to open the change")
    files.append(("file-181.txt", 1, "1:1"))
    page.value("window.__feed.say(%s); true" % json.dumps(summary(*files)))
    if not page.value("document.getElementById('change').open && document.activeElement===window.__changeSummary && "
                      "document.getElementById('change-count').textContent==='182 files changed'"):
        raise SystemExit("a live update lost the disclosure state or focus")
    key(" ", "Space", 32)
    wait(lambda: page.value("!document.getElementById('change').open"), 5, "Space to collapse the change")
    page.value("window.__feed.say(%s); true" % json.dumps(summary(*files)))
    time.sleep(3)
    if not page.value("!document.getElementById('change').open && document.activeElement===window.__changeSummary"):
        raise SystemExit("a status refresh reopened the change or lost focus")
    page.call("Runtime.evaluate", expression="import('/change.js').then(c=>{ c.watchChange(null); c.readOnceFor({id:'disclosure-first'}); })", awaitPromise=True)
    wait(lambda: page.value("document.getElementById('change-count').textContent==='181 files changed'"), 5, "a snapshot read")
    if page.value("document.getElementById('change').open"):
        raise SystemExit("a snapshot read reopened the collapsed change")
    key("Enter", "Enter", 13)
    page.value(button("#change", "Refresh") + ".click(); true")
    wait(lambda: page.value("window.__feed.snapshots===2"), 5, "Refresh to read the next snapshot")
    if not page.value("document.getElementById('change').open"):
        raise SystemExit("Refresh collapsed the open change")
    result = page.call("Runtime.evaluate", expression="""(async () => {
      const change=await import('/change.js'); change.showChangeFor(null);
      return !document.getElementById('change').open && document.getElementById('change-count').textContent==='Files and patch';
    })()""", awaitPromise=True, returnByValue=True)["result"].get("value")
    if not result: raise SystemExit("switching runs retained the prior change state")
    print("PASS: 181-file change collapsed by default; count visible; Enter/Space work; live/snapshot updates preserve state/focus; Refresh stays open; navigation resets it")
    return 0


def change_idle(page, run_id):
    """The run's page while it waits with no role at work: 0 when it opens no socket for the change and offers its
    button to read it. Prints what it saw."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    time.sleep(6)                                   # two of the page's reads of the run
    page.value("const change=document.getElementById('change'); if(change.tagName==='DETAILS') change.open=true; true")
    opened = page.value("window.__feed.opened")
    button = page.value("[...document.querySelectorAll('#change button')].some(b => b.checkVisibility()"
                        " && (b.id === 'diff-load' || ['Read changes', 'Refresh'].includes(b.textContent)))")
    print("the waiting run's page opened %d socket(s) for its change, %s its button to read it"
          % (opened, "and offers" if button else "and does NOT offer"))
    return 0 if opened == 0 and button else 1


# Before the page loads: what it sends a role's terminal — the agent's keys — recorded and dropped, so a check made
# on a live run reaches no agent; and what it copies recorded in place of the clipboard.
TERMINAL_STAND_IN = """(() => {
  const sent = window.__sent = [], copied = window.__copied = [];
  const send = WebSocket.prototype.send;
  WebSocket.prototype.send = function (data) {
    if (typeof data === "string" && /\\/(engineer|architect)$/.test(new URL(this.url).pathname)) {
      sent.push(data); return;
    }
    return send.call(this, data);
  };
  if (navigator.clipboard) navigator.clipboard.writeText = (text) => { copied.push(text); return Promise.resolve(); };
})();"""
# A role's terminal as laid out: its box, the text drawn and the viewport that scrolls it — and its scrollbar's
# width — where it is scrolled to, what is selected, its font, and whether its agent is live.
TERMINAL_LAYOUT = """(role => {
  const details = document.getElementById('terminal-' + role), box = document.getElementById('term-' + role);
  const view = box.querySelector('.xterm-viewport'), screen = box.querySelector('.xterm-screen');
  if (!view || !screen) return null;
  const d = details.getBoundingClientRect(), v = view.getBoundingClientRect(), s = screen.getBoundingClientRect();
  return { window: [innerWidth, innerHeight], details: [d.left, d.top, d.width, d.height].map(Math.round),
    clientWidth: box.clientWidth, scrollWidth: box.scrollWidth, clientHeight: box.clientHeight,
    scrollHeight: box.scrollHeight, screen: [s.left, s.right, s.top, s.bottom].map(Math.round),
    viewport: [v.left, v.right, v.top, v.bottom].map(Math.round), bar: view.offsetWidth - view.clientWidth,
    scrollTop: view.scrollTop, scrollMax: view.scrollHeight - view.clientHeight,
    selected: box.querySelectorAll('.xterm-selection div').length,
    font: parseFloat(getComputedStyle(box.querySelector('.xterm-rows')).fontSize),
    live: /live/.test(document.getElementById('state-' + role).textContent),
    mouse: box.querySelector('.xterm').classList.contains('enable-mouse-events'),
    room: box.clientWidth - parseFloat(getComputedStyle(box).paddingLeft) - parseFloat(getComputedStyle(box).paddingRight) - (view.offsetWidth - view.clientWidth) };
})(%s)"""


def fitted(seen, tall=False):
    """Whether the terminal's text, its scrollbar beside it, lies within its box across — and, maximized, its rows
    within the window's height; in its place the box grows with its rows."""
    across = seen["screen"][1] <= seen["viewport"][1] - seen["bar"] + 1 and seen["scrollWidth"] <= seen["clientWidth"] + 1
    return across and (not tall or seen["screen"][3] <= seen["details"][1] + seen["details"][3] + 1)


# A role's terminal's rows as drawn, and how much of its window its screen fills down.
TERMINAL_ROWS = """(role => {
  const rows = document.querySelector('#term-' + role + ' .xterm-rows');
  const screen = document.querySelector('#term-' + role + ' .xterm-screen');
  if (!rows || !screen) return null;
  const s = screen.getBoundingClientRect();
  return { rows: rows.children.length, top: Math.round(s.top), bottom: Math.round(s.bottom), window: innerHeight };
})(%s)"""

# A Workbench process from before row bounds, serving today's JavaScript from the shared checkout.
LEGACY_TERMINAL_CONFIG = """(() => {
  const get = document.getElementById.bind(document);
  document.getElementById = (id) => {
    const node = get(id);
    if (id === "config" && node) {
      const config = JSON.parse(node.textContent);
      delete config.terminal_size.min_rows;
      delete config.terminal_size.max_rows;
      node.textContent = JSON.stringify(config);
    }
    return node;
  };
})();"""

SETTINGS_POLICY_STAND_IN = """(() => {
  const real = window.fetch;
  window.__policyChanges = null;
  let shown;
  window.fetch = async (path, options = {}) => {
    if (String(path) !== "/api/settings") return real(path, options);
    if (options.method === "POST") {
      window.__policyChanges = JSON.parse(options.body).changes;
      return new Response(JSON.stringify(shown), { status: 200 });
    }
    shown = await (await real(path, options)).json();
    shown.writable = true;
    shown.settings.timeout_seconds = 3600;
    shown.settings.roles.engineer.agent = 'deepseek-engineer';
    delete shown.settings.agents['deepseek-engineer'].provider;
    return new Response(JSON.stringify(shown), { status: 200 });
  };
})();"""


def settings_policy(page):
    """The Settings controls stage a duration and provider; their Apply is captured without writing settings."""
    page.value("location.hash = '#settings'; true")
    wait(lambda: page.value("Boolean(document.getElementById('settings-turn-hours'))"), 30, "Settings controls")
    page.value("""(() => {
      document.querySelector('#settings-role-panel-engineer [aria-label="Edit profile"]').click();
      for (const [id, value] of [['settings-turn-hours', '48'], ['settings-edit-provider-deepseek-engineer', 'deepseek']]) {
        const field = document.getElementById(id);
        field.value = value;
        field.dispatchEvent(new Event('change'));
      }
      document.getElementById('settings-profile-done').click();
      document.getElementById('settings-apply').click();
      return true;
    })()""")
    sent = wait(lambda: page.value("window.__policyChanges"), 30, "Settings Apply")
    expected = {"/timeout_seconds": 172800, "/agents/deepseek-engineer/provider": "deepseek"}
    correct = len(sent) == len(expected) and {change["pointer"]: change.get("value") for change in sent} == expected
    print("Settings Apply captured, no settings written: %s" % sent)
    return 0 if correct else 1


def settings_workspace(page):
    def check(expression, what):
        wait(lambda: page.value(expression), 6, what)

    page.call("Emulation.setDeviceMetricsOverride", width=1440, height=960, deviceScaleFactor=1, mobile=False)
    page.value("location.hash = '#settings-roles-title'; true")
    check("document.activeElement.id === 'settings-roles-title' && "
          "document.querySelector('#settings-jumps [aria-current=location]').hash === '#settings-roles-title' && "
          "document.getElementById('settings-role-picker').checkVisibility() && "
          "document.querySelectorAll('#settings-form button[aria-label^=Revert]').length === 2 && "
          "!document.querySelector('#settings-agent-engineer option[value$=\"-architect\"]') && "
          "Boolean(document.querySelector('#settings-role-panel-engineer .settings-profile-picker [aria-label=\"Add profile\"]'))",
          "two section reverts and an in-context Agent picker with Add")
    check("document.querySelector('#settings-skill-plan [aria-label=\"Add investigate-change to Plan\"]')?.checkVisibility() && "
          "document.getElementById('settings-skill-plan').textContent.includes('Built-in instructions')",
          "active instructions and available skills are visible at the start of each stage")
    check("!document.querySelector('#settings-skills-engineer > .settings-section-head button') && "
          "[...document.querySelectorAll('#settings-skill-plan .skill-available button')]"
          ".map(button => button.textContent.trim()).join(',') === '+ fixture-support,+ investigate-change'",
          "installed skills follow adapter order without team defaults")
    page.value("""(() => {
      const agent = document.getElementById('settings-agent-engineer');
      agent.value = '#browse';
      agent.dispatchEvent(new Event('change'));
    })()""")
    check("document.querySelector('#settings-profiles-dialog [aria-label=\"Restore the profile codex-engineer\"]')?.checkVisibility()",
          "the chooser offers to restore a removed shared profile")
    page.value("document.querySelector('#settings-profiles-dialog [aria-label=\"Restore the profile codex-engineer\"]').click(); true")
    check("document.querySelector('#settings-profiles-dialog [aria-label=\"Edit the profile codex-engineer\"]')?.checkVisibility()",
          "the restored profile is available without changing the selected profile")
    page.value("document.querySelector('#settings-profiles-dialog footer [data-close-settings-dialog]').click(); true")
    page.value("document.querySelector('#settings-jumps a[href=\"#settings-workflow-title\"]').click(); true")
    check("document.activeElement.id === 'settings-workflow-title' && document.getElementById('settings-turn-hours').checkVisibility() && "
          "document.getElementById('settings-flow').value === 'architect-plan' && "
          "document.querySelector('#settings-flow-steps li:last-child').textContent.trim() === 'you approve merge' && "
          "document.querySelector('#settings-rounds').closest('table').rows.length === 3",
          "the workflow section, role-first flow and review table")
    page.value("document.querySelector('[aria-label=\"About rounds after reflection\"]').focus(); true")
    check("document.getElementById('extra-rounds-help').checkVisibility() && "
          "document.getElementById('extra-rounds-help').textContent.includes('reflection instructions once')",
          "keyboard access to the rounds explanation")
    page.value("""(() => {
      const hours = document.getElementById('settings-turn-hours');
      hours.value = '36';
      hours.dispatchEvent(new Event('change'));
      document.querySelector('#settings-skill-plan [aria-label="Add investigate-change to Plan"]').click();
      document.getElementById('settings-revert-roles').click();
    })()""")
    check("document.getElementById('settings-turn-hours').value === '36' && "
          "!document.querySelector('#settings-skills-engineer .skill-tags button')",
          "Revert Roles leaves the Workflow draft intact")
    page.value("""(() => {
      document.querySelector('#settings-skill-plan [aria-label="Add investigate-change to Plan"]').click();
      document.querySelector('#settings-skill-plan [aria-label="Add fixture-support to Plan"]').click();
      document.getElementById('settings-revert-workflow').click();
    })()""")
    check("document.getElementById('settings-turn-hours').value === '1' && "
          "[...document.querySelectorAll('#settings-skill-plan .skill-tags button')].map(tag=>tag.textContent.trim()).join(',') === 'investigate-change ×,fixture-support ×'",
          "Revert Workflow leaves the ordered stage skills intact")
    page.value("""(() => {
      const hours = document.getElementById('settings-turn-hours');
      hours.value = '48';
      hours.dispatchEvent(new Event('change'));
      document.querySelector('#settings-skill-build .skill-name-entry').click();
      document.getElementById('settings-skill-build-name').value = 'remote-build';
      document.querySelector('#settings-skill-build .skill-manual button').click();
      const agent = document.getElementById('settings-agent-engineer').value;
      const model = document.getElementById('settings-model-' + agent);
      model.value = 'fixture-model';
      model.dispatchEvent(new Event('change'));
      document.getElementById('settings-edit-instructions-engineer').click();
    })()""")
    check("document.getElementById('settings-instructions').open && document.getElementById('settings-persona-engineer').checkVisibility()",
          "one instructions editor with the role's saved instructions")
    page.value("""(() => {
      const persona = document.getElementById('settings-persona-engineer');
      window.originalPersona = persona.value;
      persona.value = 'Discard this instruction draft';
      persona.dispatchEvent(new Event('input', {bubbles:true}));
    })()""")
    check("document.getElementById('settings-instructions').getAttribute('closedby') === 'closerequest'",
          "dirty instructions prevent a backdrop dismissal")
    click_backdrop(page)
    check("document.getElementById('settings-instructions').open && "
          "document.getElementById('settings-persona-engineer').value === 'Discard this instruction draft'",
          "a real backdrop click preserves the typed instructions")
    page.value("""(() => {
      document.querySelector('#settings-instructions [data-close-settings-dialog]').click();
      document.getElementById('settings-edit-instructions-engineer').click();
    })()""")
    check("document.getElementById('settings-persona-engineer').value === window.originalPersona",
          "Cancel drops only edits made inside the instructions editor")
    check("document.getElementById('settings-use-persona-file-engineer')?.checkVisibility()",
          "the custom persona can be returned to its file")
    page.value("""(() => {
      document.getElementById('settings-use-persona-file-engineer').click();
      document.getElementById('settings-instructions-done').click();
    })()""")
    check("!document.getElementById('settings-instructions').open", "restoring the persona file saves to the Settings draft")
    page.value("""(() => {
      document.querySelector('#settings-instruction-links-engineer + .settings-instruction-list [aria-label="When Final round applies"]').focus();
    })()""")
    check("document.getElementById('settings-instruction-help-at_limit-engineer')?.checkVisibility() && "
          "document.getElementById('settings-instruction-help-at_limit-engineer').textContent.includes('final budgeted turn')",
          "keyboard help explains when the final-round instructions apply")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    check("!document.getElementById('settings-instruction-help-at_limit-engineer').checkVisibility()",
          "Escape dismisses the prompt timing help")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13, text="\r")
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13)
    check("document.getElementById('settings-instruction-help-at_limit-engineer').checkVisibility()",
          "Enter reopens timing help without moving focus")
    page.value("document.getElementById('settings-edit-at_limit-engineer').click(); true")
    check("document.querySelector('#settings-prompt-at_limit-engineer-panel pre').checkVisibility() && "
          "document.querySelector('#settings-prompt-at_limit-engineer-panel pre').textContent.includes('final budgeted engineer turn') && "
          "document.getElementById('settings-prompt-at_limit-engineer').checkVisibility()",
          "the built-in final-round instructions sit alongside the optional editor")
    page.value("""(() => {
      document.querySelector('#settings-instructions footer [data-close-settings-dialog]').click();
      document.getElementById('settings-edit-after_normal-engineer').click();
    })()""")
    check("document.querySelector('#settings-prompt-after_normal-engineer-panel pre').checkVisibility() && "
          "document.querySelector('#settings-prompt-after_normal-engineer-panel pre').textContent.includes('diagnose why this phase has not converged')",
          "the built-in instructions are visible after normal rounds")
    page.value("""(() => {
      document.querySelector('label[for=settings-prompt-after_normal-engineer-tab]').click();
      document.getElementById('settings-prompt-after_normal-engineer').value = 'x'.repeat(5000);
      document.getElementById('settings-instructions-done').click();
      document.querySelector('label[for=settings-role-choice-architect]').click();
      document.getElementById('settings-apply').click();
    })()""")
    check("document.getElementById('settings-instructions').open && document.activeElement.id === 'settings-prompt-after_normal-engineer' && "
          "document.activeElement.closest('.field').querySelector('.alert').textContent.length > 0",
          "server validation reopens the correct role and instructions tab")
    page.value("""(() => {
      document.getElementById('settings-prompt-after_normal-engineer').value = 'Check the evidence.';
      document.getElementById('settings-instructions-done').click();
      document.getElementById('settings-role-choice-engineer').focus();
    })()""")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="ArrowRight", code="ArrowRight", windowsVirtualKeyCode=39)
    page.call("Input.dispatchKeyEvent", type="keyUp", key="ArrowRight", code="ArrowRight", windowsVirtualKeyCode=39)
    check("document.getElementById('settings-role-choice-architect').checked", "keyboard role switching")
    page.value("document.querySelector('#settings-role-panel-architect [aria-label=\"Edit profile\"]').click(); true")
    check("document.getElementById('settings-profiles-dialog').open && "
          "document.getElementById('settings-profiles-intro').textContent.includes('Codex') && "
          "!document.querySelector('#settings-role-panel-architect input[data-pointer$=\"/launcher\"]') && "
          "[...document.querySelectorAll('#settings-profiles-body input')].map(input=>input.name.split('.').at(-1)).join(',') === 'model,effort'",
          "Codex opens a profile editor with its runtime and both supported fields")
    page.value("document.querySelector('#settings-profiles-dialog footer [data-close-settings-dialog]').click(); true")
    page.value("""(() => {
      const agent = document.getElementById('settings-agent-architect');
      agent.value = '#browse';
      agent.dispatchEvent(new Event('change'));
    })()""")
    check("document.getElementById('settings-profiles-title').textContent === 'Choose a profile' && "
          "document.getElementById('settings-profile-done').hidden && "
          "Boolean(document.querySelector('#settings-profiles-dialog .profile-list'))", "switching uses a separate profile chooser")
    page.value("document.querySelector('#settings-profiles-dialog [aria-label=\"Edit the profile codex-engineer\"]').click(); true")
    check("document.getElementById('settings-agent-architect').value === 'codex-architect' && "
          "document.getElementById('settings-edit-model-codex-engineer').checkVisibility()",
          "an unassigned shared profile can be restored and edited without assigning it")
    page.value("""(() => {
      const model = document.getElementById('settings-edit-model-codex-engineer');
      model.value = 'a-draft-model';
      model.dispatchEvent(new Event('input', {bubbles:true}));
    })()""")
    check("document.getElementById('settings-profiles-dialog').getAttribute('closedby') === 'closerequest'",
          "dirty profile values prevent a backdrop dismissal")
    click_backdrop(page)
    check("document.getElementById('settings-profiles-dialog').open && "
          "document.getElementById('settings-edit-model-codex-engineer').value === 'a-draft-model'",
          "a real backdrop click preserves the typed profile values")
    page.value("""(() => {
      document.getElementById('settings-profile-done').click();
      const agent = document.getElementById('settings-agent-architect');
      agent.value = '#browse';
      agent.dispatchEvent(new Event('change'));
      document.querySelector('#settings-profiles-dialog [aria-label="Edit the profile codex-engineer"]').click();
      document.getElementById('settings-revert-profile').click();
      document.getElementById('settings-profile-done').click();
      const picker = document.getElementById('settings-agent-architect');
      picker.value = '#browse';
      picker.dispatchEvent(new Event('change'));
    })()""")
    page.value("""(() => {
      const engineer = document.getElementById('settings-agent-engineer').value;
      document.querySelector('#settings-profiles-dialog [aria-label="Select ' + engineer + '"]').click();
      return true;
    })()""")
    check("document.getElementById('settings-agent-architect').value === document.getElementById('settings-agent-engineer').value && "
          "document.getElementById('settings-model-' + document.getElementById('settings-agent-architect').value).value === 'fixture-model' && "
          "document.querySelector('#settings-role-panel-architect .settings-shared-profile').checkVisibility() && "
          "document.querySelector('#settings-role-panel-architect .settings-role-access summary').checkVisibility()",
          "sharing an existing profile keeps its staged model")
    page.value("""(() => {
      document.querySelector('#settings-role-panel-architect [aria-label="Add profile"]').click();
      document.getElementById('settings-add-name').value = 'fixture-review';
      const runtime = document.getElementById('settings-add-kind');
      runtime.value = 'pi';
      runtime.dispatchEvent(new Event('change'));
    })()""")
    check("document.getElementById('settings-add-model')?.checkVisibility() && "
          "document.getElementById('settings-add-effort')?.checkVisibility() && "
          "!document.getElementById('settings-add-launcher')?.checkVisibility()",
          "Add profile includes model and effort with advanced settings collapsed")
    page.value("""(() => {
      for (const [option, value] of [['model', 'review-model'], ['effort', 'high']]) {
        document.getElementById('settings-add-' + option).value = value;
      }
      const runtime = document.getElementById('settings-add-kind');
      runtime.value = [...runtime.options].find(option => option.value !== 'pi').value;
      runtime.dispatchEvent(new Event('change'));
      runtime.value = 'pi';
      runtime.dispatchEvent(new Event('change'));
      document.getElementById('settings-profile-done').click();
    })()""")
    check("document.getElementById('settings-agent-architect').value === 'fixture-review' && "
          "document.getElementById('settings-model-fixture-review').value === 'review-model' && "
          "document.getElementById('settings-effort-fixture-review').value === 'high'",
          "switching runtimes and back preserves the new profile's model and effort")
    page.value("""(() => {
      document.querySelector('#settings-role-panel-architect [aria-label="Edit profile"]').click();
    })()""")
    check("document.getElementById('settings-profiles-dialog').open && "
          "document.getElementById('settings-profiles-title').textContent === 'Edit profile' && "
          "document.getElementById('settings-profile-done').textContent === 'Save' && "
          "document.getElementById('settings-profiles-intro').textContent.includes('fixture-review') && "
          "document.getElementById('settings-edit-model-fixture-review').value === 'review-model' && "
          "document.getElementById('settings-edit-effort-fixture-review').value === 'high' && "
          "document.getElementById('settings-edit-provider-fixture-review').checkVisibility() && "
          "document.getElementById('settings-edit-launcher-fixture-review').checkVisibility() && "
          "!document.querySelector('#settings-profiles-dialog .profile-list')", "the Pi editor shows every field of the selected profile")
    page.value("""(() => {
      document.getElementById('settings-edit-model-fixture-review').value = 'review-model-edited';
      document.getElementById('settings-edit-launcher-fixture-review').value = 'pi-local';
      document.getElementById('settings-profile-done').click();
      for (const stage of ['research', 'assess', 'verify']) {
        document.querySelector('#settings-skill-' + stage + ' .skill-available button').click();
      }
    })()""")
    check("document.getElementById('settings-agent-architect').value === 'fixture-review' && "
          "document.getElementById('settings-model-fixture-review').value === 'review-model-edited' && "
          "document.getElementById('settings-launcher-fixture-review')?.value === 'pi-local' && "
          "document.querySelectorAll('#settings-skills-architect .skill-tags .skill-tag').length === 3",
          "the model and launcher edits appear in the role row alongside the selected profile")
    page.value("""(() => {
      const launcher = document.getElementById('settings-launcher-fixture-review');
      launcher.value = 'pi-worker';
      launcher.dispatchEvent(new Event('change'));
    })()""")
    page.call("Emulation.setDeviceMetricsOverride", width=320, height=760, deviceScaleFactor=1, mobile=False)
    page.value("document.getElementById('settings-edit-instructions-architect').click(); true")
    check("document.documentElement.scrollWidth <= innerWidth && "
          "document.getElementById('settings-instructions').getBoundingClientRect().width < innerWidth && "
          "document.getElementById('settings-instructions-done').getBoundingClientRect().bottom <= innerHeight",
          "the large editor and its footer fit at 320 pixels")
    page.value("document.querySelector('#settings-instructions [data-close-settings-dialog]').click(); "
               "document.getElementById('settings-apply').click(); true")
    check("document.getElementById('settings-result').textContent.startsWith('Applied.')", "saving the Settings draft")
    return 0


def terminal_rows(page, run_id, role):
    """`role`'s terminal on the run's page, in a window taller than wide, as a portrait display's: 0 when Maximize has
    the agent's terminal take as many rows as fill the window — its worker's mark of the new size drawn — and Restore
    puts back its usual rows. Prints what it saw."""
    seen = lambda: page.value(TERMINAL_ROWS % json.dumps(role))   # noqa: E731
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    page.value(OPEN_TERMINAL % json.dumps(role))
    rest = wait(lambda: (lambda now: now if now and now["rows"] else None)(seen()), 60, "the %s terminal" % role)
    time.sleep(2)
    page.value(button("#terminal-%s summary" % role, "Maximize") + ".click(); true")
    big = wait(lambda: (lambda now: now if now and now["rows"] > rest["rows"] else None)(seen()), 30,
               "the %s terminal to take more rows" % role)
    time.sleep(1)
    big = seen()
    failures = []
    if big["bottom"] < big["window"] - 60:
        failures.append("maximized, its %d rows end %d px above the window's foot" % (big["rows"],
                                                                                     big["window"] - big["bottom"]))
    page.value(button("#terminal-%s summary" % role, "Restore") + ".click(); true")
    back = wait(lambda: (lambda now: now if now and now["rows"] == rest["rows"] else None)(seen()), 30,
                "the %s terminal to take its usual rows again" % role)
    print("the %s terminal in a %d px tall window: %d rows in its place; maximized, %d rows, its screen down to %d px "
          "of %d; restored, %d rows%s" % (role, rest["window"], rest["rows"], big["rows"], big["bottom"],
                                          big["window"], back["rows"],
                                          "" if not failures else "\nFAILED: " + "\nFAILED: ".join(failures)))
    return 0 if not failures else 1


def terminal_fit(page, run_id, role):
    """`role`'s terminal on the run's page, in a window as narrow as an operator's: 0 when its text and scrollbar
    fit its box; a drag of the thumb up its track scrolls it back, selecting nothing; Maximize fills the window,
    drawn larger and still fitting, and Restore puts it back; Ctrl+C on a selection copies it and sends the agent
    nothing — and, its agent live, Ctrl+C with nothing selected is the agent's still. Prints what it saw."""
    layout = lambda: page.value(TERMINAL_LAYOUT % json.dumps(role))   # noqa: E731
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    page.value(OPEN_TERMINAL % json.dumps(role))
    wait(lambda: (layout() or {}).get("scrollMax", 0) > 0, 90, "the %s terminal to hold more than a screen" % role)
    time.sleep(2)
    page.value("document.getElementById('term-%s').scrollIntoView({ block: 'start' }); true" % role)
    time.sleep(1)
    rest = layout()
    failures = [] if fitted(rest) else ["its text and scrollbar do not fit its box: %s" % rest]
    # The thumb, at the foot of its track with the terminal at its end, dragged halfway up, as a hand drags it.
    page.value("(v => { v.scrollTop = v.scrollHeight; })(document.querySelector('#term-%s .xterm-viewport'))" % role)
    time.sleep(1)
    rest = layout()
    x, top, bottom = rest["viewport"][1] - max(rest["bar"], 2) / 2, rest["viewport"][2], rest["viewport"][3]
    grab, to = bottom - rest["bar"] - 4, (top + bottom) // 2
    page.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=grab)
    page.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=grab, button="left", buttons=1, clickCount=1)
    for step in range(1, 11):
        page.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=grab + (to - grab) * step / 10,
                  button="left", buttons=1)
        time.sleep(0.05)
    page.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=to, button="left", clickCount=1)
    time.sleep(1)
    dragged = layout()
    if not dragged["scrollTop"] < rest["scrollMax"] * 0.8 or dragged["selected"]:
        failures.append("a drag of its thumb scrolled it from %d of %d to %d, %d piece(s) of text selected"
                        % (rest["scrollTop"], rest["scrollMax"], dragged["scrollTop"], dragged["selected"]))
    # Maximize, then Restore.
    page.value(button("#terminal-%s summary" % role, "Maximize") + ".click(); true")
    time.sleep(2)
    big = layout()
    if not (fitted(big, tall=True) and big["details"][2] >= big["window"][0] - 40 and big["details"][3] >= big["window"][1] - 40
            and big["font"] > rest["font"]):
        failures.append("maximized, it is %s at font %s (in its place, %s): %s"
                        % (big["details"][2:], big["font"], rest["font"], big))
    page.value(button("#terminal-%s summary" % role, "Restore") + ".click(); true")
    time.sleep(2)
    back = layout()
    if not (fitted(back) and abs(back["details"][2] - rest["details"][2]) <= 2
            and abs(back["font"] - rest["font"]) <= 0.2):
        failures.append("restored, it is %s at font %s, not %s at %s: %s"
                        % (back["details"][2:], back["font"], rest["details"][2:], rest["font"], back))
    # Text selected down its screen — with Shift where the agent takes the mouse, which then selects all the same;
    # elsewhere Shift would extend a selection rather than start one — then Ctrl+C.
    page.value("document.getElementById('term-%s').scrollIntoView({ block: 'start' }); true" % role)
    time.sleep(1)
    back = layout()
    left, top, right, bottom = back["screen"][0] + 4, back["screen"][2] + 20, back["screen"][1] - 20, back["screen"][3] - 20
    for kind, x, y in (("mousePressed", left, top), ("mouseMoved", (left + right) / 2, (top + bottom) / 2),
                       ("mouseReleased", right, bottom)):
        page.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", buttons=1 if kind != "mouseReleased"
                  else 0, clickCount=1, modifiers=8 if back["mouse"] else 0)
    time.sleep(0.5)
    # Ctrl+C as the page receives it, at the terminal's own input: headless Edge's browser process breaks on a
    # real one now and then, in its own clipboard component — measured from its crash dump, a check that fails
    # before the page is told of the key — so the key goes to the page alone; the selection above is the mouse's.
    # xterm reads a control key's character from its legacy `keyCode`, which a key built here leaves at 0 unless set.
    ctrl_c = ("(t => { t.focus(); t.dispatchEvent(new KeyboardEvent('keydown', { key: 'c', code: 'KeyC', "
              "keyCode: 67, which: 67, ctrlKey: true, bubbles: true, cancelable: true })); return true; })"
              "(document.querySelector('#term-%s .xterm-helper-textarea'))" % role)
    page.value(ctrl_c)
    time.sleep(0.5)
    copied, sent = page.value("window.__copied"), page.value("window.__sent")
    if not (copied and copied[-1].strip()) or "\x03" in sent:
        failures.append("Ctrl+C on a selection copied %r and sent the agent %r" % (copied, sent))
    if back["live"]:
        page.value(ctrl_c)
        time.sleep(0.5)
        if "\x03" not in page.value("window.__sent"):
            failures.append("Ctrl+C with nothing selected did not reach its live agent")
    print("the %s terminal in a %dx%d window: its box %d px, its text %d px and scrollbar %d px within it at font %s; "
          "its thumb dragged from %d to %d of %d; maximized %s at font %s, restored at %s; Ctrl+C on a selection "
          "copied %r, sent the agent %r%s"
          % (role, rest["window"][0], rest["window"][1], rest["clientWidth"], rest["screen"][1] - rest["screen"][0],
             rest["bar"], rest["font"], rest["scrollTop"], dragged["scrollTop"], rest["scrollMax"], big["details"][2:],
             big["font"], back["font"], (copied or [""])[-1][:40], sent,
             "" if not failures else "\nFAILED: " + "\nFAILED: ".join(failures)))
    return 0 if not failures else 1


# Before the page loads: the run's status stood in for — a blocker taking guidance to either role, and what an agent
# last answered the operator — and the page's answers to it caught: each recorded as sent, none reaching the
# Workbench, and the next stop shown after it, so the card is drawn anew.
HANDOFF_STAND_IN = """(() => {
  const real = window.fetch;
  const hand = window.__handoff = { stop: 1, answers: [], reply: { role: "architect", text: "Yes, proceed." } };
  const reply = (body) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  window.fetch = async (path, options) => {
    const at = new URL(String(path), location.href).pathname;
    if (/^\\/api\\/runs\\/[^/]+\\/answer$/.test(at)) {
      const body = JSON.parse(options.body);
      hand.answers.push(body);
      hand.stop += 1;
      return reply({ stop: body.stop, action: body.action });
    }
    const response = await real(path, options);
    if (!/^\\/api\\/runs\\/[^/]+$/.test(at)) return response;
    const status = await response.json();
    const id = "stand-in:" + hand.stop;
    status.unreadable = null;
    status.stop = { id: id, reason: "blocker", phase: "plan", feedback: "The plan bans the engine's own names.",
      hint: "guide with your decision to continue", actions: ["guide", "guide:architect"], since: new Date().toISOString() };
    status.view = Object.assign(status.view, { state: "waiting", stop: { id: id, reason: "blocker", to: "engineer" },
      reply: hand.reply });
    return reply(status);
  };
})();"""
HANDOFF_CARD = """(() => {
  const buttons = (id) => [...document.querySelectorAll('#' + id + ' button')].map((b) => ({ label: b.textContent,
    primary: b.classList.contains('primary'), enabled: !b.disabled }));
  return { stop: window.__handoff.stop, label: document.getElementById('stop-reply-label').textContent,
    reply: buttons('stop-reply-actions'), guide: buttons('stop-actions'), answers: window.__handoff.answers }; })()"""


def handoff(page, run_id):
    """A blocker's guidance and an agent's answer handed on, its run's status and answers stood in for: 0 when the
    card names the agent that answered and offers the other first — drawn anew when the other answers the same
    words — and each of its four presses sends exactly its action with exactly its words. Prints what it saw."""
    card = lambda: page.value(HANDOFF_CARD)   # noqa: E731
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    wait(lambda: card()["reply"], 30, "the agent's answer offered on the stop")
    failures = []
    first = card()
    if not (first["label"].startswith("The architect's") and [b["label"] for b in first["reply"]] ==
            ["Send to the engineer", "Send to the architect"] and first["reply"][0]["primary"]):
        failures.append("the architect's answer offered as %s" % first)
    # The same words, now the engineer's: the card is drawn anew for who said them.
    page.value("window.__handoff.reply = { role: 'engineer', text: 'Yes, proceed.' }; true")
    switched = wait(lambda: (lambda seen: seen if seen["label"].startswith("The engineer's") else None)(card()), 30,
                    "the card to name the engineer, who said the same words")
    if [b["label"] for b in switched["reply"]][:1] != ["Send to the architect"] or not switched["reply"][0]["primary"]:
        failures.append("the engineer's answer offered as %s" % switched)
    presses = [("stop-reply-actions", "Send to the architect", None, {"action": "guide:architect", "text": "Yes, proceed."}),
               ("stop-reply-actions", "Send to the engineer", None, {"action": "guide", "text": "Yes, proceed."}),
               ("stop-actions", "Guide the engineer", "Revise the plan.", {"action": "guide", "text": "Revise the plan."}),
               ("stop-actions", "Guide the architect", "Judge it again.", {"action": "guide:architect",
                                                                            "text": "Judge it again."})]
    for number, (where, label, note, wanted) in enumerate(presses, 1):
        wait(lambda: card()["stop"] == number and any(b["label"] == label and b["enabled"]
                                                       for b in card()["reply" if where == "stop-reply-actions"
                                                                       else "guide"]), 30, "%s, enabled" % label)
        if note is not None:
            page.value("(n => { n.value = %s; n.dispatchEvent(new Event('input')); })(document.getElementById('stop-note'))"
                       % json.dumps(note))
        page.value(button("#" + where, label) + ".click(); true")
        sent = wait(lambda: (lambda answers: answers[number - 1] if len(answers) >= number else None)(
            page.value("window.__handoff.answers")), 30, "what %s sent" % label)
        if sent != dict(wanted, stop="stand-in:%d" % number):
            failures.append("%s sent %s" % (label, sent))
    print("a blocker's card, its run's status stood in for: the architect's answer offered %s; the same words, the "
          "engineer's, offered %s; sent %s%s"
          % ([b["label"] for b in first["reply"]], [b["label"] for b in switched["reply"]],
             page.value("window.__handoff.answers"), "" if not failures else "\nFAILED: " + "\nFAILED: ".join(failures)))
    return 0 if not failures else 1


# An approval stood in for, and the answers to it caught: the first stop says it takes a note, the next — as a worker
# from before notes publishes it — does not.
APPROVAL_STAND_IN = """(() => {
  const real = window.fetch;
  const hand = window.__approval = { stop: 1, answers: [] };
  const reply = (body) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  window.fetch = async (path, options) => {
    const at = new URL(String(path), location.href).pathname;
    if (/^\\/api\\/runs\\/[^/]+\\/answer$/.test(at)) {
      const body = JSON.parse(options.body);
      hand.answers.push(body);
      hand.stop += 1;
      return reply({ stop: body.stop, action: body.action });
    }
    const response = await real(path, options);
    if (!/^\\/api\\/runs\\/[^/]+$/.test(at)) return response;
    const status = await response.json();
    const id = "stand-in:" + hand.stop;
    status.unreadable = null;
    status.stop = Object.assign({ id: id, reason: "approval", phase: "plan", feedback: "PASS: the plan holds.",
      hint: "approve to start implementation, or revise with feedback for a new plan", actions: ["approve", "revise"],
      since: new Date().toISOString() }, hand.stop === 1 ? { noted: true } : {});
    status.view = Object.assign(status.view, { state: "waiting", stop: { id: id, reason: "approval", to: "engineer" },
      reply: null });
    return reply(status);
  };
})();"""
APPROVAL_CARD = """(() => {
  const approve = [...document.querySelectorAll('#stop-actions button')].find((b) => b.textContent.startsWith('Approve'));
  return { stop: window.__approval.stop, shown: document.getElementById('stop-title').textContent.length > 0,
    label: document.getElementById('stop-note-label').textContent, approve: approve ? approve.textContent : null,
    alert: document.getElementById('stop-note-alert').textContent, answers: window.__approval.answers }; })()"""
NOTE_TYPED = ("(n => { n.value = %s; n.dispatchEvent(new Event('input')); return true; })"
              "(document.getElementById('stop-note'))")


def approval_notes(page, run_id):
    """A note at an approval, its run's status and answers stood in for: 0 when a stop that says it takes a note has
    Approve say so and send it, and one that does not — as a worker from before notes publishes it — keeps Approve,
    sends nothing while a note is written, saying why, and sends Approve alone once it is cleared. Prints what it
    saw."""
    card = lambda: page.value(APPROVAL_CARD)   # noqa: E731
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 60, "the run")
    wait(lambda: card()["approve"], 30, "the approval's Approve")
    failures = []
    note = "Keep greeting.txt to one line."
    page.value(NOTE_TYPED % json.dumps(note))
    noted = wait(lambda: (lambda seen: seen if seen["approve"] == "Approve with note" else None)(card()), 10,
                 "Approve to say the note goes with it")
    page.value(button("#stop-actions", "Approve with note") + ".click(); true")
    first = wait(lambda: (lambda answers: answers[0] if answers else None)(card()["answers"]), 30,
                 "what Approve with note sent")
    if first != {"stop": "stand-in:1", "action": "approve", "text": note}:
        failures.append("Approve with note sent %s" % first)
    legacy = wait(lambda: (lambda seen: seen if seen["approve"] and "Revise" in seen["label"]
                           and "Approve" not in seen["label"] else None)(card()), 30,
                  "the next stop, which says nothing of a note, drawn")
    page.value(NOTE_TYPED % json.dumps(note))
    time.sleep(0.5)
    if card()["approve"] != "Approve":
        failures.append("at a stop that takes no note, Approve read %r" % card()["approve"])
    page.value(button("#stop-actions", "Approve") + ".click(); true")
    said = wait(lambda: card()["alert"], 10, "the page to say why the note is not sent")
    time.sleep(1)
    if len(card()["answers"]) != 1:
        failures.append("a note at a stop that takes none was sent: %s" % card()["answers"][1:])
    page.value(NOTE_TYPED % json.dumps(""))
    page.value(button("#stop-actions", "Approve") + ".click(); true")
    second = wait(lambda: (lambda answers: answers[1] if len(answers) > 1 else None)(card()["answers"]), 30,
                  "what Approve sent once the note was cleared")
    if second != {"stop": "stand-in:2", "action": "approve"}:
        failures.append("Approve, the note cleared, sent %s" % second)
    print("an approval's note, its run's status stood in for: where the stop takes one, the label %r and %r sent %s; "
          "where it does not, the label %r, the note refused — %r — and Approve alone sent %s%s"
          % (noted["label"], noted["approve"], first, legacy["label"], said, second,
             "" if not failures else "\nFAILED: " + "\nFAILED: ".join(failures)))
    return 0 if not failures else 1


# Every button shown outside a dialog — a dialog's own say what it asks — that says nothing on hover; and how many
# there are in all.
UNHINTED = ("(() => { const shown = [...document.querySelectorAll('button, a.button')].filter((b) => b.offsetParent"
            " !== null && !b.closest('dialog')); return { shown: shown.length, bare: shown.filter((b) =>"
            " !b.title.trim()).map((b) => b.textContent.trim().replace(/\\s+/g, ' ')) }; })()")


def hints(page, run_id):
    """New run, Settings, the stack's panel and — unless `run_id` is `page` — that run's page: 0 when every button
    shown outside a dialog says on hover what it does. Prints what it saw."""
    views = ["#new", "#settings"] + ([] if run_id == "page" else ["#run=" + urllib.parse.quote(run_id)])
    shown, bare = 0, []
    for view in views:
        page.value("location.hash = %s; true" % json.dumps(view))
        time.sleep(4)                               # the view's reads
        if view == "#new":
            page.value("document.getElementById('stack-button').click(); true")
            time.sleep(1)
        seen = page.value(UNHINTED)
        shown += seen["shown"]
        bare += ["%s %r" % (view, label) for label in seen["bare"]]
        if view == "#new":
            page.value("document.getElementById('stack-button').click(); true")
    print("%d buttons shown across %s: %s" % (shown, ", ".join(views), "each says what it does on hover" if not bare
                                              else "these say nothing: " + "; ".join(bare)))
    return 0 if shown and not bare else 1


def accounting(page, run_id):
    """Read a priced run, exercise the amount formatter and keep disclosure focus through a refresh."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value("document.querySelector('#accounting-summary').textContent.includes('$')"),
         30, "a recorded cost")
    result = page.call("Runtime.evaluate", expression="""(async () => {
      const {money} = await import('/accounting.js');
      const zero = money({usd:0,provenance:'provider_reported'});
      return {zero:zero === new Intl.NumberFormat(undefined,{style:'currency',currency:'USD',
        minimumFractionDigits:2,maximumFractionDigits:6}).format(0),
        tiny:money({usd:1e-9}).includes('<'), unknown:money({usd:null}) === 'Cost unavailable',
        partial:money({usd:.01,provenance:'estimated',partial:true}).includes('partial'),
        equivalent:money({usd:.01,provenance:'estimated',api_equivalent:true}).includes('API-equivalent')};
    })()""", awaitPromise=True, returnByValue=True)["result"].get("value")
    if not result or not all(result.values()):
        raise SystemExit("accounting amount contract failed: %r" % result)
    page.value("document.getElementById('accounting-details').open=true; "
               "window.__accountingSummary=document.querySelector('#accounting-details > summary'); "
               "window.__accountingSummary.focus(); window.__accountingReads=0; "
               "window.__accountingFetch=window.fetch; window.fetch=(...args)=>{ "
               "if(String(args[0]).endsWith('/accounting')) window.__accountingReads++; "
               "return window.__accountingFetch(...args); }; true")
    wait(lambda: page.value("window.__accountingReads > 0"), 20, "the next independent cost read")
    if not page.value("document.getElementById('accounting-details').open && "
                      "document.activeElement===window.__accountingSummary && document.title.includes('$')"):
        raise SystemExit("cost refresh lost disclosure focus or the tab amount")
    page.value("window.__accountingAmount=document.querySelector('#accounting-summary > div:last-child strong').textContent; "
               "window.fetch=(...args)=>String(args[0]).endsWith('/accounting') "
               "? Promise.reject(new TypeError('accounting acceptance outage')) : window.__accountingFetch(...args); true")
    wait(lambda: page.value("document.title.includes('stale')"), 20, "a visibly stale cost after read failure")
    if not page.value("document.querySelector('#accounting-summary > div:last-child strong').textContent === "
                      "window.__accountingAmount && [...document.querySelectorAll('#run-controls button')]"
                      ".some(b=>!b.disabled && b.textContent.includes('Stop'))"):
        raise SystemExit("cost outage lost the prior amount or disabled run controls")
    page.value("window.fetch=window.__accountingFetch; true")
    wait(lambda: page.value("!document.title.includes('stale')"), 20, "cost read recovery")
    layouts = []
    for width, zoom in ((1400, 1), (640, 1), (320, 1), (1400, 2)):
        page.call("Emulation.setDeviceMetricsOverride", width=width, height=1000, deviceScaleFactor=1, mobile=False)
        page.value("document.body.style.zoom=%s" % zoom)
        found = page.value("({page:document.documentElement.scrollWidth, width:innerWidth, "
                           "rows:document.querySelectorAll('#accounting-attempts tr').length})")
        if found["page"] > found["width"] + 1 or not found["rows"]:
            raise SystemExit("accounting overflow or missing iterations: %r" % found)
        layouts.append([width, zoom])
    page.value("document.body.style.zoom=1; document.getElementById('run-accounting').scrollIntoView(); true")
    rectangle = page.value("(() => { const r=document.getElementById('run-accounting').getBoundingClientRect(); "
                           "return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}; })()")
    import base64
    captured = page.call("Page.captureScreenshot", format="png", clip=rectangle, captureBeyondViewport=True)
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "tmp", "accounting-desktop.png"), "wb") as fh:
        fh.write(base64.b64decode(captured["data"]))
    print(json.dumps({"accounting": "PASS", "formatter": result, "outage_recovery": True, "layouts": layouts,
                      "summary": page.value("document.getElementById('accounting-summary').innerText"),
                      "roles": page.value("document.getElementById('accounting-roles').innerText")}))
    return 0


def review_closed(page, run_id, expected):
    """A genuinely closed run's ordinary page exports retained snapshots after worktree cleanup."""
    page.value(OPEN % json.dumps(run_id))
    wait(lambda: page.value(OPENED), 30, "the closed run")
    wait(lambda: page.value("document.querySelectorAll('#review-milestones details[data-run]').length>0"),
         20, "the retained milestone history")
    if page.value("document.querySelector('#change').hidden"):
        raise SystemExit("retained milestones are hidden with the removed worktree on the closed-run page")
    page.value("document.querySelector('#change>summary').click();true")
    page.value("document.querySelector('#review-milestones details[data-run]').open=true;true")
    if not page.value("document.querySelector('#review-milestones .milestone-copy').checkVisibility() && document.querySelector('#change-copy').checkVisibility()"):
        raise SystemExit("historical milestone and total exports are inaccessible")
    if page.value("['diff-load','diff-files','diff-raw'].some(id=>document.getElementById(id).checkVisibility())"):
        raise SystemExit("removed-worktree controls are still visible on the closed-run page")
    page.value("[...document.querySelectorAll('#review-milestones button')].find(b=>b.textContent==='Copy milestone').click();true")
    copied = wait(lambda: next(iter(page.value("window.__copied") or []), None), 20, "the retained milestone export")
    if not copied.startswith("# Review range:") or copied.partition("\n\n")[2] != expected:
        raise SystemExit("closed-run milestone export does not match its retained Git snapshot")
    page.value("window.__copied.length=0;document.querySelector('#change-copy').click();true")
    try:
        wait(lambda: page.value("window.__copied")==[expected], 20, 'the exact net export after worktree removal')
    except SystemExit:
        print(page.value("({button:document.querySelector('#change-copy').textContent,title:document.querySelector('#change-copy').title,"
                         "copied:window.__copied.map(x=>({length:x.length,start:x.slice(0,180)}))})"))
        raise
    print("PASS: a closed DISCARDED run exposes historical milestone copy after actual worktree removal; live-worktree controls stay hidden")
    return 0


def review_components(page):
    """Isolated Git fixture: real xterms, cached DOM and paged milestone exports; no live run is answered."""
    # Parallel headless browsers can lose activation; this scenario exercises a foreground operator page.
    page.call("Emulation.setFocusEmulationEnabled", enabled=True)
    page.call("Page.bringToFront")
    wait(lambda: page.value("document.visibilityState==='visible'"), 10, "the visible review page")
    proof = page.call("Runtime.evaluate", expression="(async()=>await (await import('/cache-probe.js')).run())()",
                      awaitPromise=True, returnByValue=True)
    if proof.get("result", {}).get("value") is not True:
        raise SystemExit("native persistent-cache contracts failed: %r" % proof)
    setup = """(async () => {
      const terminal = await import('/terminals.js');
      const change = await import('/change.js');
      const fixture = await (await fetch('/fixture')).json();
      document.querySelector('#run').hidden = false;
      document.querySelector('#change').hidden = false;
      document.querySelector('#change').open = true;
      document.querySelector('#run-task').textContent = 'Disposable review acceptance';
      window.__reviewCopied = '';
      Object.defineProperty(window, 'ClipboardItem', {value:undefined, configurable:true});
      Object.defineProperty(navigator, 'clipboard', {value:{writeText:async text => {window.__reviewCopied=text}}, configurable:true});
      window.__terminalSockets = [];
      class Socket {
        static OPEN=1;
        constructor(url) {
          this.url=url; this.readyState=1; this.protocol='workbench.v2'; this.sent=[];
          this.offsets=[]; window.__terminalSockets.push(this);
          if(url.endsWith('/change'))return;
          const words=url.split('/').slice(-2).join(' ');
          this.record=new TextEncoder().encode(Array.from({length:1800},(_,i)=>words+' line '+i+'\\r\\n').join('')
            +'TAIL '+words+'\\r\\n');
          if(window.__truncateTerminal && url.endsWith('/engineer'))this.record=new TextEncoder().encode('REPLACED_RECORD\\r\\n');
          setTimeout(()=>{this.onmessage?.({data:JSON.stringify({live:true,replay:this.record.length,size:[160,48]})});
            this.onopen?.()},0);
        }
        send(value) {
          this.sent.push(value);
          if(typeof value==='string')return;
          const request=JSON.parse(new TextDecoder().decode(value));
          if(!Number.isSafeInteger(request.read))return;
          this.offsets.push(request.read);
          if(request.read<this.record.length)setTimeout(()=>{if(this.readyState===1)
            this.onmessage?.({data:this.record.slice(request.read,Math.min(this.record.length,request.read+65536)).buffer})},0);
        }
        close(code=1000){this.readyState=3;this.onclose?.({code});}
      }
      window.WebSocket=Socket;
      window.__reviewFixture=fixture;
      window.__reviewTerminal=terminal;
      window.__warmFocus=document.activeElement;
      const show=id=>{terminal.showTerminals(id,'windows');terminal.updateTerminals({open:true,shown:'engineer',working:'engineer',since:id});};
      window.__reviewShow=show;
      terminal.showTerminals('run-a','windows');
      terminal.updateTerminals({open:true,shown:'architect',working:'architect',since:'review'});
      change.showReviews('run-a',fixture.review,true,{role:'architect',stage:'verify',episode:3,round:1},fixture.turns);
      return true;
    })()"""
    result = page.call("Runtime.evaluate", expression=setup, awaitPromise=True, returnByValue=True)
    if not result.get("result", {}).get("value"):
        raise SystemExit("component setup failed: %r" % result)
    if page.value("[...document.querySelectorAll('#review-milestones details[data-run]')].map(b=>b.dataset.review)") != ['current', 's2', 's1']:
        raise SystemExit('milestone cards must be ordered newest first')
    if not page.value("document.querySelector('[data-review=s2] .milestone-heading strong').textContent.includes('After revision to engineer') && "
                      "document.querySelector('[data-review=s2] .milestone-subtitle').textContent==='Completed stages: engineer build · architect verify' && "
                      "document.querySelector('[data-review=s2] .milestone-iterations').textContent.includes('architect verify · round 2 · episode 2') && "
                      "!document.querySelector('[data-review=s2] .milestone-iterations').textContent.includes('engineer plan')"):
        raise SystemExit('milestone names or role iterations do not match their exact operator interval')
    if not page.value("document.querySelector('[data-review=current] .milestone-heading').textContent.includes('Current step: architect verify · round 1 · episode 3') && "
                      "!document.querySelector('[data-review=current] .milestone-iterations').textContent.includes('architect verify')"):
        raise SystemExit('the current role was mislabelled as completed work')
    if not page.value("document.querySelector('#review-milestones').textContent.includes('Current shows changes since your last action.')"):
        raise SystemExit('the milestone interval hint is missing')
    if not page.value("!document.querySelector('#change-worktree').contains(document.querySelector('#change-copy')) && "
                      "!!(document.querySelector('#change-copy').compareDocumentPosition(document.querySelector('#review-milestones')) & Node.DOCUMENT_POSITION_FOLLOWING)"):
        raise SystemExit('Copy all changes must appear above the milestone cards')
    wait(lambda: page.value("(()=>{const s=window.__terminalSockets.find(s=>s.url.endsWith('/engineer'));"
                            "return !document.querySelector('#terminal-engineer').open && "
                            "s?.offsets.at(-1)===s?.record.length})()"),
         15, "the unopened engineer's xterm-confirmed replay during architect review")
    page.value("window.__firstTerminal=document.querySelector('#term-engineer .xterm');"
               "window.__warmSockets=window.__terminalSockets.length;"
               "window.__reviewTerminal.updateTerminals({open:true,shown:'engineer',working:'engineer',since:'build'});true")
    if not page.value("window.__firstTerminal===document.querySelector('#term-engineer .xterm') && "
                      "window.__terminalSockets.length===window.__warmSockets && "
                      "document.activeElement===window.__warmFocus && "
                      "document.querySelector('#terminal-engineer').open"):
        raise SystemExit("switching from architect to the unopened engineer lost its warm screen or connection")
    wait(lambda: page.value("document.querySelector('#term-engineer .xterm-rows')?.textContent.includes('TAIL run-a engineer')"),
         15, "the warm engineer screen after opening its panel")
    page.value("window.__reviewShow('run-b');true")
    wait(lambda: page.value("document.querySelector('#term-engineer .xterm-rows')?.innerText.includes('TAIL run-b engineer')"),
         15, "the other run's independent terminal")
    page.value("window.__reviewShow('run-a');true")
    wait(lambda: page.value("window.__terminalSockets.filter(s=>s.url.endsWith('/engineer')).length===3 && "
                            "window.__terminalSockets.filter(s=>s.url.endsWith('/engineer'))[2].offsets.length>0"),
         10, "cached terminal reconnect")
    cache = page.value("({same:window.__firstTerminal===document.querySelector('#term-engineer .xterm'),"
                       "cursor:window.__terminalSockets.filter(s=>s.url.endsWith('/engineer'))[2].offsets[0],"
                       "total:window.__terminalSockets.filter(s=>s.url.endsWith('/engineer'))[0].record.length})")
    if not cache["same"] or cache["cursor"] != cache["total"]:
        raise SystemExit("terminal cache lost its screen or confirmed cursor: %r" % cache)
    wait(lambda: page.value("document.querySelector('#review-milestones details[data-review=current]')?.open && "
                            "document.querySelector('#review-milestones details[data-review=current]').innerText.includes('No files differ')"),
         15, "the current interval opening automatically with an initial live sample")
    live = page.call("Runtime.evaluate", expression="""(async()=>{
      const change=await import('/change.js');change.watchChange('run-a','windows');
      const next=await(await fetch('/advance',{method:'POST'})).json();
      window.__livePatch=next.patch;
      window.__terminalSockets.find(s=>s.url.endsWith('/change')).onmessage({data:JSON.stringify(next.summary)});
      return true;
    })()""", awaitPromise=True, returnByValue=True)
    wait(lambda: page.value("document.querySelector('#review-milestones details[data-review=current] details.file[data-path=\"live-revision.txt\"]')!==null"),
         15, "live changes after the latest accepted operator checkpoint")
    page.value("document.querySelector('#review-milestones details[data-review=current] .milestone-copy').click();true")
    wait(lambda: page.value("window.__reviewCopied.endsWith(window.__livePatch)"), 20, "the exact live-interval export")
    if not page.value("!window.__reviewCopied.includes('diff --git a/first-only.txt') && "
                      "!window.__reviewCopied.includes('diff --git a/large.txt')"):
        raise SystemExit("the current interval included work preceding its operator boundary")
    page.call("Page.bringToFront")
    wait(lambda: page.value("document.visibilityState==='visible'"), 10, "the visible stop before final sampling")
    page.call("Runtime.evaluate", expression="""(async()=>{
      window.__wholeLatest=(await(await fetch('/finalize',{method:'POST'})).json()).whole;
      const change=await import('/change.js');
      change.showReviews('run-a',window.__reviewFixture.review,true,'operator-stop',window.__reviewFixture.turns);
      return true;
    })()""", awaitPromise=True, returnByValue=True)
    try:
        wait(lambda: page.value("document.querySelector('#review-milestones details[data-review=current] details.file[data-path=\"finished-revision.txt\"]')!==null"),
             15, "final role edits sampled at the stop without another feed event")
    except SystemExit:
        print(page.value("({visibility:document.visibilityState,changeOpen:document.querySelector('#change').open,"
                         "changeHidden:document.querySelector('#change').hidden,"
                         "groups:[...document.querySelectorAll('#review-milestones details[data-review]')].map(b=>"
                         "({review:b.dataset.review,open:b.open,status:b.querySelector('[role=status]')?.textContent,"
                         "files:[...b.querySelectorAll('details.file')].map(f=>f.dataset.path)}))})"))
        raise
    page.value("document.querySelector('#review-milestones details[data-review=s2]').open=true;true")
    # Native keyboard activation of the new copy control.
    page.call("Page.bringToFront")
    page.value("[...document.querySelector('#review-milestones details[data-review=s2]').querySelectorAll('button')]"
               ".find(b=>b.textContent==='Copy milestone').focus();true")
    wait(lambda: page.value("document.activeElement?.textContent === 'Copy milestone'"), 10, "the copy control's keyboard focus")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13, text="\r")
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13)
    try:
        wait(lambda: page.value("window.__reviewCopied.endsWith(window.__reviewFixture.delta)"), 20, "the complete milestone patch")
    except SystemExit:
        print(page.value("({focus:document.activeElement?.tagName,hasFocus:document.hasFocus(),"
                         "copied:window.__reviewCopied.length,expected:window.__reviewFixture.delta.length,"
                         "buttons:[...document.querySelectorAll('#review-milestones button')].map(b=>({text:b.textContent,title:b.title}))})"))
        raise
    if not page.value("window.__reviewCopied.startsWith('# Review range:') && "
                      "!window.__reviewCopied.includes('diff --git a/first-only.txt')"):
        raise SystemExit("milestone copied earlier work or lost its snapshot labels")
    # Re-select an earlier endpoint: copy the net range, not concatenated interval patches.
    page.value("(()=>{const box=document.querySelector('#review-milestones details[data-review=s2]');"
               "box.querySelector('.milestone-compare').open=true;"
               "const select=box.querySelector('select');select.value='start';select.dispatchEvent(new Event('change'));"
               "window.__reviewCopied='';[...box.querySelectorAll('button')].find(b=>b.textContent==='Copy range').click();return true})()")
    wait(lambda: page.value("window.__reviewCopied.endsWith(window.__reviewFixture.whole)"), 20, "the complete multi-milestone range")
    page.value("window.__reviewCopied='';document.querySelector('#review-milestones details[data-review=s2] .milestone-copy').click();true")
    wait(lambda: page.value("window.__reviewCopied.endsWith(window.__reviewFixture.delta)"), 20,
         'the milestone still using its previous checkpoint after a range comparison')
    if page.value("document.querySelector('#review-milestones details[data-review=s2] details.file[data-path=\"first-only.txt\"]')!==null"):
        raise SystemExit('an optional comparison changed the milestone file list baseline')
    page.call("Runtime.evaluate", expression="(async()=>{const c=await import('/change.js');const f=window.__reviewFixture;"
              "const original=window.fetch;window.__legacyScope=true;window.fetch=async(...args)=>{const r=await original(...args);"
              "if(window.__legacyScope&&String(args[0]).includes('/milestone?')){const d=await r.json();delete d.alignment;delete d.aligned_from;"
              "return Response.json(d,{status:r.status})}return r;};"
              "c.showReviews('run-a',{...f.review,boundaries:[...f.review.boundaries,f.cross]},true,null,f.turns);return true})()",
              awaitPromise=True, returnByValue=True)
    page.value("(()=>{const box=document.querySelector('#review-milestones details[data-review=s3]');box.open=true;"
               "[...box.querySelectorAll('button')].find(b=>b.textContent==='Read changes').click();return true})()")
    wait(lambda: page.value("document.querySelector('[data-review=s3] [role=status]').textContent.includes('not confirmed worktree-only scope')"),
         10, 'refusing a legacy unscoped server response')
    if page.value("document.querySelector('[data-review=s3] details.file')!==null"):
        raise SystemExit('legacy response rendered unconfirmed file changes')
    page.value("window.__reviewCopied='kept-scope-control';document.querySelector('[data-review=s3] .milestone-copy').click();true")
    wait(lambda: page.value("document.querySelector('[data-review=s3] .milestone-copy').textContent==='Copy failed'"),
         10, 'refusing an unconfirmed clipboard export')
    if page.value("window.__reviewCopied") != 'kept-scope-control':
        raise SystemExit('legacy server response replaced the clipboard')
    page.value("window.__legacyScope=false;[...document.querySelector('[data-review=s3]').querySelectorAll('button')]"
               ".find(b=>b.textContent==='Read changes').click();true")
    wait(lambda: page.value("document.querySelector('#review-milestones details[data-review=s3] details.file[data-path=\"own-cross.txt\"]')!==null && "
                           "document.querySelector('#review-milestones details[data-review=s3] details.file[data-path=\"upstream.txt\"]')===null"),
         10, "the milestone change excluding the incoming base update")
    page.value("window.__reviewCopied='';document.querySelector('[data-review=s3] .milestone-copy').click();true")
    wait(lambda: page.value("window.__reviewCopied.endsWith(window.__reviewFixture.cross_patch) && "
                           "window.__reviewCopied.includes('# Incoming base changes excluded')"), 15,
         'the scoped cross-base patch')
    # Existing all-changes copy stays independent of the selected milestone range.
    page.call("Runtime.evaluate", expression="(async()=>{const change=await import('/change.js');change.showChangeFor('run-a');"
              "change.showReviews('run-a',window.__reviewFixture.review,true,'whole-export',window.__reviewFixture.turns);document.querySelector('#change').open=true;return true})()",
              awaitPromise=True, returnByValue=True)
    page.value("window.__reviewCopied='';document.querySelector('#change-copy').click();true")
    try:
        wait(lambda: page.value("window.__reviewCopied===window.__wholeLatest"), 20, "the current-worktree change against its current base")
    except SystemExit:
        print(page.value("({button:document.querySelector('#change-copy').textContent,title:document.querySelector('#change-copy').title,"
                         "copied:window.__reviewCopied.slice(0,180),length:window.__reviewCopied.length,expected:window.__wholeLatest?.length})"))
        raise
    if page.value("window.__reviewCopied.includes('transient.txt')"):
        raise SystemExit('the total export accumulated a file added and removed between checkpoints')
    if page.value("window.__reviewCopied.includes('upstream.txt') || window.__reviewCopied.includes('main-only.txt')"):
        raise SystemExit('the run export included incoming base work or another checkout\'s edits')
    page.call('Runtime.evaluate', expression="""(async()=>{const c=await import('/change.js'),f=window.__reviewFixture;
      c.showReviews('run-a',{...f.review,boundaries:[...f.review.boundaries,f.cross]},false,null,f.turns);
      c.placeChange('first',false);document.querySelector('#change').open=true;
      window.__reviewCopied='';document.querySelector('#change-copy').click();return true;})()""",awaitPromise=True,returnByValue=True)
    wait(lambda: page.value("window.__reviewCopied===window.__reviewFixture.closed_total"),20,
         'the retained final run export excluding its imported base')
    page.call('Runtime.evaluate', expression="""(async()=>{const c=await import('/change.js'),f=window.__reviewFixture;
      c.placeChange('first',true);c.showReviews('run-a',f.review,true,null,f.turns);return true;})()""",
      awaitPromise=True,returnByValue=True)
    page.call("Emulation.setDeviceMetricsOverride", width=320, height=800, deviceScaleFactor=1, mobile=False)
    layout = page.value("({width:innerWidth,scroll:document.documentElement.scrollWidth,"
                        "cards:[...document.querySelectorAll('.milestone-card')].map(box=>({"
                        "left:box.getBoundingClientRect().left,right:box.getBoundingClientRect().right}))})")
    page.call("Emulation.clearDeviceMetricsOverride")
    if layout["scroll"] > layout["width"] or any(box["left"] < 0 or box["right"] > layout["width"] for box in layout["cards"]):
        raise SystemExit('milestone cards overflow the mobile viewport: %r' % layout)
    updated = page.call("Runtime.evaluate", expression="""(async()=>{
      const change=await import('/change.js');
      document.querySelector('#change').open=true;
      const past=document.querySelector('#review-milestones details[data-review=s2]');
      past.querySelector('.milestone-compare').open=true;
      const select=past.querySelector('select');select.focus();
      const fixture=window.__reviewFixture;
      change.showReviews('run-a',{...fixture.review,boundaries:[...fixture.review.boundaries,
        {stop:'s4',basis:'another-base',tree:'new-tree',action:'guide',at:'2026-11-12T12:00:00Z'}]},true,null,fixture.turns);
      const kept=document.querySelector('#review-milestones details[data-review=s2]');
      return {past:kept===past,value:kept.querySelector('select').value,
        current:document.querySelector('#review-milestones details[data-review=current] select').value};
    })()""", awaitPromise=True, returnByValue=True)["result"].get("value")
    if updated != {"past": True, "value": "start", "current": "s4"}:
        raise SystemExit("a new operator boundary reused stale current-range state: %r" % updated)
    page.call("Runtime.evaluate", expression="""(async()=>{
      window.__originalFetch=window.fetch;window.__historyReads=0;
      window.__phase='review-checkpoint';
      window.fetch=async(url,...args)=>{
        if(url==='/api/runs/history-run/history') {
          window.__historyReads++;
          const f=window.__reviewFixture;
          const row={...f.review.boundaries[1]};
          if(window.__phase==='review-checkpoint'){delete row.tree;row.unavailable='capture pending';}
          return Response.json({turns:[],answers:[],review:{initial:f.review.initial,boundaries:[row]}});
        }
        if(url==='/api/runs/history-run') return Response.json({stop:null,timeline:[],lines:[],links:{},
          state:{target:'windows'},view:{state:'running',stage:window.__phase,since:window.__phase,
          host:'windows',goal:'History refresh acceptance',blocked_by:[],draining_by:[],
          role:window.__phase==='build'?'engineer':null}});
        return window.__originalFetch(url,...args);
      };
      const run=await import('/run.js');run.show('history-run');return true;
    })()""", awaitPromise=True, returnByValue=True)
    wait(lambda: page.value("window.__historyReads===1 && document.querySelector('#review-milestones details[data-review=s2]')"
                            "?.dataset.evidence.includes('capture pending')"), 10, "pending capture through the normal run renderer")
    page.call("Runtime.evaluate", expression="(async()=>{window.__phase='build';await(await import('/run.js')).refreshRun();return true})()",
              awaitPromise=True, returnByValue=True)
    wait(lambda: page.value("window.__historyReads===2 && !document.querySelector('#review-milestones details[data-review=s2]')"
                            "?.dataset.evidence.includes('capture pending')"), 10, "checkpoint metadata refreshed when a role starts")
    page.call("Runtime.evaluate", expression="(async()=>{(await import('/run.js')).show(null);"
              "window.fetch=window.__originalFetch;return true})()", awaitPromise=True, returnByValue=True)
    totals = page.value("Object.fromEntries(['engineer','architect'].map(role=>[role,"
                        "window.__terminalSockets.find(s=>s.url.endsWith('/'+role)).record.length]))")
    page.call("Runtime.evaluate", expression="(async()=>await(await import('/terminal-cache.js')).flush())()",
              awaitPromise=True, returnByValue=True)
    page.call("Page.reload")
    wait(lambda: page.value("document.readyState==='complete' && !window.__reviewFixture"),
         15, "the fresh document")
    review_restored(page, setup, totals)
    print("PASS: real xterm A/B/A reuses DOM and confirmed cursor; keyboard milestone copy and earlier-range copy "
          "match immutable Git patches; cross-base refusal, Copy all changes and refresh restoration preserved")
    return setup, totals


def review_restored(page, setup, totals):
    page.call("Emulation.setFocusEmulationEnabled", enabled=True)
    page.call("Page.bringToFront")
    wait(lambda: page.value("document.visibilityState==='visible'"), 10, "the visible restored page")
    result = page.call("Runtime.evaluate", expression=setup, awaitPromise=True, returnByValue=True)
    if not result.get("result", {}).get("value"):
        raise SystemExit("restored component setup failed: %r" % result)
    for role, total in totals.items():
        prefix = "window.__terminalSockets.find(s=>s.url.endsWith('/%s'))" % role
        wait(lambda: page.value(prefix + "?.offsets.length>0"), 15, "the restored %s connection" % role)
        offset = page.value(prefix + ".offsets[0]")
        if offset != total:
            raise SystemExit("refresh/reopen replayed %s instead of resuming its cached screen: %r != %r"
                             % (role, offset, total))
        # xterm may defer DOM painting behind a closed disclosure; the cursor above proves warm parsing.
        page.value("document.querySelector('#terminal-%s').open=true;true" % role)
        try:
            wait(lambda: page.value("document.querySelector('#term-%s .xterm-rows')?.textContent.includes('TAIL run-a %s')"
                                    % (role, role)), 15, "the restored %s screen" % role)
        except SystemExit:
            print(page.value("({visibility:document.visibilityState,role:" + json.dumps(role) + ","
                             "terminal:document.querySelector('#terminal-" + role + "').outerHTML.slice(0,600),"
                             "rows:document.querySelector('#term-" + role + " .xterm-rows')?.textContent.slice(-500)})"))
            raise


def terminal_archive(page, port):
    wait(lambda: page.value("document.querySelector('#archive-progress')?.max>1"), 15, 'the static archive endpoint')
    page.call('Runtime.evaluate', expression="fetch('/fixture/append')", awaitPromise=True)
    wait(lambda: page.value("document.querySelector('#archive-status')?.textContent.includes('Complete')"), 30,
         'the complete terminal archive')
    checked = page.value("(()=>{const t=window.__archiveTerm,b=t.buffer.normal;"
                         "const text=Array.from({length:b.length},(_,i)=>b.getLine(i).translateToString()).join('\\n');"
                         "return {first:text.includes('FIRST_INTERACTION'),last:text.includes('LAST_RECORDED_INTERACTION'),"
                         "after:text.includes('AFTER_SNAPSHOT_MUST_NOT_APPEAR'),other:text.includes('ARCHITECT_ONLY'),"
                         "rows:b.length,readonly:t.options.disableStdin};})()")
    if not (checked['first'] and checked['last'] and checked['rows'] > 5000 and checked['readonly']) or checked['after'] or checked['other']:
        raise SystemExit('archive dropped history, changed role, followed live output or accepted input: %r' % checked)
    if not page.value("window.__archiveSockets.length===2 && window.__archiveSockets[1].reads[0]===window.__archiveInterruptedBytes"):
        raise SystemExit('archive reconnect did not wait for the confirmed parsed cursor')
    page.value("window.__archiveTerm.focus();true")
    page.call('Input.dispatchKeyEvent', type='keyDown', key='x', code='KeyX', text='x')
    page.call('Input.dispatchKeyEvent', type='keyUp', key='x', code='KeyX')
    page.value("window.__archiveTerm.select(0,0,'FIRST_INTERACTION'.length);"
               "document.querySelector('#archive-term .xterm-helper-textarea').dispatchEvent(new KeyboardEvent('keydown',"
               "{key:'c',code:'KeyC',ctrlKey:true,bubbles:true,cancelable:true}));true")
    wait(lambda: page.value("window.__copied?.[0]==='FIRST_INTERACTION'"), 5, 'copying archived terminal text')
    page.call('Runtime.evaluate', expression="(async()=>await(await import('/terminal-cache.js')).flush())()",
              awaitPromise=True, returnByValue=True)
    page.value('window.__archiveReloadMarker=true')
    page.call('Page.reload')
    wait(lambda: page.value("!window.__archiveReloadMarker && document.querySelector('#archive-status')?.textContent.includes('Complete')"), 30,
         'the archive restored after refresh')
    if not page.value("document.querySelector('#archive-status').textContent.includes('restored from cached history')"):
        raise SystemExit('archive refresh did not restore its separate full-history cache: ' +
                         str(page.value("document.querySelector('#archive-status').textContent")))
    if not page.value("(()=>{const b=window.__archiveTerm.buffer.normal;return b.length>5000 && "
                      "Array.from({length:b.length},(_,i)=>b.getLine(i).translateToString()).join('\\n').includes('FIRST_INTERACTION')})()"):
        raise SystemExit('cached full history lost the first interaction')
    isolated = page.call('Runtime.evaluate', expression="""(async()=>{
      const cache=await import('/terminal-cache.js');const q=new URLSearchParams(location.search),id=q.get('terminal-history');
      const isolated=Boolean(cache.read(id,'windows','engineer',true))&&!cache.read(id,'windows','engineer');
      (await import('/terminals.js')).showTerminals(id,'windows');
      document.querySelector('#terminal-history').hidden=true;document.querySelector('#run').hidden=false;
      const link=document.querySelector('#history-architect');link.scrollIntoView({block:'center'});
      const r=link.getBoundingClientRect();return {isolated,url:link.href,target:link.target,rel:link.rel,x:r.x+r.width/2,y:r.y+r.height/2};
    })()""", awaitPromise=True, returnByValue=True)['result'].get('value')
    if not isolated['isolated'] or isolated['target'] != '_blank' or 'noopener' not in isolated['rel']:
        raise SystemExit('archive overwrote the live cache or its link does not open an isolated window')
    for kind in ('mouseMoved', 'mousePressed', 'mouseReleased'):
        page.call('Input.dispatchMouseEvent', type=kind, x=isolated['x'], y=isolated['y'], button='left',
                  buttons=1 if kind == 'mousePressed' else 0, clickCount=1)
    if page.value("document.querySelector('#terminal-architect').open"):
        raise SystemExit('the history link also opened the live terminal')
    def new_window():
        targets=json.load(urllib.request.urlopen('http://127.0.0.1:%s/json/list' % port))
        return next((tab['webSocketDebuggerUrl'] for tab in targets if tab.get('url') == isolated['url']), None)
    target=wait(new_window, 10, 'the separate architect history window')
    with connect(target, max_size=None) as connection:
        other=Page(connection);other.call('Page.bringToFront')
        wait(lambda: other.value("document.querySelector('#archive-status')?.textContent.includes('Complete')"), 15,
             'the architect history')
        wait(lambda: other.value("document.querySelector('#archive-term .xterm-rows')?.textContent.includes('ARCHITECT_ONLY')"), 10,
             'the architect recording in its own terminal')
    cleared=page.call('Runtime.evaluate', expression="""(async()=>{const c=await import('/terminal-cache.js');
      const id=new URLSearchParams(location.search).get('terminal-history');await c.close(id);
      return !c.read(id,'windows','engineer',true)&&!c.read(id,'windows','architect',true);})()""",
      awaitPromise=True, returnByValue=True)['result'].get('value')
    if not cleared: raise SystemExit('run closure retained archive cache entries')
    print('PASS: full terminal from the first interaction, >5000 rows, clear-scrollback preservation, static cutoff and cached refresh')
    return 0


def archive_budget(page, mode):
    wait(lambda: page.value("/Complete|History unavailable:/.test(document.querySelector('#archive-status')?.textContent)"),
         90, 'the archive rendering budget result for ' + mode)
    result = page.value("""(()=>{const t=window.__archiveTerm,b=t.buffer.normal,lines=t._core._bufferService.buffers.normal.lines;
      let cells=0;for(let i=0;i<lines.length;i++)cells+=lines.get(i)._data.byteLength;
      return {status:document.querySelector('#archive-status').textContent,rows:b.length,capacity:t.options.scrollback,
        first:b.getLine(0).translateToString().includes('FIRST_INTERACTION'),cellBytes:cells,
        writes:window.__archiveWrites||0,trims:window.__archiveTrims||0,
        parsed:document.querySelector('#archive-progress').value,end:document.querySelector('#archive-progress').max};})()""")
    if result['capacity'] > 262144 or result['rows'] > 262144 + 200 or result['trims']:
        raise SystemExit('archive exceeded its rendering budget or discarded history: %r' % result)
    if mode == 'large':
        if result['writes'] or result['parsed'] or 'recording limit' not in result['status']:
            raise SystemExit('oversized recording was not refused before parsing: %r' % result)
    elif not result['first']:
        raise SystemExit('archive lost its beginning: %r' % result)
    if mode == 'short' and not (result['parsed'] < result['end'] and 'row limit' in result['status']):
        raise SystemExit('short-line overflow was not refused explicitly: %r' % result)
    if mode == 'long' and (result['parsed'] != result['end'] or result['rows'] < 50000):
        raise SystemExit('long-line recording did not render completely: %r' % result)
    print('PASS: measured archive budget ' + mode + ' ' + json.dumps(result))
    return 0


def observe_terminal_archive(page):
    wait(lambda: page.value("document.querySelector('#archive-status')?.textContent.includes('Complete')"), 120,
         'the full recorded terminal')
    snapshot=page.value("({rows:window.__archiveTerm.buffer.normal.length,"
                        "parsed:document.querySelector('#archive-progress').value,"
                        "endpoint:document.querySelector('#archive-progress').max,"
                        "readonly:window.__archiveTerm.options.disableStdin,"
                        "cache_error:window.__archiveCacheError,"
                        "status:document.querySelector('#archive-status').textContent})")
    if not snapshot['readonly'] or snapshot['parsed']!=snapshot['endpoint']:
        raise SystemExit('the role recording is not complete: %r' % snapshot)
    snapshot['cache']=page.call('Runtime.evaluate',expression="""(async()=>{const c=await import('/terminal-cache.js'),q=new URLSearchParams(location.search);
      const row=c.read(q.get('terminal-history'),q.get('host'),q.get('role'),true);
      return row?{bytes:row.bytes,encoding:row.encoding,cursor:row.cursor}:null;})()""",awaitPromise=True,returnByValue=True)['result'].get('value')
    if not snapshot['cache']: raise SystemExit('full history was not cached: %r' % snapshot)
    import base64
    captured=page.call('Page.captureScreenshot',format='png',captureBeyondViewport=False)
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), 'tmp', 'terminal-history-desktop.png'),'wb') as stream:
        stream.write(base64.b64decode(captured['data']))
    page.call('Emulation.setDeviceMetricsOverride',width=640,height=900,deviceScaleFactor=1,mobile=False)
    if page.value('document.documentElement.scrollWidth>innerWidth'):
        raise SystemExit('the archive overflows a narrow window')
    page.call('Emulation.clearDeviceMetricsOverride')
    page.value('window.__archiveReloadMarker=true')
    page.call('Page.reload')
    wait(lambda: page.value("!window.__archiveReloadMarker && document.querySelector('#archive-status')?.textContent.includes('Complete')"),120,
         'the cached full recording after refresh')
    snapshot['refresh_status']=page.value("document.querySelector('#archive-status').textContent")
    if 'restored from cached history' not in snapshot['refresh_status']:
        raise SystemExit('the full history cache was not restored: %r' % snapshot)
    print(json.dumps(snapshot))
    return 0


def revise_labels(page, run_id, swapped=False):
    """Click visible labels with native pointer events; inspect real accepted Temporal answers."""
    page.call("Emulation.setFocusEmulationEnabled", enabled=True)
    page.call("Page.bringToFront")
    page.value("location.hash='#run='+" + json.dumps(run_id))
    wait(lambda: page.value("!document.querySelector('#stop').hidden && "
                            "[...document.querySelectorAll('#stop-actions button')].some(b=>b.textContent==='Revise (engineer)')"),
         15, 'the final gate revision buttons')

    def status():
        return page.call("Runtime.evaluate", expression="(async()=>{const {api}=await import('/api.js');"
                         "return await api('/api/runs/'+%s)})()" % json.dumps(run_id),
                         awaitPromise=True, returnByValue=True)['result'].get('value')

    for role in ('engineer', 'architect'):
        before = status()['stop']['id']
        label = 'Revise (%s)' % role
        page.value("document.querySelector('#stop-note').value=%s;true" % json.dumps('Revision for ' + role))
        if swapped:
            page.value("document.querySelectorAll('#stop-actions button').forEach(b=>{"
                       "if(b.textContent==='Revise (engineer)')b.textContent='Revise (architect)';"
                       "else if(b.textContent==='Revise (architect)')b.textContent='Revise (engineer)';});true")
        point = page.value("(()=>{const b=[...document.querySelectorAll('#stop-actions button')].find(b=>b.textContent===%s);"
                           "b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;"
                           "return {x,y,enabled:!b.disabled,hit:document.elementFromPoint(x,y)?.closest('button')===b};})()"
                           % json.dumps(label))
        if not point['enabled'] or not point['hit']:
            raise SystemExit('%s is not an unobstructed enabled button' % label)
        for kind in ('mouseMoved', 'mousePressed', 'mouseReleased'):
            page.call('Input.dispatchMouseEvent', type=kind, x=point['x'], y=point['y'], button='left',
                      buttons=1 if kind == 'mousePressed' else 0, clickCount=1)

        def returned():
            record = status()
            stop = record.get('stop')
            return stop and stop['reason'] == 'final' and stop['id'] != before

        wait(returned, 30, 'the completed %s revision' % role)
        recorded = page.call("Runtime.evaluate", expression="(async()=>{const {api}=await import('/api.js');"
                             "return (await api('/api/runs/'+%s+'/history')).answers.at(-1)})()" % json.dumps(run_id),
                             awaitPromise=True, returnByValue=True)['result'].get('value')
        if recorded.get('action') != 'revise' or recorded.get('role') != role:
            raise SystemExit('%s sent the revision to %s' % (label, recorded.get('role')))
        if recorded.get('text') != 'Revision for ' + role:
            raise SystemExit('%s changed the operator note' % label)
        page.call('Runtime.evaluate', expression="(async()=>await(await import('/run.js')).refreshRun())()",
                  awaitPromise=True, returnByValue=True)
        print('PASS: native click on %s recorded revise -> %s' % (label, role))
    return 0


def task_disclosure(page, run_id):
    page.call("Emulation.setFocusEmulationEnabled", enabled=True)
    page.call("Page.bringToFront")
    page.value("location.hash='#run='+" + json.dumps(run_id))
    wait(lambda: page.value("document.querySelector('#run-task-toggle')?.textContent==='Show full task' && "
                            "!document.querySelector('#run-task-toggle').hidden"), 10, 'the collapsed task control')
    def clipped():
        return page.value("(()=>{const p=document.querySelector('#run-task-text');"
                          "return p.scrollHeight>p.clientHeight && p.clientHeight<=8*parseFloat(getComputedStyle(p).lineHeight)+1})()")
    if not clipped():
        raise SystemExit('the initial task preview exceeds eight lines or is not clipped')
    control = page.value("(()=>{const p=document.querySelector('#run-task-text');p.style.webkitLineClamp='unset';"
                         "const full=p.clientHeight>8*parseFloat(getComputedStyle(p).lineHeight)+1;"
                         "p.style.removeProperty('-webkit-line-clamp');return full})()")
    if not control or not clipped():
        raise SystemExit('the preview height check did not reject an unclamped task')
    page.call("Runtime.evaluate", expression="""(async()=>{
      const {api}=await import('/api.js');
      window.__taskExpected=(await api('/api/runs/'+%s)).view.goal;
      document.querySelector('#run-task-toggle').focus();return true;
    })()""" % json.dumps(run_id), awaitPromise=True, returnByValue=True)
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13, text="\r")
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13)
    wait(lambda: page.value("document.querySelector('#run-task-toggle').getAttribute('aria-expanded')==='true'"),
         5, 'keyboard expansion of the task')
    page.call("Runtime.evaluate", expression="""(async()=>{
      window.__taskFetch=window.fetch;
      window.fetch=async(url,...args)=>{
        const response=await window.__taskFetch(url,...args);
        if(url==='/api/runs/'+%s){const body=await response.json();
          body.configuration={...body.configuration,timeout_seconds:12345};return Response.json(body);}
        return response;
      };
      await(await import('/run.js')).refreshRun();return true;
    })()""" % json.dumps(run_id), awaitPromise=True, returnByValue=True)
    if not page.value("document.querySelector('#run-task-toggle').textContent==='Show less' && "
                      "document.querySelector('#run-task-text').textContent===window.__taskExpected && "
                      "document.querySelector('#run-task-text').clientHeight>=document.querySelector('#run-task-text').scrollHeight-1 && "
                      "document.activeElement===document.querySelector('#run-task-toggle')"):
        raise SystemExit('polling lost the full task, expansion state or keyboard focus')
    page.value("document.querySelector('#run-task-toggle').click();true")
    if not clipped():
        raise SystemExit('the full task could not be collapsed again')
    page.call("Runtime.evaluate", expression="(async()=>{const r=await import('/run.js');r.show(null);r.show(%s);return true})()"
              % json.dumps(run_id), awaitPromise=True, returnByValue=True)
    wait(lambda: page.value("document.querySelector('#run-task-toggle')?.getAttribute('aria-expanded')==='false'"),
         10, 'the collapsed task after navigation')
    page.call("Runtime.evaluate", expression="""(async()=>{
      window.fetch=async(url,...args)=>{
        const response=await window.__taskFetch(url,...args);
        if(url==='/api/runs/'+%s){const body=await response.json();body.view.goal='Short task.';return Response.json(body);}
        return response;
      };
      await(await import('/run.js')).refreshRun();return true;
    })()""" % json.dumps(run_id), awaitPromise=True, returnByValue=True)
    wait(lambda: page.value("document.querySelector('#run-task-toggle')?.hidden && "
                            "document.querySelector('#run-task-text').textContent==='Short task.'"),
         5, 'a short task without an unnecessary toggle')
    page.call("Runtime.evaluate", expression="(async()=>{window.fetch=window.__taskFetch;"
              "await(await import('/run.js')).refreshRun();return true})()", awaitPromise=True, returnByValue=True)
    wait(lambda: page.value("!document.querySelector('#run-task-toggle').hidden"), 5, 'the original long task')
    page.call("Emulation.setDeviceMetricsOverride", width=320, height=800, deviceScaleFactor=1, mobile=False)
    wait(clipped, 5, 'the eight-line mobile preview')
    page.call("Emulation.clearDeviceMetricsOverride")
    print('PASS: eight-line task preview, exact full text, keyboard expansion, polling and collapse; mobile and navigation preserved')


def instruction_skills(page, run_id, port):
    page.call("Emulation.setFocusEmulationEnabled", enabled=True)
    def choose(button, field, stage, add=True):
        page.value("document.querySelector(%s).click()" % json.dumps(button))
        wait(lambda: page.value("document.querySelector('#instruction-skills').open && "
                                "document.querySelectorAll('#instruction-skills-options input').length===2"), 15, 'both skill origins')
        page.value("(()=>{const s=document.querySelector('#instruction-skills-stage');s.value=%s;s.dispatchEvent(new Event('change'));"
                   "document.querySelectorAll('#instruction-skills-options input').forEach(x=>{x.checked=true;x.dispatchEvent(new Event('change'));});"
                   "return true;})()" % json.dumps(stage))
        if not add:
            return
        page.value("document.querySelector('#instruction-skills-add').click();true")
        text = page.value("document.querySelector(%s).value" % json.dumps(field))
        if '/fixture/global/review-method/SKILL.md' not in text or '/fixture/repo/repo-checks/SKILL.md' not in text:
            raise SystemExit('multiple exact skill references did not reach the operator field')

    page.value("location.hash='#new'")
    wait(lambda: page.value("!document.querySelector('#view-new').hidden"), 10, 'new-run form')
    page.value("document.querySelector('#start-task').value='Keep this original task';"
               "document.querySelector('#start-repo').click();document.querySelector('#repo-enter-path').click()")
    wait(lambda: page.value("document.activeElement.id==='start-path'"), 5, 'the manual repository path')
    page.call("Input.insertText", text="/fixture/repository")
    choose('#start-skills', '#start-task', 'This request')
    if not page.value("document.querySelector('#start-task').value.startsWith('Keep this original task')"):
        raise SystemExit('skill insertion replaced the original task')
    page.value("location.hash='#run='+" + json.dumps(run_id))
    wait(lambda: page.value("!document.querySelector('#merge-options').hidden"), 15, 'final note controls')

    def stop_id(tab):
        return tab.call("Runtime.evaluate", expression="(async()=>{const {api}=await import('/api.js');"
                        "return (await api('/api/runs/'+%s)).stop?.id})()" % json.dumps(run_id),
                        awaitPromise=True, returnByValue=True)["result"].get("value")
    original = stop_id(page)
    choose('#stop-skills', '#stop-note', 'architect:verify', add=False)
    target = page.call("Target.createTarget", url=page.value("location.origin") + '/#run=' + urllib.parse.quote(run_id))["targetId"]
    try:
        socket_url = wait(lambda: next((row["webSocketDebuggerUrl"] for row in json.load(urllib.request.urlopen(
            "http://127.0.0.1:%s/json/list" % port)) if row.get("id") == target), None), 10, 'the second operator tab')
        with connect(socket_url, max_size=None) as connection:
            other = Page(connection)
            other.call("Emulation.setFocusEmulationEnabled", enabled=True)
            wait(lambda: other.value("document.querySelector('#stop-title')?.textContent==='Ready to merge'"),
                 15, 'the same stop in the second tab')
            other.value("document.querySelector('#stop-note').value='Advance this fixture from another tab';"
                        "document.querySelector('#stop-note').dispatchEvent(new Event('input'));"
                        "[...document.querySelectorAll('#stop-actions button')].find(x=>x.textContent==='Revise (architect)').click();true")
            wait(lambda: stop_id(other) not in (None, original), 30, 'a new stop accepted through the second tab')
        page.call("Runtime.evaluate", expression="(async()=>{await(await import('/run.js')).refreshRun();return true})()",
                  awaitPromise=True, returnByValue=True)
        refused = page.value("(()=>{const input=document.querySelector('#stop-note');input.value='New stop draft';"
                             "input.dispatchEvent(new Event('input'));document.querySelector('#instruction-skills-add').click();"
                             "return input.value==='New stop draft' && document.querySelector('#instruction-skills-status').textContent.includes('request changed')})()")
        if not refused:
            raise SystemExit('a stale picker inserted skills into another stop')
        page.value("document.querySelector('#instruction-skills-cancel').click();true")
    finally:
        page.call("Target.closeTarget", targetId=target)

    page.value("document.querySelector('#stop-note').value='Keep this operator note';"
               "document.querySelector('#stop-note').dispatchEvent(new Event('input'))")
    choose('#stop-skills', '#stop-note', 'architect:verify')
    page.value("[...document.querySelectorAll('#stop-actions button')].find(x=>x.textContent==='Revise (architect)').click()")
    wait(lambda: page.value("!document.querySelector('#stop').hidden && document.querySelector('#stop-note').value==='' && "
                            "document.querySelector('#stop-title').textContent==='Ready to merge'"), 30, 'revision with both selected skills')


MERGE_NAVIGATION_STAND_IN = """(() => {
  const real = window.fetch;
  const releases = window.__landingReleases = [];
  window.fetch = (path, options) => {
    if (!String(path).startsWith('/api/runs/') || !String(path).endsWith('/landing')) return real(path, options);
    return new Promise(resolve => releases.push(current => resolve(current ? real(path, options) : {
      ok: true, json: async () => ({choices: [{branch: 'obsolete', remote: null}], identity_ready: false})
    })));
  };
})();"""


def merge_navigation(page, run_id):
    def away():
        page.value("document.getElementById('nav-settings').click()")
        wait(lambda: page.value("!document.getElementById('view-settings').hidden"), 5, "Settings")

    def reopen(count):
        page.value(OPEN % json.dumps(run_id))
        wait(lambda: page.value("window.__landingReleases.length === %d" % count), 8,
             "fresh destination discovery after reopening the run" if count > 1 else "initial destination discovery")

    def release(index, current=False):
        page.call("Runtime.evaluate", expression="""(async () => {
          window.__landingReleases[%d](%s);
          await new Promise(resolve => setTimeout(resolve, 0));
        })()""" % (index, str(current).lower()), awaitPromise=True)

    reopen(1)
    page.value("""(() => {
      const message = document.getElementById('merge-work-message');
      message.value = 'Draft kept across Settings';
      message.dispatchEvent(new Event('input'));
    })()""")
    away()
    release(0)
    reopen(2)
    away()
    reopen(3)
    release(1)
    if not page.value("document.getElementById('merge-destination-reading').checkVisibility()"):
        raise SystemExit("an obsolete response dismissed the reopened gate's progress")
    release(2, current=True)
    wait(lambda: page.value("document.getElementById('merge-destination').options.length > 1 && "
                            "document.getElementById('merge-destination-reading').hidden"), 15,
         "destinations from the reopened final gate")
    if not page.value("""(() => {
      const select = document.getElementById('merge-destination');
      return select.options.length > 1 && [...select.options].every(option => !option.textContent.includes('obsolete'));
    })()"""):
        raise SystemExit('an obsolete response replaced the reopened gate’s destinations')
    if not page.value("document.getElementById('merge-work-message').value==='Draft kept across Settings' && "
                      "document.getElementById('merge-message-preview').textContent==='Merge Draft kept across Settings'"):
        raise SystemExit('the reopened final gate lost its message draft')


WORKBENCH_HOME_STAND_IN = """(() => {
  const real = window.fetch;
  const now = new Date().toISOString();
  const merged = {run_id: 'trim-cache-a0000000', short_name: 'trim-cache', repo: 'services/cache',
    state: 'closed', status: 'MERGED', closed: now, blocked_by: []};
  const rejected = {...merged, run_id: 'refresh-ui-b0000000', short_name: 'refresh-ui', status: 'REJECTED'};
  const refused = {...merged, run_id: 'read-input-e0000000', short_name: 'read-input', status: 'REFUSED'};
  const stopped = {...merged, run_id: 'check-path-f0000000', short_name: 'check-path', status: 'STOPPED'};
  const waiting = {...merged, run_id: 'ready-c0000000', short_name: 'review-cache', state: 'waiting',
    status: 'READY_FOR_HUMAN', stop: {reason: 'final'}};
  const running = {...merged, run_id: 'working-d0000000', short_name: 'trace-retry', state: 'running',
    status: 'RUNNING', role: 'engineer', stage: 'build', since: now};
  window.__home = { runs: [merged, rejected, refused, stopped], available: true, healthy: true, waiting, running,
    stackRequests: 0 };
  window.fetch = (path, options) => {
    if (path === '/api/settings' && __home.holdSettings) {
      return new Promise(resolve => { __home.releaseSettings = ok => resolve(ok
        ? Response.json({settings: {roles: {}, agents: {}, timeout_seconds: 3600}, shared: {}, overrides: {},
          revision: 'fixture', roles: {}, kinds: [], phases: [], writable: true, max_review_prompt_bytes: 4096})
        : Response.json({error: 'fixture read failed'}, {status: 503})); });
    }
    if (path === '/api/flows' && __home.holdFlows) {
      return new Promise(resolve => { __home.releaseFlows = () => resolve(Response.json({flows: []})); });
    }
    if (path === '/api/runs') return Promise.resolve(__home.available
      ? Response.json({runs: __home.runs, cursor: __home.cursor ?? null}) : Response.json({error: 'reader unavailable'}, {status: 503}));
    if (path === '/api/runs?cursor=older') return Promise.resolve(Response.json({runs: __home.older, cursor: null}));
    if (path === '/api/health') return Promise.resolve(Response.json({components: ['temporal', 'wsl', 'windows']
      .map(name => ({name, state: !__home.healthy && name === 'wsl' ? 'down' : 'up', managed: true, startable: true,
        pid: name === 'windows' ? 123 : null, detail: name === 'windows' ? 'polls target:windows:fixture' : ''}))}));
    if (path === '/api/stack') {
      __home.stackRequests++;
      return Promise.resolve(Response.json({error: 'fixture does not change the stack'}, {status: 409}));
    }
    return real(path, options);
  };
})();"""


def workbench_home(page):
    page.call("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=1, mobile=False)

    def idle():
        return page.value("document.getElementById('resting-state').dataset.state === 'idle'")

    def runs(change):
        reply = page.call("Runtime.evaluate", expression="(async () => { %s; await (await import('/rail.js')).refreshRuns(); })()" % change,
                          awaitPromise=True)
        if "exceptionDetails" in reply:
            raise SystemExit(reply["result"].get("description", "run fixture refresh failed"))

    def centered_chevron(button):
        return page.value("""(() => {
          const control = document.getElementById(%s);
          const box = control.getBoundingClientRect();
          const arrow = control.querySelector('.rail-arrow').getBoundingClientRect();
          return box.height >= innerHeight - document.getElementById('top').offsetHeight - 1 &&
            Math.abs(arrow.y + arrow.height / 2 - box.y - box.height / 2) < 2;
        })()""" % json.dumps(button))

    wait(lambda: idle() and page.value("document.querySelector('#stack-chips .chip[data-state=up]') !== null"),
         10, "the healthy resting view")
    wait(lambda: page.value("!document.getElementById('runs-panel').hidden && "
                            "document.getElementById('runs-finished').closest('details').open"),
         5, "the spacious window opening the run list and recent history")
    if not centered_chevron("runs-close"):
        raise SystemExit("the collapse arrow should be centered on the full-height sidebar edge")
    runs("""
      __home.original = __home.runs;
      const { waiting, running, original } = __home;
      __home.runs = [waiting, running, {...running, run_id: 'other', repo: 'tools/cache'},
        {...running, run_id: 'again'}, {...waiting, run_id: 'prompt', agent_prompt: {kind: 'permission'}},
        {run_id: 'unreadable', state: 'running', blocked_by: ['wsl']}, ...original,
        {...original[0], run_id: 'plain-one', repo: 'cache', repo_path: '/first/cache'},
        {...original[0], run_id: 'plain-two', repo: 'cache', repo_path: '/second/cache'},
        {...original[1], run_id: 'other-rejected', repo: 'tools/cache'}];
    """)
    groups = page.value("""Object.fromEntries(['waiting', 'running', 'finished', 'rejected'].map(state => {
      const list = document.getElementById('runs-' + state);
      return [state, [...list.children].map(group => [
        group.querySelector('h4')?.textContent ?? null,
        [...group.querySelectorAll('.row')].map(row => row.dataset.run)])];
    }))""")
    if groups != {
        "waiting": [["services/cache", ["ready-c0000000", "prompt"]]],
        "running": [["services/cache", ["working-d0000000", "again"]], ["tools/cache", ["other"]],
                    ["Repository unavailable", ["unreadable"]]],
        "finished": [["services/cache", ["trim-cache-a0000000", "read-input-e0000000", "check-path-f0000000"]],
                     ["cache", ["plain-one"]], ["cache", ["plain-two"]]],
        "rejected": [["services/cache", ["refresh-ui-b0000000"]], ["tools/cache", ["other-rejected"]]],
    }:
        raise SystemExit("each lifecycle section must group its own runs by full repository ID and path")
    if not page.value("document.getElementById('runs-finished').textContent.includes('/first/cache') && "
                      "document.getElementById('runs-finished').textContent.includes('/second/cache')"):
        raise SystemExit("groups with the same repository name must show which paths they refer to")
    page.value("document.querySelector('[data-run=again]').focus()")
    runs("__home.runs = __home.runs.map(run => run.run_id === 'again' ? {...run, state: 'waiting', stop: __home.waiting.stop} : run)")
    if page.value("document.activeElement?.dataset.run") != "again":
        raise SystemExit("a regrouped run must keep keyboard focus when it moves to another lifecycle section")
    runs("__home.runs = __home.original")
    runs("__home.original = __home.runs; __home.runs = [...__home.runs, "
         "...Array.from({length: 7}, (_, i) => ({...__home.runs[0], run_id: 'recent-' + i}))]")
    if not page.value("""(() => {
      const rows = [...document.querySelectorAll('#runs-finished .row')];
      const rail = document.querySelector('.rail').getBoundingClientRect();
      return rows.length === 10 && rows.at(-1).getBoundingClientRect().bottom <= rail.bottom;
    })()"""):
        raise SystemExit("a spacious sidebar should fit ten recent runs")
    runs("__home.runs = __home.original")
    page.value("document.getElementById('runs-close').click(); true")
    page.value("document.getElementById('stack-button').click()")
    if not page.value("""(() => {
      const rows = [...document.querySelectorAll('#stack-parts .part')];
      const windows = rows[2];
      const labels = [...windows.querySelectorAll('button')];
      return document.getElementById('stack-panel-status')?.textContent === 'All components up'
        && rows.every(row => row.querySelector('.state')?.textContent === 'Running')
        && labels[0]?.textContent === 'Restart' && labels[0].getAttribute('aria-label') === 'Restart Windows worker'
        && labels[1]?.textContent === 'Stop' && labels[1].getAttribute('aria-label') === 'Stop Windows worker'
        && labels[1].classList.contains('quiet') && getComputedStyle(labels[1]).borderColor === 'rgba(0, 0, 0, 0)'
        && windows.querySelector('.detail')?.textContent.includes('PID 123 · polls target:windows:fixture')
        && document.querySelector('#stack-all [aria-label="Restart all components"]')?.textContent === 'Restart all';
    })()"""):
        raise SystemExit("the Stack panel lost its health, details, short labels or full accessible names")
    page.value(button("#stack-panel", "Restart Windows worker", accessible=True) + ".focus()")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13, text="\r")
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13)
    wait(lambda: page.value("document.getElementById('confirm').open && document.activeElement.id === 'confirm-no' && "
                            "document.getElementById('confirm-title').textContent === 'Restart the Windows worker?'"),
         5, "the existing Restart confirmation")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    wait(lambda: page.value("document.activeElement.id === 'stack-button' && __home.stackRequests === 0"),
         5, "focus returning from the canceled confirmation")
    if not page.value("document.getElementById('empty-counts').textContent === '3 closed runs · 1 rejected' && "
                      "document.querySelectorAll('.run-history[open]').length === 1"):
        raise SystemExit("the resting view omitted its history or expanded rejected runs")
    if not page.value("""(() => {
      const navigation = [...document.querySelectorAll('.top-nav a')].map(link => link.id);
      const action = document.querySelector('.top-actions > #nav-new');
      const opener = document.querySelector('.layout > #runs-toggle');
      return document.getElementById('runs-panel').hidden &&
        opener && opener.getAttribute('aria-expanded') === 'false' &&
        opener.getBoundingClientRect().height >= innerHeight - document.getElementById('top').offsetHeight - 1 &&
        opener.getBoundingClientRect().right <= document.getElementById('main').getBoundingClientRect().left &&
        navigation.join(',') === 'nav-runs,nav-worktrees,nav-settings' &&
        action && action.getBoundingClientRect().left > document.getElementById('stack-button').getBoundingClientRect().right;
    })()"""):
        raise SystemExit("the desktop starts with a left-edge run list opener and New run in the right-hand action group")
    page.value("document.getElementById('runs-toggle').click(); true")
    if not page.value("""(() => {
      const panel = document.getElementById('runs-panel');
      return !panel.hidden && document.getElementById('runs-toggle').getAttribute('aria-expanded') === 'true' &&
        panel.getBoundingClientRect().right <= document.getElementById('main').getBoundingClientRect().left &&
        !document.getElementById('runs-toggle').checkVisibility() &&
        document.activeElement.id === 'runs-list-title';
    })()"""):
        raise SystemExit("the run list did not open to the left, replace the opener, and take focus")
    page.value("document.getElementById('runs-close').click(); true")
    if not page.value("document.getElementById('runs-panel').hidden && document.activeElement.id === 'runs-toggle'"):
        raise SystemExit("collapsing the run list did not restore focus to the left-edge opener")
    page.value("document.getElementById('runs-toggle').click(); true")
    if not page.value("document.querySelector('#runs-finished .row-task').textContent === 'trim-cache' && "
                      "!document.querySelector('#runs-finished .row').textContent.includes('a0000000')"):
        raise SystemExit("the task row exposed a technical ID or obscured its name")
    if not page.value("""(() => {
      const rejected = document.getElementById('runs-rejected').closest('details');
      rejected.open = true;
      const swatch = document.body.appendChild(document.createElement('span'));
      const matches = (id, token) => {
        swatch.style.color = `var(--${token})`;
        const status = document.querySelector(`[data-run="${id}"] .row-what`);
        return getComputedStyle(status).color === getComputedStyle(swatch).color;
      };
      const valid = matches('trim-cache-a0000000', 'pass') && matches('refresh-ui-b0000000', 'bad')
        && matches('read-input-e0000000', 'bad') && matches('check-path-f0000000', 'quiet');
      swatch.remove();
      rejected.open = false;
      return valid;
    })()"""):
        raise SystemExit("historical status colors do not distinguish outcomes and routine stops")

    runs("__home.runs = [__home.running, __home.waiting, ...__home.runs]")
    if not page.value("document.getElementById('empty-action').hash === '#run=ready-c0000000' && "
                      "document.querySelectorAll('.run-history[open]').length === 1"):
        raise SystemExit("the home action skipped the waiting run or closed expanded history")
    page.value("location.hash = '#worktrees'; true")
    wait(lambda: page.value("!document.querySelector('#view-worktrees').hidden && !document.querySelector('#runs-panel').hidden && "
                            "document.querySelector('#nav-runs-count').hidden"),
         5, "Repositories keeping the global run rail open")
    if not page.value("""(() => {
      const pane = document.getElementById('worktrees-form').getBoundingClientRect();
      const heading = document.getElementById('worktrees-title');
      const main = document.getElementById('main').getBoundingClientRect();
      return Math.abs(pane.x + pane.width / 2 - main.x - main.width / 2) < 2 &&
        document.activeElement === heading && getComputedStyle(heading).outlineStyle === 'none';
    })()"""):
        raise SystemExit("the repository controls should be centered and the focused static heading should have no control ring")
    page.value("__home.holdSettings = true; location.hash = '#settings'; true")
    wait(lambda: page.value("Boolean(__home.releaseSettings) && !document.getElementById('runs-panel').hidden && "
                            "document.getElementById('settings-reading').checkVisibility() && "
                            "document.getElementById('view-settings').getAttribute('aria-busy') === 'true' && "
                            "document.getElementById('settings-form').hidden"),
         5, "Settings showing progress while its first read is pending")
    page.value("__home.releaseSettings(false); true")
    wait(lambda: page.value("document.getElementById('settings-reading').hidden && "
                            "document.getElementById('settings-notice').checkVisibility() && "
                            "document.getElementById('settings-notice-said').textContent.includes('fixture read failed')"),
         5, "initial Settings failure replacing progress with a visible retry")
    page.value("__home.releaseSettings = null; __home.holdFlows = true; document.getElementById('settings-reread').click(); true")
    wait(lambda: page.value("Boolean(__home.releaseSettings)"), 5, "the pending Settings retry")
    page.value("__home.releaseSettings(true); true")
    wait(lambda: page.value("Boolean(__home.releaseFlows) && document.getElementById('settings-reading').checkVisibility()"),
         5, "Settings staying busy until flows arrive")
    page.value("__home.releaseFlows(); __home.holdFlows = false; true")
    wait(lambda: page.value("document.getElementById('settings-form').checkVisibility() && "
                            "document.getElementById('settings-reading').hidden && "
                            "document.getElementById('view-settings').getAttribute('aria-busy') === 'false'"),
         5, "Settings replacing progress with its loaded form")
    page.value("location.hash = '#runs'; true")
    wait(lambda: page.value("!document.querySelector('#runs-panel').hidden && document.querySelector('#nav-runs-count').hidden"),
         5, "Runs restoring its rail without duplicating the attention count")
    page.call("Runtime.evaluate", expression="(async () => { __home.healthy = false; "
              "await (await import('/stack.js')).refreshStack(); })()", awaitPromise=True)
    if not page.value("document.getElementById('stack-chips').textContent === 'Stack · 1 issue' && "
                      "document.querySelector('.banner.stack').textContent.includes('WSL worker')"):
        raise SystemExit("the stack summary hid an issue or its affected worker")

    runs("__home.available = false")
    if not page.value("document.getElementById('resting-state').dataset.state === 'unavailable' && "
                      "document.getElementById('empty-action').hidden"):
        raise SystemExit("the home view showed a run action while its list was unavailable")
    runs("__home.available = true; __home.runs = []")
    if not idle() or not page.value("document.getElementById('empty-counts').hidden"):
        raise SystemExit("the fresh Workbench did not recover to its resting view")
    page.value("document.getElementById('empty-action').click()")
    wait(lambda: page.value("location.hash === '#new' && document.activeElement.id === 'start-task'"),
         5, "the New run form taking focus")
    if not page.value("document.querySelector('#nav-runs').getAttribute('aria-current') === 'location'"):
        raise SystemExit("New run should identify its Runs workspace")
    if page.value("document.getElementById('runs-panel').hidden"):
        raise SystemExit("New run lost the global run list")

    page.call("Emulation.setDeviceMetricsOverride", width=1060, height=1200, deviceScaleFactor=1, mobile=False)
    page.value("location.hash = '#runs'; true")
    page.call("Page.reload")
    wait(lambda: idle() and page.value("document.getElementById('runs-toggle').checkVisibility()"),
         10, "the collapsed rail in a tall 1060-pixel window")
    if not centered_chevron("runs-toggle"):
        raise SystemExit("the expand arrow should be centered on the full-height collapsed rail")
    page.value("document.getElementById('runs-toggle').click(); true")
    if not page.value("document.querySelector('#runs-finished .row').checkVisibility()"):
        raise SystemExit("manually opening the rail should reveal recent closed runs")
    page.value("document.querySelector('#runs-finished').closest('details').querySelector('summary').click(); "
               "document.getElementById('runs-close').click(); document.getElementById('runs-toggle').click(); true")
    if page.value("document.querySelector('#runs-finished .row').checkVisibility()"):
        raise SystemExit("reopening the rail should keep deliberately collapsed history closed")
    runs("__home.older = [{...__home.runs[0], run_id: 'older-cache'}]; __home.cursor = 'older'")
    page.value("document.getElementById('runs-older').click()")
    wait(lambda: page.value("""(() => {
      const recent = document.querySelector('[data-run=trim-cache-a0000000]');
      const older = document.querySelector('[data-run=older-cache]');
      return recent && older && recent.closest('ul') === older.closest('ul') &&
        !!(recent.compareDocumentPosition(older) & Node.DOCUMENT_POSITION_FOLLOWING) &&
        document.getElementById('runs-older').hidden;
    })()"""), 5, "older history joining the existing repository group after recent runs")


WORKTREE_PICKER_STAND_IN = """(() => {
  const real = window.fetch;
  const probe = window.__worktrees = {reads: [], removals: 0};
  window.fetch = async (path, options) => {
    if (path === '/api/runs') return Response.json({runs: [], cursor: null});
    if (path === '/api/repos') return Response.json([
      {id: 'engineering/alpha', target: 'windows'}, {id: 'infra/beta', target: 'wsl'}]);
    if (path.startsWith('/api/landing?')) return Response.json({branch: 'develop', identity_ready: true,
      choices: [{branch: 'develop', remote: null}]});
    if (path.startsWith('/api/worktrees?')) {
      const repo = new URL(path, location.href).searchParams.get('repo');
      probe.reads.push(repo);
      if (repo === 'engineering/alpha' && probe.reads.length === 1) {
        await new Promise(resolve => { probe.releaseAlpha = resolve; });
      }
      if (repo === 'infra/beta' && !probe.releaseBeta) {
        await new Promise(resolve => { probe.releaseBeta = resolve; });
      }
      const rows = [{branch: 'develop', state: 'base', path: '/checkouts/' + repo}];
      if (repo === 'infra/beta') rows.push(
        {branch: 'kept-a0000000', state: 'unmerged', path: '/worktrees/kept', run: 'COMPLETED', removable: true},
        {branch: 'other', state: 'merged', path: '/worktrees/other', run: null, removable: false});
      const target = repo === 'engineering/alpha' ? 'windows' : 'wsl';
      return Response.json({repo, target, target_queue: 'target:' + target + ':fixture', base_branch: 'develop', rows});
    }
    if (path.endsWith('/remove')) {
      probe.removals++;
      probe.displayed = JSON.parse(options.body);
      return Response.json({error: 'fixture does not remove worktrees'}, {status: 409});
    }
    return real(path, options);
  };
})();"""


def click_backdrop(page):
    for event in ("mousePressed", "mouseReleased"):
        page.call("Input.dispatchMouseEvent", type=event, x=2, y=2, button="left", clickCount=1)


def worktree_picker(page):
    def check(expression, what):
        wait(lambda: page.value(expression), 5, what)

    page.value("location.hash = '#worktrees'; true")
    check("typeof __worktrees.releaseAlpha === 'function'", "the default repository loading automatically")
    page.value("document.querySelector('#worktrees-repo').click(); true")
    check("document.activeElement.id === 'repo-search' && "
          "document.querySelector('#repo-results [aria-current=true]').title === 'engineering/alpha'",
          "the shared picker selecting its current repository and focusing search")
    click_backdrop(page)
    check("!document.querySelector('#repo-picker').open && document.activeElement.id === 'worktrees-repo'",
          "backdrop click closing the picker and restoring focus")
    page.value("document.querySelector('#worktrees-repo').click(); true")
    page.call("Input.insertText", text="infra/bet")
    check("document.querySelectorAll('#repo-results button').length === 1 && "
          "document.querySelector('#repo-results button').getAttribute('aria-label') === 'infra/beta (WSL)'",
          "search matching the full repository name")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="ArrowDown", code="ArrowDown", windowsVirtualKeyCode=40)
    page.call("Input.dispatchKeyEvent", type="keyUp", key="ArrowDown", code="ArrowDown", windowsVirtualKeyCode=40)
    check("document.activeElement.matches('#repo-results button')", "the arrow key reaching the matching repository")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13, text="\r")
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13,
              nativeVirtualKeyCode=13)
    check("typeof __worktrees.releaseBeta === 'function' && !document.querySelector('#repo-picker').open && "
          "document.activeElement.id === 'worktrees-repo' && document.getElementById('worktrees-reading').checkVisibility()",
          "keyboard choice showing progress and returning focus")
    page.value("__worktrees.releaseBeta(); true")
    check("document.querySelector('#worktrees-count').textContent === '3' && document.querySelector('#worktrees-base').hidden && "
          "document.querySelector('#worktrees-checkout .worktree-path code').textContent === '/checkouts/infra/beta' && "
          "document.querySelector('#worktrees a').hash === '#run=kept-a0000000' && "
          "document.querySelectorAll('#worktrees button.danger').length === 1 && "
          "document.querySelectorAll('#worktrees button.copy, #worktrees-checkout button.copy').length === 3 && "
          "document.getElementById('worktrees-reading').hidden",
          "separate base checkout, linked run, and removal restricted to the eligible row")
    page.call("Runtime.evaluate", expression="(async () => { __worktrees.releaseAlpha(); "
              "await new Promise(resolve => setTimeout(resolve, 50)); })()", awaitPromise=True)
    check("document.querySelector('#worktrees-checkout .worktree-path code').textContent === '/checkouts/infra/beta' && "
          "document.getElementById('worktrees-reading').hidden",
          "the late default repository never replacing the selected repository")
    page.call("Emulation.setDeviceMetricsOverride", width=320, height=800, deviceScaleFactor=1, mobile=False)
    check("document.documentElement.scrollWidth <= innerWidth && "
          "document.querySelector('#worktrees-table-wrap').scrollWidth === "
          "document.querySelector('#worktrees-table-wrap').clientWidth", "the worktrees fitting at 320 pixels")
    page.value("document.querySelector('#worktrees button.danger').click(); true")
    check("document.querySelector('#confirm').open && document.activeElement.id === 'confirm-no'",
          "the existing confirmation protecting removal")
    click_backdrop(page)
    check("document.querySelector('#confirm').open && __worktrees.removals === 0",
          "backdrop click leaving the confirmation and worktree intact")
    page.value("document.querySelector('#confirm-no').click(); true")
    check("!document.querySelector('#confirm').open && __worktrees.removals === 0 && "
          "document.activeElement === document.querySelector('#worktrees button.danger')",
          "cancel leaving the worktree untouched")
    page.value("document.querySelector('#worktrees button.danger').click(); "
               "document.querySelector('#confirm-yes').click(); true")
    check("__worktrees.removals === 1 && __worktrees.displayed.confirm === true && "
          "__worktrees.displayed.worktree.path === '/worktrees/kept' && "
          "__worktrees.displayed.worktree.target === 'wsl' && "
          "__worktrees.displayed.worktree.queue === 'target:wsl:fixture'",
          "confirmed removal carries the displayed worktree's exact path and worker")
    page.value("document.querySelector('#worktrees-repo').click(); document.querySelector('#repo-enter-path').click(); true")
    check("document.activeElement.id === 'worktrees-path' && document.querySelector('#worktrees-overview').hidden",
          "manual entry clearing the previous repository and focusing the path")
    page.call("Input.insertText", text="/manual/repository")
    check("__worktrees.reads.length === 2", "typing a path without reading it")
    page.value("document.querySelector('#worktrees-load').click(); true")
    check("__worktrees.reads.at(-1) === '/manual/repository' && !document.querySelector('#worktrees-none').hidden",
          "an explicit manual read showing its own base checkout")
    page.value("document.querySelector('#worktrees-load').click(); true")
    check("__worktrees.reads.length === 4 && __worktrees.reads.at(-1) === '/manual/repository' && "
          "document.querySelector('#worktrees-load').textContent === 'Refresh'", "refreshing the same repository")
    page.value("location.hash = '#new'; true")
    check("!document.querySelector('#view-new').hidden", "opening New run")
    page.value("document.querySelector('#start-repo').click(); true")
    check("document.querySelector('#repo-picker').open && "
          "document.querySelector('#repo-results [aria-current=true]').title === 'engineering/alpha' && "
          "document.querySelectorAll('#repo-results h3').length === 2 && "
          "new Set([...document.querySelectorAll('#repo-results h3, #repo-results .repo-platform')]"
          ".map(node => getComputedStyle(node).color)).size === 4",
          "New run sharing the picker and keeping its own choice")
    page.value("document.querySelector('#repo-results button[title=\"infra/beta\"]').click(); true")
    check("document.querySelector('#start-repo').textContent.includes('infra/beta') && "
          "!document.querySelector('#start-destination').disabled", "the New run choice refreshing its destination")


def repository_editor(page, path):
    def check(expression, what):
        wait(lambda: page.value(expression), 7, what)

    def click(selector):
        page.value("document.querySelector(%s).click(); true" % json.dumps(selector))

    def fill(selector, value):
        page.value("(() => { const field = document.querySelector(%s); field.value = %s;"
                   "field.dispatchEvent(new Event('input', { bubbles: true })); return true; })()"
                   % (json.dumps(selector), json.dumps(value)))

    page.call("Emulation.setDeviceMetricsOverride", width=320, height=740, deviceScaleFactor=1, mobile=False)
    page.value("location.hash = '#new'; true")
    check("!document.querySelector('#view-new').hidden", "New run")
    click("#start-repo")
    click("#repo-add")
    check("document.activeElement.id === 'repository-name' && document.querySelector('#repository-editor').open",
          "the shared Add dialog focusing its first field")
    click_backdrop(page)
    check("!document.querySelector('#repository-editor').open && document.activeElement.id === 'start-repo'",
          "backdrop click closing a clean editor")
    click("#start-repo")
    click("#repo-add")
    check("document.activeElement.id === 'repository-name'", "the reopened Add dialog")
    fill("#repository-name", "team/repository")
    fill("#repository-path", path)
    fill("#repository-target", "wsl")
    click("#repository-advanced summary")
    check("""(() => {
      const body = document.querySelector('#repository-editor .repository-editor-body');
      const remote = document.querySelector('#repository-field-remote');
      const path = document.querySelector('#repository-path');
      const labels = [...document.querySelectorAll('#repository-fields legend')].map(node => node.textContent);
      const button = document.querySelector('#repository-save').getBoundingClientRect();
      return labels.join('|') === 'Git and execution|Todo lifecycle|Closeout permissions'
        && remote.type === 'text' && getComputedStyle(remote).borderColor === getComputedStyle(path).borderColor
        && body.scrollHeight > body.clientHeight && button.bottom <= innerHeight;
    })()""", "grouped advanced settings with shared controls and a visible Save action")
    page.call("Emulation.setDeviceMetricsOverride", width=1280, height=760, deviceScaleFactor=1, mobile=False)
    check("""(() => {
      const input = document.querySelector('#repository-field-todo_done_dir');
      const label = input.previousElementSibling;
      const check = input.nextElementSibling;
      const value = input.getBoundingClientRect(), name = label.getBoundingClientRect();
      return getComputedStyle(label).fontWeight === '500' && value.left > name.left &&
        Math.abs(check.getBoundingClientRect().left - value.left) < 2;
    })()""", "wide todo rows aligning labels, fields, and deletion choices")
    page.call("Emulation.setDeviceMetricsOverride", width=320, height=740, deviceScaleFactor=1, mobile=False)
    click('label[for="repository-field-todo_done_dir-disabled"]')
    fill("#repository-field-lfs_pointers", "false")
    check("document.querySelector('#repository-field-lfs_pointers').value === 'false'", "choosing the advanced Git LFS option")
    click_backdrop(page)
    check("document.querySelector('#repository-editor').open && "
          "document.querySelector('#repository-name').value === 'team/repository'",
          "backdrop click preserving the unsaved repository draft")
    click("#repository-save")
    check("!document.querySelector('#repository-editor').open && "
          "document.querySelector('#start-repo').textContent.includes('team/repository')", "saving from New run")
    stored = page.call("Runtime.evaluate", expression="""(async () => {
      const {api} = await import('/api.js');
      const entry = (await api('/api/repos/editor')).entries['team/repository'];
      return entry.lfs_pointers === false && Object.hasOwn(entry, 'todo_done_dir') && entry.todo_done_dir === null
        && !Object.hasOwn(entry, 'base_branch');
    })()""", awaitPromise=True, returnByValue=True)
    if stored["result"].get("value") is not True:
        raise SystemExit("the catalog lost an explicit Git LFS or completed-todo choice")
    click("#nav-worktrees")
    check("document.querySelector('#nav-worktrees').getAttribute('aria-current') === 'page' && "
          "document.documentElement.scrollWidth <= innerWidth", "Repositories navigation fitting at 320 pixels")
    click("#worktrees-repo")
    click('#repo-results button[title="team/repository"]')
    check("!document.querySelector('#repository-edit').hidden && !document.querySelector('#worktrees-count').hidden",
          "editing the selected saved repository after reading its Git facts")
    click("#repository-edit")
    check("!document.querySelector('#repository-save').disabled", "the selected repository editor")
    check("document.querySelector('#repository-base').placeholder === 'Automatic (develop)' && "
          "document.querySelector('#repository-base').value === '' && "
          "document.querySelector('#repository-target option').textContent === 'Automatic (WSL)'",
          "the detected base and host as hints")
    fill("#repository-path", "/fixture/different")
    check("document.querySelector('#repository-base').placeholder === 'Automatic' && "
          "document.querySelector('#repository-target option').textContent === 'Automatic'",
          "a changed path hiding the previous detection")
    fill("#repository-path", path)
    flag = page.value("document.querySelector('#repository-field-lfs_pointers')?.value")
    if flag != "false":
        raise SystemExit("the stored Git LFS option opened as %r" % flag)
    fill("#repository-name", "team/renamed")
    click("#repository-save")
    check("!document.querySelector('#repository-editor').open && "
          "document.querySelector('#worktrees-repo').textContent.includes('team/renamed')", "renaming the saved entry")
    check("!document.querySelector('#repository-edit').hidden", "Edit after rename")
    click("#repository-edit")
    check("document.querySelector('#repository-field-lfs_pointers')?.value === 'false' && "
          "!document.querySelector('#repository-remove').hidden", "rename preserving advanced settings")
    click("#repository-remove")
    check("document.querySelector('#confirm').open && document.activeElement.id === 'confirm-no'",
          "removal confirmation")
    click("#confirm-no")
    check("document.querySelector('#repository-editor').open && !document.querySelector('#confirm').open && "
          "document.activeElement.id === 'repository-remove'",
          "cancel keeping the editor open and returning focus to Remove from list")
    click("#repository-remove")
    click("#confirm-yes")
    check("!document.querySelector('#repository-editor').open && document.querySelector('#repository-edit').hidden",
          "confirmed removal clearing the saved choice")
    click("#nav-runs")
    check("document.querySelector('#nav-runs').getAttribute('aria-current') === 'page' && "
          "!document.querySelector('#view-empty').hidden && document.querySelector('#runs-panel').hidden",
          "explicit Runs navigation leaving the list collapsed")
    click("#runs-toggle")
    check("!document.querySelector('#runs-panel').hidden && "
          "document.querySelector('#runs-panel').getBoundingClientRect().bottom <= "
          "document.querySelector('#main').getBoundingClientRect().top + 1",
          "the mobile run list opening above the content")
    page.call("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    page.call("Input.dispatchKeyEvent", type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    check("document.querySelector('#runs-panel').hidden && document.activeElement.id === 'runs-toggle'",
          "Escape hiding the mobile run list and restoring focus")
    click("#stack-button")
    check("""(() => {
      const panel = document.querySelector('#stack-panel');
      const {left, right} = panel.getBoundingClientRect();
      return panel.matches(':popover-open') && left >= 0 && right <= innerWidth;
    })()""", "the relocated Stack control keeping its popover in view")


def main(url, run_id, label, said, note=None):
    profile = tempfile.mkdtemp(prefix="orchestra-demo-edge-")
    # A layout is read at the window size it names; every press at the browser's own.
    size = label.split(":", 1)[1] if label.startswith("layout:") else None
    # A terminal is fitted in a window as narrow as an operator's, where 160 columns at the page's font do not fit.
    size = "1032x1100" if label.startswith("terminal-fit:") else size
    # A terminal's rows follow a window taller than wide, as a portrait display's.
    size = "1000x1700" if label.startswith(("terminal-rows:", "terminal-rows-legacy:")) else size
    edge = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0",
                             "--user-data-dir=" + profile]
                            + (["--window-size=" + size.replace("x", ",")] if size else []) + ["about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    asked = []
    held = then = typed = None
    try:
        # Edge writes the port it chose into its profile once it listens.
        port = wait(lambda: open(os.path.join(profile, "DevToolsActivePort")).readline().strip(), 30,
                    "Edge's debugging port")
        target = wait(lambda: next(page["webSocketDebuggerUrl"] for page in json.load(urllib.request.urlopen(
            "http://127.0.0.1:%s/json/list" % port)) if page.get("type") == "page"), 30, "a page to drive")
        with connect(target, max_size=None) as socket:
            page = Page(socket)
            if label in ('terminal-archive','archive-observe','archive-budget'):
                page.call('Page.enable')
                page.call('Page.addScriptToEvaluateOnNewDocument', source="""
let terminalClass;
const originalWarn=console.warn;
console.warn=(...args)=>{if(args[0]==='Terminal refresh cache unavailable')window.__archiveCacheError=args[1]?.message;originalWarn(...args);};
Object.defineProperty(window,'Terminal',{configurable:true,get:()=>terminalClass,set:value=>{
  terminalClass=class extends value {
    constructor(...args){super(...args);if(args[0]?.disableStdin){window.__archiveTerm=this;
      this._core._bufferService.buffers.normal.lines.onTrim(()=>window.__archiveTrims=(window.__archiveTrims||0)+1);}}
    write(data,callback){window.__archiveWrites=(window.__archiveWrites||0)+1;super.write(data,()=>{
      if(window.__archiveInterruptedBytes&&!window.__archiveDelayed){window.__archiveDelayed=true;setTimeout(callback,3500);}
      else callback?.();
    });}
  };
}});
""")
            if label == 'terminal-archive':
                page.call('Page.addScriptToEvaluateOnNewDocument', source=CLIPBOARD_STAND_IN)
                page.call('Page.addScriptToEvaluateOnNewDocument', source="""
const NativeSocket=window.WebSocket;window.__archiveSockets=[];
window.WebSocket=class extends NativeSocket{
  constructor(...args){super(...args);this.reads=[];window.__archiveSockets.push(this);
    this.addEventListener('message',event=>{if(typeof event.data!=='string'&&!window.__archiveInterruptedBytes){
      window.__archiveInterruptedBytes=event.data.byteLength;this.close();}});
  }
  send(data){if(typeof data!=='string')this.reads.push(JSON.parse(new TextDecoder().decode(data)).read);super.send(data);}
};
""")
            if label == "settings-policy":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=SETTINGS_POLICY_STAND_IN)
            if label.startswith("terminal-rows-legacy:"):
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=LEGACY_TERMINAL_CONFIG)
            if label in ("change-rows", "change-idle"):
                # A script for documents to come is applied only once the Page domain is enabled (measured).
                page.call("Page.enable")
                source = FEED_STAND_IN + (LEGACY_CHANGE_HISTORY if label == "change-rows" else "")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=source)
            if label == "change-disclosure":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=CHANGE_DISCLOSURE_STAND_IN)
            if label.startswith("terminal-fit:"):
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=TERMINAL_STAND_IN)
            if label.startswith("hold:"):
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument",
                          source=HOLD_STAND_IN % json.dumps(label.split(":", 2)[1]))
            if label == "handoff":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=HANDOFF_STAND_IN)
            if label == "approval-notes":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=APPROVAL_STAND_IN)
            if label.startswith("change:") or label == "review-closed":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=CLIPBOARD_STAND_IN)
            if label == "workbench-home":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=WORKBENCH_HOME_STAND_IN)
            if label == "worktree-picker":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=WORKTREE_PICKER_STAND_IN)
            if label == "repository-editor":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=WORKBENCH_HOME_STAND_IN + """(() => {
                  const real = window.fetch;
                  window.fetch = (path, options) => path.startsWith('/api/landing?')
                    ? Promise.resolve(Response.json({branch: 'develop', identity_ready: true,
                        choices: [{branch: 'develop', remote: null}]}))
                    : real(path, options);
                })();""")
            if label == "merge-navigation":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source=MERGE_NAVIGATION_STAND_IN)
            if label == "merge-retry":
                page.call("Page.enable")
                page.call("Page.addScriptToEvaluateOnNewDocument", source="""(() => {
                  const real = window.fetch;
                  const probe = window.__landingProbe = { calls: 0 };
                  window.fetch = async (path, options) => {
                    if (String(path).endsWith('/landing') && String(path).includes('/api/runs/')) {
                      probe.calls++;
                      if (probe.calls === 1) return new Response(JSON.stringify({ error: 'fixture worker unavailable' }),
                        { status: 503, headers: { 'Content-Type': 'application/json' } });
                      if (probe.calls === 2) await new Promise(resolve => { probe.release = resolve; });
                    }
                    return real(path, options);
                  };
                })();""")
            page.call("Page.navigate", url=url)
            if label == "workbench-home":
                workbench_home(page)
                return 0
            if label == "worktree-picker":
                worktree_picker(page)
                return 0
            if label == "repository-editor":
                repository_editor(page, said)
                return 0
            if label == 'terminal-archive':
                return terminal_archive(page, port)
            if label == 'archive-observe':
                return observe_terminal_archive(page)
            if label == 'archive-budget':
                return archive_budget(page, said)
            if label == "review-components":
                wait(lambda: page.value("document.readyState === 'complete'"), 30, "the isolated component fixture")
                setup, totals = review_components(page)
                page.call("Browser.close")
                edge.wait(10)
                port_file = os.path.join(profile, "DevToolsActivePort")
                if os.path.exists(port_file):
                    os.remove(port_file)
                edge = subprocess.Popen(edge.args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                reopened_port = wait(lambda: open(port_file).readline().strip(), 30, "the reopened browser's port")
                reopened_target = wait(lambda: next(tab["webSocketDebuggerUrl"] for tab in json.load(urllib.request.urlopen(
                    "http://127.0.0.1:%s/json/list" % reopened_port)) if tab.get("type") == "page"),
                    30, "the reopened browser's page")
                with connect(reopened_target, max_size=None) as reopened_socket:
                    reopened = Page(reopened_socket)
                    reopened.call("Page.navigate", url=url)
                    wait(lambda: reopened.value("document.readyState==='complete' && typeof Terminal==='function'"),
                         30, "the reopened fixture")
                    review_restored(reopened, setup, totals)
                    reopened.call("Page.reload")
                    wait(lambda: reopened.value("document.readyState==='complete' && !window.__reviewFixture"),
                         15, "the truncation-control document")
                    reopened.call("Page.bringToFront")
                    wait(lambda: reopened.value("document.visibilityState==='visible'"), 10, "the visible truncation control")
                    reopened.value("window.__truncateTerminal=true")
                    control = reopened.call("Runtime.evaluate", expression=setup, awaitPromise=True, returnByValue=True)
                    if control.get("result", {}).get("value") is not True:
                        raise SystemExit("truncation-control setup failed: %r" % control)
                    wait(lambda: reopened.value("window.__terminalSockets.find(s=>s.url.endsWith('/engineer'))?.offsets.length>0"),
                         15, "the truncated-record cursor")
                    if reopened.value("window.__terminalSockets.find(s=>s.url.endsWith('/engineer')).offsets[0]") != 0:
                        raise SystemExit("a truncated recording accepted the stale persistent cursor")
                    reopened.value("document.querySelector('#terminal-engineer').open=true;true")
                    wait(lambda: reopened.value("document.querySelector('#term-engineer .xterm-rows')?.textContent.includes('REPLACED_RECORD')"),
                         15, "cold recovery of the replaced recording")
                print("PASS: both native role screens and confirmed cursors survive an actual browser restart")
                return 0
            if label == "settings-policy":
                wait(lambda: page.value("document.readyState === 'complete'"), 30, "the Workbench page")
                return settings_policy(page)
            if label == "settings-workspace":
                wait(lambda: page.value("document.readyState === 'complete'"), 30, "the Workbench page")
                return settings_workspace(page)
            if label == "hints":
                # Its views read no run, so neither does it wait for the list of runs.
                wait(lambda: page.value("document.readyState === 'complete'"), 30, "the Workbench page")
                return hints(page, run_id)
            wait(lambda: page.value("document.readyState === 'complete' && "
                                    "/^[0-9]+$/.test(document.getElementById('runs-finished-count').textContent)"),
                 30, "the run list to be read")
            if label.startswith("layout:"):
                return laid_out(page, run_id, size, said)
            if label == "accounting":
                return accounting(page, run_id)
            if label == "review-closed":
                return review_closed(page, run_id, said)
            if label.startswith('revise-labels'):
                return revise_labels(page, run_id, swapped=label.endswith('-swapped'))
            if label == "instruction-skills":
                instruction_skills(page, run_id, port)
            if label == "task-disclosure":
                task_disclosure(page, run_id)
            if label == 'todo-discard':
                page.value("location.hash='#run='+" + json.dumps(run_id))
                wait(lambda: page.value("document.querySelector('#todo-closeout')?.checkVisibility()"), 15, 'the prepared todo outcome')
                if not page.value("document.querySelector('#todo-closeout').textContent.includes('Proposed todo outcome')"):
                    raise SystemExit('a prepared todo was not labelled as a proposal before Merge')
                page.value("[...document.querySelectorAll('#stop-actions button')].find(b=>b.textContent==='Discard').click()")
                wait(lambda: page.value("document.querySelector('dialog[open]')!==null"), 10, 'Discard confirmation')
                page.value("[...document.querySelectorAll('dialog[open] button')].find(b=>b.textContent==='Discard').click()")
                wait(lambda: page.value("document.querySelector('#todo-closeout').textContent.includes('Discarded todo proposal')"), 30, 'the discarded outcome')
                wait(lambda: page.value("document.querySelector('#timeline').textContent.includes('Discarded todo proposal')"), 15, 'discarded closeout history')
                if not page.value("document.querySelector('#todo-closeout').textContent.includes('no todo outcome was landed') && "
                                  "!document.querySelector('#todo-closeout').textContent.includes('Landed todo outcome')"):
                    raise SystemExit('Discard misleadingly presented its todo as landed')
                print('PASS: proposed closeout became discarded, with no todo outcome landed')
                return 0
            if label in ("merge-choice", "merge-retry", "merge-navigation", "instruction-skills", "task-disclosure") or label.startswith('todo-'):
                if label == "merge-navigation":
                    merge_navigation(page, run_id)
                else:
                    page.value(OPEN % json.dumps(run_id))
                if label == "merge-retry":
                    wait(lambda: page.value("document.querySelector('#merge-destination-hint').textContent.includes('fixture worker unavailable')"),
                         15, "the failed destination discovery")
                    page.value("""(() => {
                      const work = document.querySelector('#merge-work-message');
                      work.value = 'Retain terminal screens'; work.dispatchEvent(new Event('input'));
                    })()""")
                    page.call("Runtime.evaluate", expression="new Promise(resolve=>setTimeout(resolve,2500))", awaitPromise=True)
                    if page.value("window.__landingProbe.calls") != 1:
                        raise SystemExit('polling retried discovery without an operator action')
                    wait(lambda: page.value("document.querySelector('#merge-retry') && !document.querySelector('#merge-retry').hidden"),
                         5, "an explicit destination retry")
                    page.value("document.querySelector('#merge-retry').click()")
                    wait(lambda: page.value("typeof window.__landingProbe.release==='function'"), 10, "retry admission")
                    page.value("document.querySelector('#merge-work-message').value='Retain terminal screens after retry';"
                               "document.querySelector('#merge-work-message').dispatchEvent(new Event('input'));window.__landingProbe.release()")
                wait(lambda: page.value("!document.querySelector('#merge-options').hidden && document.querySelector('#merge-destination').options.length>1"),
                     30, "compatible final destinations")
                if label == "merge-retry":
                    if not page.value("document.querySelector('#merge-work-message').value==='Retain terminal screens after retry' && "
                                      "document.querySelector('#merge-message-preview').textContent==='Merge Retain terminal screens after retry' && "
                                      "window.__landingProbe.calls===2 && document.querySelector('#merge-retry').hidden"):
                        raise SystemExit('successful retry replaced operator drafts or repeated discovery')
                if page.value("document.querySelectorAll('#merge-options textarea').length") != 1:
                    raise SystemExit('the final gate must have one editable commit message')
                if label == 'merge-choice':
                    page.call("Runtime.evaluate", expression="""(async()=>{
                      window.__unfrozenFetch=window.fetch;
                      window.fetch=async(url,...args)=>{
                        const response=await window.__unfrozenFetch(url,...args);
                        if(url==='/api/runs/'+location.hash.slice(5)) {
                          const record=await response.json();
                          record.state.merge_choice={messages:{work:'Previously approved change',merge:'Previously approved integration'}};
                          return Response.json(record);
                        }
                        return response;
                      };
                      delete document.querySelector('#merge-options').dataset.key;
                      await(await import('/run.js')).refreshRun();
                    })()""", awaitPromise=True, returnByValue=True)
                    if not page.value("document.querySelector('#merge-work-message').readOnly && "
                                      "document.querySelector('#merge-message-preview').textContent==='Previously approved integration'"):
                        raise SystemExit('an accepted legacy message pair was replaced by generated text')
                    wait(lambda: page.value("document.querySelector('#merge-destination').value!==''"), 10, 'the frozen destination preview')
                    page.value("[...document.querySelectorAll('#stop-actions button')].find(b=>b.textContent==='Merge').click()")
                    wait(lambda: page.value("document.querySelector('dialog[open]')!==null"), 10, 'the frozen message confirmation')
                    if not page.value("document.querySelector('dialog[open]').textContent.includes('Merge commit: Previously approved integration')"):
                        raise SystemExit('confirmation changed the already approved merge message')
                    page.call("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
                    page.call("Input.dispatchKeyEvent", type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27)
                    page.call("Runtime.evaluate", expression="""(async()=>{
                      window.fetch=window.__unfrozenFetch;
                      delete document.querySelector('#merge-options').dataset.key;
                      await(await import('/run.js')).refreshRun();
                    })()""", awaitPromise=True, returnByValue=True)
                    wait(lambda: page.value("!document.querySelector('#merge-work-message').readOnly && "
                                            "document.querySelector('#merge-destination').options.length>1"), 10, 'the editable unaccepted gate')
                if page.value("document.querySelector('.row[data-run=' + CSS.escape(" + json.dumps(run_id) + ") + '] .row-task').textContent") != run_id[:-9]:
                    raise SystemExit('the run list omitted the approved short name')
                branch = json.dumps(said)
                if label == 'merge-choice' and not page.value("JSON.parse(document.querySelector('#merge-destination').value).branch===" + branch):
                    raise SystemExit('the saved pre-start Merge preference was not selected at the final gate')
                page.value("(()=>{const s=document.querySelector('#merge-destination');s.value=[...s.options].find(o=>JSON.parse(o.value).branch===" +
                           branch + " && JSON.parse(o.value).remote===null).value;s.dispatchEvent(new Event('change',{bubbles:true}));"
                           "document.querySelector('#merge-work-message').value='Retain terminal screens\\n\\nKeep confirmed cursors.';"
                           "document.querySelector('#merge-work-message').dispatchEvent(new Event('input',{bubbles:true}));})()")
                page.call("Runtime.evaluate", expression="new Promise(resolve=>setTimeout(resolve,2500))", awaitPromise=True)
                if not page.value("document.querySelector('#merge-message-preview').textContent==='Merge Retain terminal screens' && "
                                  "document.querySelector('#merge-work-message').value==='Retain terminal screens\\n\\nKeep confirmed cursors.'"):
                    raise SystemExit('polling replaced the commit message or its derived merge preview')
                page.value("[...document.querySelectorAll('#stop-actions button')].find(b=>b.textContent==='Merge').click()")
                wait(lambda: page.value("document.querySelector('dialog[open]')!==null"), 10, "destination confirmation")
                if not page.value("document.querySelector('dialog[open]').textContent.includes('local '+" + branch + ")"):
                    raise SystemExit('confirmation omitted the actual local branch')
                if not page.value("document.querySelector('dialog[open]').textContent.includes('Merge commit: Merge Retain terminal screens')"):
                    raise SystemExit('confirmation omitted the generated merge subject')
                todo = page.value("document.querySelector('#todo-closeout')?.dataset.disposition || null")
                if label.startswith('todo-') and todo != label.removeprefix('todo-'):
                    raise SystemExit('the final gate did not show the frozen todo disposition')
                if todo and todo != 'completed':
                    if not page.value("document.querySelector('#todo-closeout').checkVisibility() && "
                                      "document.querySelector('#todo-closeout').textContent.includes('Run the separately approved reliability trial.') && "
                                      "document.querySelector('dialog[open]').textContent.includes('does not complete the todo')"):
                        raise SystemExit('unfinished todo or informed partial-merge confirmation is missing')
                if todo:
                    if not page.value("document.querySelector('#todo-closeout').textContent.includes('Proposed todo outcome') && "
                                      "document.querySelector('dialog[open]').textContent.includes('Proposed todo outcome')"):
                        raise SystemExit('a prepared todo was presented as landed before Merge')
                    if label == 'todo-parked':
                        wait(lambda: page.value("document.querySelector('#timeline').textContent.includes('Earlier todo proposal')"),
                             15, 'the earlier unlanded closeout')
                page.value("[...document.querySelectorAll('dialog[open] button')].find(b=>b.textContent==='Merge').click()")
                wait(lambda: page.value("document.body.textContent.includes('Merged')"), 30, "the actual selected landing")
                if todo:
                    wait(lambda: page.value("document.querySelector('#todo-closeout').textContent.includes('Landed todo outcome') && "
                                            "document.querySelector('#timeline').textContent.includes('Landed todo outcome')"),
                         15, 'the landed todo outcome and history')
                    if label == 'todo-parked' and page.value("document.querySelectorAll('#timeline .turn-preview').length && "
                        "[...document.querySelectorAll('#timeline .turn-preview')].filter(e=>e.textContent.includes('Landed todo outcome')).length") != 1:
                        raise SystemExit('a superseded closeout was labelled as landed')
                print('PASS: final destination, operator messages and Git landing agree')
                return 0
            if run_id == "start" and label.startswith("refused:"):
                repo, task = label.split(":", 2)[1:]
                return refused(page, repo, task, said)
            if run_id == "start" and label.startswith("answered:"):
                return answered(page, label.split(":", 1)[1], said)
            if label == "markdown-safety":
                return markdown_safety(page)
            if label == "markdown":
                return markdown(page, run_id, said)
            if label.startswith("change:"):
                return change(page, run_id, said, label.split(":", 1)[1])
            if label == "change-rows":
                return change_rows(page, run_id)
            if label == "change-disclosure":
                return change_disclosure(page, run_id)
            if label == "engineer-selection":
                return engineer_selection(page, run_id, said, note)
            if label == "change-idle":
                return change_idle(page, run_id)
            if label.startswith("terminal-fit:"):
                return terminal_fit(page, run_id, label.split(":", 1)[1])
            if label.startswith(("terminal-rows:", "terminal-rows-legacy:")):
                return terminal_rows(page, run_id, label.split(":", 1)[1])
            if label == "handoff":
                return handoff(page, run_id)
            if label == "approval-notes":
                return approval_notes(page, run_id)
            if label.startswith("terminal:"):
                role = label.split(":", 1)[1]
                page.value(OPEN % json.dumps(run_id))
                wait(lambda: page.value(OPENED), 60, "the run")
                page.value(OPEN_TERMINAL % json.dumps(role))
                screen = wait(lambda: (lambda text: text if said in text else "")(
                    page.value(SCREEN % json.dumps(role))), 90, "the %s terminal to show %r" % (role, said))
                shown = [line for line in screen.splitlines() if said in line][-1].strip()
                print("read the %s terminal in the Workbench: it shows %r" % (role, shown))
                return 0
            if label.startswith("turn:"):
                stage = label.split(":", 1)[1]
                page.value(OPEN % json.dumps(run_id))
                wait(lambda: page.value(OPENED), 60, "the run")
                wait(lambda: page.value(OPEN_TURN % json.dumps(stage)), 60, "the %s turn in the history" % stage)
                message = wait(lambda: (lambda text: text if said in text else "")(
                    page.value(TURN_SAID % json.dumps(stage))), 60, "the %s turn's record to show %r" % (stage, said))
                print("opened the %s turn's record in the Workbench: %r" % (stage, " ".join(message.split())))
                return 0
            if label.startswith(("file:", "round:", "history")):
                page.value(OPEN % json.dumps(run_id))
                wait(lambda: page.value(OPENED), 60, "the run")
                if label == "history":
                    shown = wait(lambda: (lambda text: text if said in text else "")(page.value(HISTORY_SAID)), 60,
                                 "the history to say %r" % said)
                    print("read the run's history in the Workbench: it says %r" % said)
                    return 0
                if label.startswith("file:"):
                    scope, path = "#change", label.split(":", 1)[1]
                else:
                    stage, path = label.split(":", 2)[1:]
                    scope = wait(lambda: page.value(OPEN_ROUND % json.dumps(stage)), 60,
                                 "the %s turn's change since the review before it" % stage)
                wait(lambda: page.value(OPEN_FILE % (json.dumps(scope), json.dumps(path))), 60, "the file %s" % path)
                lines = wait(lambda: [line for line in page.value(FILE_LINES % (json.dumps(scope), json.dumps(path)))
                                      if said in line], 60, "the diff of %s to show %r" % (path, said))
                print("opened %s in the Workbench's viewer: it shows %r" % (path, lines[0]))
                return 0
            if label.startswith("absent:"):
                labels = label.split(":", 1)[1].split(",")
                page.value(OPEN % json.dumps(run_id))
                wait(lambda: page.value(OPENED), 60, "the run")
                # Two of the page's reads of the run, so what it offers is what it read of the run as it is now.
                time.sleep(6)
                offered = [text for text in labels if page.value(SHOWN % json.dumps(text))]
                print("the Workbench offers run %s %s" % (run_id, ", ".join(offered) or "none of: " + ", ".join(labels)))
                return 1 if offered else 0
            if label.startswith("turn-then:"):
                # A turn opened before the press, and what it produced read again once the run has moved on, in
                # the same page: what was shown above is said in the turn once the decision no longer shows it.
                stage, label = label.split(":", 2)[1:]
                page.value(OPEN % json.dumps(run_id))
                wait(lambda: page.value(OPENED), 60, "the run")
                wait(lambda: page.value(OPEN_TURN % json.dumps(stage)), 60, "the %s turn in the history" % stage)
                then = {"stage": stage,
                        "before": wait(lambda: page.value(TURN_SAID % json.dumps(stage)), 60, "its record")}
            if label.startswith("type-after:"):
                # A press that leaves the keyboard in a role's terminal, and a line typed there without a click.
                role, label, line = label.split(":", 3)[1:]
                typed = {"role": role, "line": line}
            if label.startswith("hold:"):
                role, label = label.split(":", 2)[1:]
                page.value(OPEN % json.dumps(run_id))
                wait(lambda: page.value(OPENED), 60, "the run")
                page.value(OPEN_TERMINAL % json.dumps(role))
                wait(lambda: page.value(HELD_READY), 60, "the %s terminal's record" % role)
                held = {"role": role, "selected": page.value(HELD_SELECT)}
                time.sleep(HOLD_SECONDS)
                held["before"] = page.value(HELD_READ)
            if run_id == "start":
                page.value("location.hash = '#new'; true")
                wait(lambda: page.value("!document.getElementById('start-destination').disabled"), 30,
                     "an available destination")
                page.value("document.getElementById('start-name').value='demo-change'; document.getElementById('start-task').value = %s; true" % json.dumps(label))
                pressed = button("#start", "Start run")
            else:
                if run_id == "stack":
                    # The stack's controls are in the popover its chips open.
                    page.value("(p => { if (!p.matches(':popover-open')) document.getElementById('stack-button')"
                               ".click(); return true; })(document.getElementById('stack-panel'))")
                    pressed = button("#stack-panel", label, accessible=True)
                    # The stack's result shows under the top bar, not in the popover a confirmation closes.
                else:
                    page.value(OPEN % json.dumps(run_id))
                    wait(lambda: page.value(OPENED), 60, "the run")
                    pressed = button("#run", label)
            # Typed once its stop is drawn — drawing a new stop clears the note — and as typing is, heard by the page,
            # whose buttons may say then that the note goes with them.
            if note and not typed:
                wait(lambda: page.value("document.getElementById('stop-actions').children.length > 0"), 60,
                     "the run's stop")
                page.value("(n => { n.value = %s; n.dispatchEvent(new Event('input')); return true; })"
                           "(document.getElementById('stop-note'))" % json.dumps(note))
            wait(lambda: page.value("(control => Boolean(control && !control.disabled))(" + pressed + ")"),
                 60, "the enabled %r button" % label)
            if label == "Merge":
                wait(lambda: page.value("document.getElementById('merge-options').hidden"
                                        " || Boolean(document.getElementById('merge-destination').value)"),
                     60, "the Merge destination")
            region = "banners" if run_id == "stack" else page.value(REGION % pressed)
            page.value(pressed + ".click(); true")
            # The page asks before a press that stops, lands or removes work; the operator says yes, and what
            # it asked is kept.
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                question = page.value(ASKED)
                if question:
                    asked.append(question)
                    page.value(YES)
                    break
                time.sleep(0.2)
            # A stack action waits until what it started is up: a worker polling, Temporal answering.
            shown = wait(lambda: page.value(SAID % json.dumps(region)), 300, "the page's word on it")
            if typed:
                # Where the press left the keyboard, read before a key is sent; then the line, as keys: text
                # into whatever has the keyboard, and Enter. The terminal's screen says whether its agent got it.
                role = json.dumps(typed["role"])
                typed["keyboard"] = page.value(KEYBOARD_IN % role)
                typed["alone"] = page.value(OTHERS_CLOSED % role)
                page.call("Input.insertText", text=typed["line"])
                for kind in ("rawKeyDown", "keyUp"):
                    page.call("Input.dispatchKeyEvent", type=kind, key="Enter", code="Enter",
                              windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
                screen = wait(lambda: (lambda text: text if note in text else "")(page.value(SCREEN % role)), 90,
                              "the %s terminal to show %r" % (typed["role"], note))
                typed["screen"] = [text for text in screen.splitlines() if note in text][-1].strip()
            if then and shown.startswith(said):
                then["after"] = wait(lambda: (lambda text: text if text != then["before"] else "")(
                    page.value(TURN_SAID % json.dumps(then["stage"]))), 300,
                    "the %s turn to say again what it produced" % then["stage"])
            if held:
                # The role's next turn, on its worker: the page connects to it again and adds what it drew,
                # below what was there.
                before = held["before"]
                held["after"] = wait(lambda: (lambda now: now if now["row"] > before["row"] else None)(
                                     page.value(HELD_READ)),
                                     180, "the %s's next turn in its terminal" % held["role"])
    finally:
        edge.terminate()
        try:
            edge.wait(10)
        except subprocess.TimeoutExpired:
            edge.kill()
        shutil.rmtree(profile, ignore_errors=True)
    print("pressed %r in the Workbench: the page said %r" % (label, shown))
    for text in asked:
        print("it asked: %s" % text)
    if typed:
        print("the keyboard was %s the %s terminal, %s; %r typed there, and its screen shows %r"
              % ("in" if typed["keyboard"] else "NOT in", typed["role"],
                 "the only one opened" if typed["alone"] else "NOT the only one opened", typed["line"], typed["screen"]))
        return 0 if shown.startswith(said) and typed["keyboard"] and typed["alone"] else 1
    if then:
        print("its %s turn, opened before: %r, then %r" % (then["stage"], then["before"], then.get("after")))
        return 0 if shown.startswith(said) and "Shown above" not in then["after"] else 1
    if held:
        before, after = held["before"], held["after"]
        print("its %s terminal, its record's first line %r selected: after %d s %d connection, the view at line "
              "%d, %r still selected; after its next turn %d connections, its cursor from row %d to %d, the "
              "record's first line there %d time, %r still selected"
              % (held["role"], held["selected"], HOLD_SECONDS, before["sockets"], before["top"],
                 before["selection"], after["sockets"], before["row"], after["row"], after["first"],
                 after["selection"]))
        undrawn = (before["sockets"] == 1 and before["top"] == 0 and held["selected"]
                   and before["selection"] == after["selection"] == held["selected"] and after["first"] == 1)
        return 0 if shown.startswith(said) and undrawn else 1
    return 0 if shown.startswith(said) else 1


if __name__ == "__main__":
    if len(sys.argv) not in (5, 6):
        sys.exit(__doc__.strip().splitlines()[2].strip())
    # What the page said reaches a Windows console whose code page lacks many of its characters — a minus sign,
    # a dash: written escaped, never crashing the press it reports.
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main(*sys.argv[1:]))
