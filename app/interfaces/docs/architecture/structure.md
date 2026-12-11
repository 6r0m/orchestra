# Structure

## Purpose

Give a person and a process manager a way in — a command line, a worker per host, and one
page over every run — without any of them owning behaviour worth testing on its own.

## Owns

- `cli` — the command line over `application.client` and `application.stack`: start, answer, continue, stop, force terminate, show, list, worktrees, and the stack, which the Makefile's `up`, `down` and `check` run.
- `worker` — one Temporal worker per host, polling that host's queue and no other, and the sweep of what dead workers' stages left on the host.
- `workbench/server` and `workbench/static` — the operator's page: the stack and its controls, every run, its stop and answers, its live terminals, its rounds, its change and what it kept; the Settings view reads and applies the application settings owner; and `workbench/orchestra-workbench.service`, the systemd user unit that runs the page in WSL.

## Does not own

Any behaviour worth testing without a process. Everything an interface does belongs to
[application](../../../application/README.md) or below; these modules parse arguments,
print, serve and exit. The page holds no authoritative state of its own.

## Composition

| part | responsibility |
|---|---|
| `cli.py` | the command line over the shared client and the stack's owner |
| `worker.py` | this host's Temporal worker and the queues it polls |
| `workbench/server.py` | the page's HTTP server and its small JSON API |
| [Workbench browser views](../../workbench/static/README.md) | the browser's native modules, public assets and shared styling |
| `workbench/orchestra-workbench.service` | the systemd user unit the page runs as, rendered for a checkout by `make workbench-install` |

Each run sequences its own roles, while separate runs can execute concurrently. The host worker's
Temporal activity admission matches its executor capacity. Overflow stays in Temporal's queue until
a slot is free, before its execution and heartbeat clocks begin; it never waits in a second queue
behind occupied executor threads. Workflow polling is separate, so operator controls remain available.

## Relationships

This package's relationships are drawn once, in [the main view](diagrams/main.md).

Through `application.client`: every start, answer, Stop, Reject, force terminate and removal, so the
page and the command line can do nothing the workflow's own rules and validators, or Temporal's own
lifecycle, do not allow. Through `application.stack`: the stack's reading and lifecycle controls,
so neither keeps a second copy of how the stack runs.

Through the worker's WebSocket: the page attaches to a run's live terminals on whichever
host is running them, and — while a role works on the run — to its change, which that worker reads from the
run's worktree and sends again whenever it moves: a summary that writes nothing in git. A file opened is read
through the change's own reader, as the change is now, and read again only when its row says it changed.

The worker entry point publishes drain capability only after constructing its SDK workers, watches
the stack owner's local process-control requests, drains its activity worker first, then its workflow
worker, and removes its process records on exit. Native SDK activity grace uses the largest supported
Python duration so updates impose no practical shorter deadline. Existing force-stop mechanics still
bound emergency termination. The SDK owns stopping polls, cancellation delivery and completion flushing;
local control files never decide workflow transitions.

The terminal browser module accepts the earlier Workbench configuration containing only columns and rows,
using the resize protocol's original row bounds when they are absent. A worker restart can therefore enable
resizing while the Workbench still serves its earlier configuration. New Settings controls or server behavior
still require reloading the Workbench process. Worker updates use the application's
[scoped reload procedure](../../../application/docs/architecture/structure.md#updating-running-orchestra-code).
Persistent snapshot validation requires the complete geometry bounds; legacy page configuration keeps
ordinary replay without restoring persisted snapshots.
Settings exposes the per-turn cap in hours and a profile's
optional provider; the application settings owner stores their validated values for new runs.
Its Needs attention list also projects a waiting vendor dialog from the active turn's local
hook events — Claude's; Codex reports none — and the workflow still owns actual stops and their answers.
An Interactive session goes to the same group when the workflow records an interruption or the stack
observes that its target worker stopped or changed. The list uses the shared stack reading for worker
health.
At a stop that takes guidance, the run's view also carries what the role the operator talked with last
answered them in its terminal since its turn (`role_reply`), read from each role's newest turn's hook events by
its kind (`adapters.reply`): a reply, in the role's own session, to words the operator typed — never its turn's
own answer — the one given last, by when its hook recorded it, being the role talked with last; an answer
recorded before the hook stamped events comes before any stamped one, since every agent's hook runs the one
script of the checkout, and files' times order only two such answers. The page offers it to be sent on as the
operator's guidance, through either of the stop's own guidance answers and only by their press. Whom plain
guidance goes to is the run's view's (`client.recipient`, from the workflow's stages), never the page's;
`guide:architect` names its role, as `revise:architect` does.

There is no facade here: the CLI reads a repository descriptor and the page reads a
terminal record directly. A completed turn's prompt, the parts it was built from and its final
output are read on demand from the worker's local logs; the workflow's timeline stays compact. Its
parts are shown only while they render to its prompt, byte for byte, and its final message is read
by the kind that wrote it, as the run's start in Temporal names each role's, never guessed from the
record's words; and a retry an earlier attempt left under the turn's name, before a Continue ran
it again, is not shown as the turn's. An indirection to hide those records would buy nothing.

Through `application.client` as well, on demand: the run's Temporal history — when each turn ran,
each engineer turn's change as the trees of the reviews around it, and each answer the run accepted, after
the turn it followed and in the phase of the step it answered — which decides the transcript's order and
pairing, so the page only draws them; and the change, through `ReviewDiff` on the run's host, as one
snapshot that every later read of it names — a part of its file list, a file, a part of the patch, Copy
patch — and a round's change as the pair of trees its turn was given. A turn read before says again what it produced
when the decision above moves on; nothing else of it is read again.

## Invariants

- New run asks for a complete short name and previews its branch/folder form independently of the full task.
  Landing preview and run facts distinguish a local branch from an explicitly selected pushed destination;
  a tracking upstream is a warning, never push permission. The final gate lists compatible existing destinations,
  retains the single commit-message editor across polling and confirms the actual target and both commit messages.
  The browser derives the merge subject from `Merge ` plus the change subject, with a read-only preview;
  details stay in the change commit. Already accepted message pairs remain frozen under their original protocol.
  Failed destination discovery exposes an explicit retry that refreshes choices without discarding drafts.
  Typed repository refusals from the execution host reach repository reads as actionable errors. The start
  form reports a failed destination check before sending the start request.
  New-run setup separately names its starting base and preferred compatible Merge destination. The preference
  seeds the final selector, whose confirmation remains mandatory. Failed setup discovery is explicitly
  refreshable and cannot silently drop the preferred target when starting.
  The instruction skill picker reads the execution host's native roots and inserts selected exact references
  into the visible task or note. It is a typing aid, not a second stage-binding or workflow authority.
  Search, multiple selection and cancellation preserve the existing operator input; global settings stay unchanged.
- New run and Repositories share the catalog and picker. Start checks the descriptor revision from
  its destination preview. A run's Worktrees link uses the run's recorded repository and queues.
  The view renders only the latest read for the current selection. The server decides which kept
  worktrees can be removed.
  Insertion revalidates the originating form or run/stop identity before editing the input; a changed context
  refuses insertion without altering its draft. Start captures one form snapshot before asynchronous checks.
  Subsequent edits cannot enter that request or be cleared by its successful completion.
  Missing agent proposals allow manual entry at that gate. Drafts and dropdown selections cannot change workflow
  state until the confirmed answer is accepted; failed Merge attempts retain their frozen destination/messages.

The final gate displays the proposed todo outcome independently of the optional commit-message editor.
The outcome names the resulting path, remaining work and blocker/deferral reason. Merge confirmation
repeats that an unfinished todo stays unfinished; no new approval stage or mutable task selector is added.
Workbench, CLI and retained timeline distinguish a proposal pending Merge from a landed outcome after
`MERGED` and a discarded proposal after `DISCARDED`. Earlier superseded closeouts remain unlanded
proposals; merging a later closeout does not relabel their outcomes as landed.

The browser retains a bounded least-recently-used set of parsed xterm displays for open runs, keyed by run,
host and role. The selected open run prepares both roles, including unopened or collapsed panels, so idle
review time also warms the next role's recorded screen. Parsing uses explicit terminal dimensions; fitting
waits for a visible panel and never opens it or takes focus. Navigation detaches parked displays and closes
their sockets without disposing their parsed buffers; pending parsing may finish while hidden.
Returning reconnects from the confirmed cursor and shows the tail. Background callbacks cannot alter
another run's DOM or send its input. Confirmed closed runs are
removed from retention; a visible closed record remains readable until navigation, with input disabled.
Missing list rows are unknown, not closure. Pressure evicts hidden displays.

[The terminal cache](../../workbench/static/terminal-cache.js) owns browser-local IndexedDB snapshots and their global retention bounds. Native
xterm serialization and a version-bound continuation adapter retain the buffers, geometry and terminal
modes alongside the original confirmed byte cursor. Snapshots are captured only between completed writes
at complete parser/UTF-8 boundaries, hashed with their identity, and restored before incremental reads.
Refresh and browser reopening reuse committed snapshots on the same Workbench origin and browser profile.
The cursor remains a position in the worker's append-only record, never in the serialized display.
Corrupt/incompatible snapshots, truncated records and older workers recover through normal record replay.
Storage failure is visible and never prevents workflow execution or terminal observation.
Explicit removal invalidates that screen's in-flight saves in the page, both after hashing and inside
the serialized write transaction. This coordination state exists only while saves for that screen are
active and is released after the last one settles, including failures and early returns. Removing an idle
screen creates no retained invalidation entry. A fresh save after a reset can start again at a lower cursor.

IndexedDB transactions prevent one tab overwriting a newer cursor or recreating a recently closed run's
snapshot after another tab clears it. Each transaction advances the retention stamp, so recency follows
committed writes across tabs even when their clocks return the same time. Confirmed closure releases
persisted screens. A bounded closed-run marker prevents late saves. The rail supplies normal closure events; on page startup, retained runs absent
from that page are checked through the existing status API to reconcile closure while the browser was away.
Unreadable status remains unknown. Browser eviction, storage loss or a missed final write can require replay
from an earlier cursor. This cache does not keep a vendor process initialized or alter its exact-session recovery.

The terminal's history link opens the existing page in a separate read-only archive mode. That viewer reads
only the role's existing recorded-byte stream, freezing its endpoint at the first length announcement and
ignoring later bytes. It sends only binary read cursors, with no keyboard forwarding or PTY resize requests.
Recorded size markers resize its local emulator. The viewer bounds the recording length before replay and
uses a fixed row budget independent of compressed-cache size. It reserves space before each parser write,
reducing chunk size near the bound; overflow reports an incomplete view rather than a complete truncated history.
Cached restores enforce that row budget before native parsing. These are rendering bounds, not a promise
about total browser heap: native cell arrays, combined glyphs, serialization and browser overhead also use memory.
The archive ignores clear-scrollback commands so earlier turns survive CLI redraws. Interrupted reads resume only
after pending parser work completes, with three observable reconnect attempts. Full-history cache entries use
a distinct identity from live screens under the same global bounds, invalidation and run-closure policy.
Archive snapshots use browser-native gzip compression within the existing stored-byte allowance; decompression
is bounded before parsing. The archive adds no model hooks, native-session writer, workflow event or second recording store. A missing
or oversized cache falls back to the original recording; no history is silently dropped to fit the cache.
Capacity refusals do not set the shared storage-failure flag or replace earlier live/archive snapshots.

The Change disclosure shows operator review intervals as cards in descending recorded order, with exact
milestone/range exports through the existing immutable diff reader. Each card's main file list and copy
action use its immediately preceding checkpoint; optional earlier-range copying cannot change that baseline.
Names identify the opening operator action and recipient; role context uses the recorded completed-turn
identities between boundaries. A disclosure lists their exact stages, rounds and episodes without claiming
that failed or missing turns completed. The current step is named separately from completed work.
Unavailable role context never invents iteration identities. Across a base update, the view and copied patch
identify the Git-aligned earlier snapshot and exclude incoming base changes. Old unscoped responses fail
before rendering or copying. A single total-export control above the cards compares this worktree against
its working base; after cleanup it uses the retained final snapshot and that snapshot's recorded base.
The total is one net diff of the run's work, never concatenated intervals or imported base work.
Missing source, base or ending evidence is unavailable rather than a guessed baseline or an empty patch.
Interval bodies preserve selection and disclosure state, and earlier-checkpoint menus populate on demand.
The current interval appears first, starting from the latest accepted action's checkpoint. While its
disclosures are open, the existing worktree feed refreshes its sampled tree, with at most one automatic
read in flight. Stage transitions also refresh the current sample, including the final edits before a stop.
Copy samples a fresh immutable endpoint. History metadata is refreshed on stage changes
so a pending checkpoint is read again when its subsequent role begins; no display action creates a boundary.
Retained intervals and the total export remain accessible after worktree removal. The legacy worktree reader
is a fallback only when milestone cards are absent, so its controls never duplicate the primary card layout.

Terminal replay is paced by xterm's write-completion callback, including when an older worker sends
its entire record in one frame. The browser counts parsed bytes rather than enqueued bytes and finishes
pending writes before reconnecting, so it neither skips unseen output nor draws it twice. An interrupted
replay resumes even when no agent is live; a completed replay stays closed, and cursor refusals stay failed.
Updated workers also support bounded reads from that confirmed cursor. A large replay shows catch-up
progress rather than claiming the visible terminal has reached the live output. Small redraw frames share
bounded renderer writes, so replay does not schedule a separate callback for every old animation frame.
Renderer or cursor errors remain visible.

The run and rail distinguish a worker's update notice from a down-worker warning. The update notice
explains that current work continues while new steps wait for the replacement.

- **Nothing imports an entry point**, enforced by `tests/test_architecture.py`. That is what keeps argparse and console output out of the worker and the workbench.
- **The workbench holds no authoritative state (D29).** Reads are Temporal's, a worker's, the stack owner's or the optional Langfuse recorded-cost projection (D20). Its caches are disposable. Every write goes through `client` or `stack`; money never affects run decisions.
- **The workbench never manages its own process (D32).** Systemd runs it; it starts and stops the stack, and the stack never includes it.
- **A stop's answers are the ones it publishes (D6).** The page and the command line offer exactly the actions a stop publishes; the page owns their labels, colours and dialogs, the command line their shorthands and how each is typed, and neither keeps its own list.
- **Everything listens on `127.0.0.1`**, and the API and the terminal sockets accept only the page's token, from the page's own origin. The terminal sockets take that token in the handshake's own header, never in a URL.
- **Agent text reaches the page as terminal bytes or as text, never as markup** — a file's lines in the diff viewer too. What an agent writes in Markdown is drawn as Markdown all the same: the vendored markdown-it only parses it, with raw HTML off, and the page's `markdown.js` makes from its tokens only the elements it knows, every word set as text. A link opens only over http(s); any other is its words, its target on hover; an image is its words, so nothing agent text names is loaded. What is copied, a failure, an exact prompt and a raw record stay as written.
- **The page sends an agent only what the operator types and presses (D17).** A terminal emulator answers the queries in what it draws, including questions recorded when an agent's CLI started. Those answers are no key of the operator's and are never sent: they would land in the agent's own prompt as text, ahead of what the operator types there. An answer is known by its bytes alone, and a cursor's report from the top row is spelled exactly as F3 held with Shift, Alt or Ctrl is — so those chords are not sent either: a clean prompt is chosen over them. Binary read and resize controls are never agent keystrokes.

## Accepted decisions

An index. Each decision is written where the project's architecture states it, beside the
boundary or invariant it constrains: see
[the accepted decisions](../../../../docs/architecture/structure.md#accepted-decisions).
The invariants above name the ones that bind this package.

## Risks and technical debt

The page's token keeps other sites and other users out, not other processes of the same
user, which can read it (D28). The page is plain HTML, CSS and JavaScript with no build
step, which is deliberate; its vendored renderer, serialization addon and Markdown parser are pinned
by hand, each with its version, source and integrity in its `VERSION`.

Persistent screen restoration uses version-bound native continuation fields in addition to the serializer.
Upgrading either terminal dependency requires snapshot-format invalidation and the native continuation,
refresh and browser-restart checks. Browser storage is disposable and may be evicted; the worker record
remains the complete recovery source.
