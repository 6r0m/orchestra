# Using Orchestra

The Workbench is the surface; everything it does is also reachable from the command line, which is
what the tests, any automation and the Makefile use. The [command-line section](#the-command-line)
defines the `orchestrate` command used in this guide.

## Contents

- [First run](#first-run)
- [Workbench service](#the-workbench) and [stack controls](#the-stack)
- [Workbench views and decisions](#the-page), [Settings](#settings) and [optional team skills](#optional-team-skills)
- [Interactive sessions](#interactive-sessions)
- [Command-line examples](#the-command-line)
- [Troubleshooting](#where-to-look-when-something-is-wrong), [tracing](#the-optional-trace) and [ports](#the-port)

## First run

### Start the Workbench and workers

For Windows + WSL, use [WSL 2 with systemd](https://learn.microsoft.com/en-us/windows/wsl/systemd/)
and clone onto a Windows drive so both workers can open the checkout. In WSL, install Git, Make,
Docker with the Compose plugin, and the [uv release pinned by Orchestra](../pyproject.toml).
The Windows worker uses Git for Windows and uv at
`%USERPROFILE%\.local\bin\uv.exe`. Use the same pinned uv release on both hosts. Install and sign in
to the agent CLI you will use on the host where your run executes. For a Codex-only first run, install
the [Codex CLI](https://learn.chatgpt.com/docs/cli) in WSL and check the worker's login-shell path
with `bash -lc 'command -v codex'`.

Run these commands from WSL in the directory where you want the checkout.

```bash
git clone https://github.com/6r0m/orchestra.git
cd orchestra
docker compose version
systemctl --user is-system-running
cp .env.example .env
```

Set `TEMPORAL_DB_PASSWORD` in `.env` before the first start to use your own password for the local
Temporal database. Agent sign-in stays with each vendor CLI. The [optional trace](#the-optional-trace)
has its own credentials.

```bash
make workbench-install
```

Open `http://127.0.0.1:8390` and wait for **Stack** to show Temporal and both workers up. Workbench
installation, service lifetime and recovery are covered under [The Workbench](#the-workbench).

### Configure the first task

In **Settings**, choose a profile for each role using the CLIs installed on the target host. For a Codex-only
run, choose `codex-engineer` and `codex-architect`. Check that each profile's model is available on your
account and select **Apply**. Orchestra starts with built-in role and stage instructions. Teams can add
[optional skills](#optional-team-skills).

Give the first task a small, disposable Git repository with a commit. These commands create one in the
checkout's ignored `tmp/` directory, with a separate folder for its worktrees.

```bash
mkdir -p tmp
fixture=$(mktemp -d "$PWD/tmp/first-run.XXXXXX")
mkdir "$fixture/repository" "$fixture/worktrees"
git -C "$fixture/repository" init -b main
git -C "$fixture/repository" config user.name 'First run'
git -C "$fixture/repository" config user.email 'demo@localhost'
printf '# First run\n' > "$fixture/repository/README.md"
git -C "$fixture/repository" add README.md
git -C "$fixture/repository" commit -m 'Initial fixture'
printf '%s\n' "$fixture/repository" "$fixture/worktrees"
```

Open **Repositories** and select **Add repository**. Name it `first-run`, enter the first path as
**Repository path**, and choose **WSL** and the `main` base branch. Under **Advanced settings**, enter
the second path as **Worktree root**. Select **Save repository**.

### Start, review and finish

1. Open **New run**, choose `first-run` and its local `main` destination, and name the run `first-run`.
   Ask the engineer to add `greeting.txt` containing `Hello, Orchestra!` and verify its contents.
2. Select **Start run**. If Codex asks to review hooks, inspect them and answer in the role's terminal.
   The [run walkthrough](#the-page) explains what the hooks do and how to resume after a timeout.
3. The default `architect-plan` flow continues to Build when the plan review passes. At the final gate,
   inspect the changed file and approve **Merge** into the fixture's local `main`, or choose **Discard**.
   Choose `engineer-plan` in **New run** if you want to approve the plan before Build.

This calls the selected vendor and uses its quota. To exercise the Workbench with scripted agents,
run `make demo` from WSL while the stack is up. See the [demo guide](../tools/README.md) for its scope.

## The Workbench

A systemd user service in WSL, installed once from this checkout. Windows programs the service starts
run with the token WSL was started with, and the Windows worker — with every agent it runs — is never
started as an administrator: from an elevated WSL, its start goes through your desktop's shell, which
starts it as you.

```bash
make workbench-install    # render it for this checkout and its environment, enable it, start it
```

The Workbench starts with WSL and comes back if it fails. Starting its installed service also
initializes the stack in the background. The page stays available while Docker and Temporal come up
and the workers begin polling. **Stack** shows readiness. View startup results with
`journalctl --user -u orchestra-stack-init.service -b`.

The Workbench keeps running after your last WSL terminal closes
only while lingering is on for your WSL user — `loginctl show-user "$USER" -p Linger` says `yes`;
`sudo loginctl enable-linger "$USER"` turns it on, and the install warns while it is off.
`make workbench-start`, `workbench-stop`, `workbench-status` and `workbench-uninstall` are for its own
maintenance; everything else is done from the page.

## The stack

**Stack** in the top bar summarizes the health of Temporal, the WSL worker and the Windows worker.
Open it to read each part’s state and reach Start, Stop and Restart for each part or the whole stack.
A worker can be running before it starts polling, and reads as unknown when its process cannot be read.
The whole stack's Start shows
only while a part is down and every part can safely be started, and its Restart not while a part is
unknown, because both start every part. A part that is down raises a banner saying what it holds up,
with its Start when this side can start it; one whose state cannot be read says so and offers no Start.
Temporal starts before the workers and stops after them, and a part is reported up only once it is:
Temporal answering, a worker polling as its own process. Stopping a worker ends any agent at work on it
— its stage then waits for you to continue it — and removes at once what its stages left of their trace
settings; a merge or discard it is running may be cut off, and its run then waits at that step until the
step fails or times out — Force terminate ends it sooner. Stopping Temporal pauses every run; an agent
at work goes on, but if Temporal stays down longer than a role's heartbeat interval, its stage fails and
waits for you to continue it. Each stop asks first, in the page's own dialog, saying this. The same,
from a terminal:

```bash
make up         # start the stack, each part proven up
make check      # each part's state, and the Workbench's service
make down       # stop both workers, then Temporal; its data stays, and the Workbench keeps serving
make restart    # the whole stack; one part: orchestrate --stack restart temporal|wsl|windows
```

The stack outlives the terminal that started it. Once initialization finishes, `make down` leaves it
down until another stack or Workbench start. Services are exposed on loopback only.

## The page

The Workbench shows the next run to review or open when work is active. Use **New run** beside
**Stack** to start a task. The run list groups runs by repository within **Needs attention**, **Running**,
**Closed** and **Rejected**. Repository groups follow their newest run, with newest runs first within
each group. When the same repository name refers to different recorded paths, the group headings show
those paths. Each row shows the task, status and time. The run page shows its full
ID and worktree branch. A run ready to merge stays under **Needs attention** until you answer its
final gate. When the list is hidden, the Runs link shows how many runs need attention.

Open **Closed** or **Rejected** to see past runs, including whether a rejected run still needs cleanup.
Use **Load older runs** to read more of the retained history. The tab title counts runs that need you.
Each run’s link opens its detail view and can be used in a new tab. The centered chevron on the left
rail opens the run list from any Workbench view. Roomy windows open the list automatically, and
**Closed** starts expanded. On narrow screens **Run list** opens above the content and
closes when you choose a run. The arrow in the list and Escape both hide it.

### Interactive sessions

Choose **New run → Interactive**, then select a repository. The optional existing worktree path
must be a checkout of that repository and use the selected execution host's accessible paths.
Use the terminal to give the agent its first task. Interactive uses the configured engineer
profile and requires its native `architect` skill on the target host. Use that skill for read-only
architectural judgment. The rest of the session is directed by the operator.

Each start opens a separate conversation, including starts in the same checkout. Sequence use of
the same subscription account across conversations. Use **Resume session** to reopen a managed
conversation after its process ends or the worker restarts. Terminal history remains available
through the existing history link. Resume needs a recorded conversation or a startup the worker
can still verify. **Close session** ends the process and keeps the checkout and
conversation. The session's live process uses the configured role time limit and can be resumed
after expiry. Interrupted sessions appear under **Needs attention**.

Use Workbench New run and Resume to select a conversation. Pi cancels native `/new`, `/resume`,
`/fork` and `/clone` inside a managed terminal. When Claude Code or Codex reports a different
conversation through its native hook, Workbench ends that terminal and offers the recorded conversation
for Resume. A managed `pi-sot` session records the selected profile and passes it explicitly on Resume.
An earlier session without a recorded profile cannot start a replacement managed Pi process.

An automated run's worktree belongs to that run. Interactive accepts operator-owned checkouts.
Workbench and both applicable worker types must have Interactive support before startup.

### Run controls

In browsers with click-outside dismissal, clicking the dimmed page closes repository and skill pickers
and a repository editor with no unsaved changes. Confirmations and refusal notices use their buttons
or Escape. Clicks outside the editor leave unsaved changes and saves in progress in place.

If a vendor dialog waits in a live terminal, that run appears under **Needs attention**.
Open its terminal to answer or interrupt it. This is a terminal prompt, not a workflow stop; routine
agent questions are denied and real blockers reach the normal workflow stop. Only a Claude role
reports such a dialog, through its hooks, and in practice a Claude architect: a Claude engineer is
denied what it may not do rather than asked, and a Codex role never asks.

Codex runs a hook only once you have trusted it, and the orchestra's own two hooks are how a Codex turn ends. So
the first Codex turn on a host — and the first after a Codex update that asks again — stops at Codex's *Hooks need
review* in the role's terminal, before its prompt goes. Answer it there: *Review hooks* shows each one; the
orchestra's run `turn_hook.py`. Trust them, and every turn after asks nothing. The same review
comes up for any other hook new on that host — yours, a plugin's or the repository's. The orchestra never answers
it for you: Codex's *Trust all* would trust whatever waits. Left unanswered for two minutes, the step fails and
says what waits; Continue, and answer it in the terminal then. *Continue without trusting* leaves the turn unable
to end.

*New run* opens the start form. The **Repository** picker searches the names from `.orchestra/repos.json`
or the file named by `ORCHESTRA_REPOS`. It groups a name such as `work/platform/service` under
`work/platform` and shows which host runs it. Use **Add repository** to save an entry, or
**Use a repository path once…** for a single task. Give the path as WSL sees it (`/mnt/e/...` for a Windows drive).
Give the temporary Git branch and folder a meaningful **Run and worktree name** of 1–16 ASCII
letters or digits with internal hyphens, such as `terminal-cache`. The form previews the
complete name with its random suffix; it never shortens a name silently. The full task still reaches
both roles. Commit messages are separate: they describe the completed change and are proposed and edited
at the final Merge gate. Existing runs keep their original names and sessions.

The run page's **Task** field shows an eight-line preview for long descriptions. **Show full task** expands the original
text and **Show less** collapses it again; this changes only the display, not the instructions sent to roles.

The form shows the starting base and a **Preferred Merge destination** list of compatible local and cached
remote branches. This preference does not change the base the work starts from, authorize a push or freeze
the final destination. Review it again at the final gate. Use **Refresh destinations** if the last read failed
or belongs to another repository. Refreshing keeps the task and name.

**Add skills to instructions** opens repository and global skills from the selected execution host, grouped
by the agent that can use them. Choose a flow stage or the current request, select several checkboxes, and
add their exact references to the editable task. The same control appears with revision/guidance notes at
operator stops. These are operator-authored instructions, retained through the existing task and note
delivery to both roles; the picker neither changes global stage bindings nor grants permissions. Inspect
the inserted references and add your own instructions before sending. Cancel changes no task or note.
If the run or selected context changes while the picker is open, close and reopen it before adding skills.
Start uses the form as submitted; edits made while its checks run remain available for the next run.

The run follows the flow chosen in the Flow list, which shows its steps below. The shipped default,
`architect-plan`, starts with the architect's planning brief. The engineer turns it into an
implementation plan, and the run continues after reviews pass. `engineer-plan` starts with the
engineer and asks you to approve the assessed plan before building. `architect-research` also asks
you to approve the architect's brief. Orchestra lands the change after you confirm the final merge.
Choose a flow in New run or set one in Settings to preselect it for new runs. Each flow is a file in
[flows/](../flows/README.md), read again each time the list is opened, so a flow you add or edit there
shows at once; one that breaks a rule is listed with the reason and cannot be chosen. The one already
chosen, or named the default, stays chosen when its file breaks a rule or is gone — marked refused or
missing — so Start answers with the reason rather than starting another flow. A run keeps the flow it
started with. *Skip approvals* skips approvals scheduled before Merge. Blockers, exhausted review
budgets, failed stages and Merge still need your attention.

A start that is refused says why in a window that stays until you close it: refused by the Workbench at
once, or by the run's host before any work — its repository no git repository there, say, or an agent's
program or a stage's skill missing — when the run is listed under Closed as refused, its reason on its
page. The window comes to the tab the run was started from, while that tab stays open. A start the
Workbench did not confirm — it failed or timed out itself, or never answered — is said as not confirmed,
never as refused: the run may have been made, so check the list of runs before starting it again.

A run shows what it is — its repository, host, flow, run and branch, worktree, its plan once it has
one, when it started, and links to its Temporal and (if configured) Langfuse pages — its flow drawn
step by step with the one it is at, and what it is doing now and for how long: the agent at work and
its stage, or the answer it waits for. When a host's worker it needs is down it says it is blocked by
it, with that worker's Start beside it. A run whose worker is down is still shown.

When a run waits for you, its decision comes first, with what to judge it by: the brief at a research's
approval, the architect's assessment and the plan at a plan's, the architect's verification and the
change at the final gate, the blocker or the last finding, or the failure, whole, to copy.

At an approval your note goes with either answer. With *Revise*, it is what should change, for another round of
the same work. With *Approve* — the button then reads *Approve with note* — the run goes on, and the note goes
with it to the next step: the engineer building an approved plan reads it as your guidance, and so does the
architect verifying that build. Accepted notes remain available in later rounds and phases, together with
their original phase and recipient, so a reviewer summary cannot replace your requirements.
If a new note exceeds the [aggregate retained-note budget](../app/orchestration/docs/architecture/structure.md#invariants),
the answer is refused and the run stays at its stop. Shorten the new note or start a separate run;
earlier accepted notes are kept whole. The budget includes JSON escaping and provenance, so it is not
a character count. Older runs already over budget preserve their notes and still accept note-free answers.
An approval that ends the run has
no next step, so it takes no note; nor does one in a run started before approvals took notes. There Approve
stays *Approve*, and a note written beside it is not sent: the page says so, and you clear it or Revise with it.

When revising, distinguish your decisions from quoted review advice: for example, "Adopt these public
names; evaluate the quoted review against the remaining decisions." Each review must account for the
material requests and identify anything refuted or unresolved. A genuine decision conflict should return
to you as a blocker. A PASS does not prove that a model followed every instruction; inspect its evidence
before merging.

If guidance is refused because the workflow worker cannot preserve original notes, gracefully reload
the workers and reload the Workbench service to load its shared client, using the existing stack and
Workbench controls above. WSL itself stays running. The next accepted answer activates preservation for
that run, including earlier accepted notes recovered from Temporal history; it does not rerun old turns.
Long retained guidance automatically uses references to accepted Temporal answers and the existing prompt
attachments. It is not limited to the inline allowance for all notes combined. Both roles still receive
the exact accepted originals. Individual requests and reference metadata remain bounded; an oversized
request is refused without changing the stop or earlier notes. Guidance recorded before this transport
was available is preserved and can migrate with the next supported answer.

If a role step reports that `run_role_with_operator_context` or `run_role_with_operator_history` is not registered, gracefully reload that
run's target worker and press Continue. That refusal starts no agent and spends no model quota.

A blocker, or rounds run out, comes from the architect's review of the engineer's work, and only you can say
whom your guidance is for, so it takes it either way. *Guide the engineer* sends your note to the engineer, whose
work goes on with it, and the architect then judges what it does with it. *Guide the architect* sends it to the
architect, which judges the work as it stands again with it — say, when it misread the work, or the engineer
has already changed it while you talked — and the engineer takes no turn first.

You may settle such a stop in a terminal first, with either agent. What the one you talked with last answered
you there is then shown on the stop, to be sent with one press, as your guidance, to either of them — *Send to
the engineer* or *Send to the architect*, the one you did not talk with first: the one you talked with keeps the
talk in its own session. Nothing moves until you press, and a press sends exactly the words shown.

Before handing a build to the architect, the engineer must retain what is needed to resume unfinished
work: sanitized incident observations, fixtures and reusable tools, with an index, provenance, limitations
and continuation instructions. Use a folder beside the todo with the same stem, such as
`todo/incident.md` and `todo/incident/README.md`, or reuse an existing tracked stable owner.
The todo links to those materials with repository-relative paths. Required files must be unignored and
included in Git's normal snapshot; an ignored `tmp/` directory or a terminal is insufficient.
The architect checks actual files and Git inclusion before PASS. Missing essential material remains a
finding or blocker. Raw transcripts, secrets, private data and bulk generated logs do not belong in a
public evidence bundle. No general archive of completed-task temporary files is created. Keep bundle links
internal; identify other repository owners by explicit repository-root paths so parking preserves the handoff.

At the final gate the change is the one the engineer's closeout left, exactly what Merge commits.
For new named runs, **Todo outcome** shows the proposed frozen disposition, resulting path, remaining work and
reason, pending Merge approval. Only `MERGED` labels it landed; `DISCARDED` labels it a discarded proposal
with no todo outcome landed. CLI and retained history use the same distinction.
**Active** keeps unfinished work in place; **Parked** records a blocker and resumption condition;
**Backlog** preserves deliberately deferred steps. **Completed** moves only finished work to the
repository's done location, or deletes it where that is the convention. Merging an increment does not
complete its larger todo or waive pending criteria; the confirmation repeats that distinction.
Unfinished closeout preserves the whole verified todo, optionally prepending a short status note.
Its declared remaining-work summary must be in that file, either in existing criteria or a continuation
note, so it survives Merge and eventual workflow-history expiry.
Old unversioned runs keep their completed-only closeout contract; they are not migrated automatically.
Repository entries can override or disable parked/backlog destinations with `todo_parked_dir` and
`todo_backlog_dir`; otherwise they are subdirectories of `todo_dir`.

The architect did not judge the closeout, which may touch only the assigned todo's exact source and
destination, move its reviewed companion files unchanged, and edit the documents the repository names
(`closeout_docs` in its entry in `.orchestra/repos.json`; the todo and unchanged companion alone when it
names none). Other todos stay protected. Its
turn in the history opens what it changed since the architect's verification. A revise undoes it
before its role's turn, restoring the actual verified todo location. If the base branch moved while the
run built, it was brought into the worktree
and judged before this gate, so what you read is the change on the base as it is. Merge lands it on
the selected compatible destination: initially the repository's own branch, or — where its entry names
the `remote` its base lives on — that remote's. **Land on** lists existing branches containing the verified
base. Local choices push nothing. Remote choices require endpoint and pre-push evidence captured before
the agents ran; an older run without it cannot silently gain a new remote. Previewed remote refs are cached,
and the selected remote is fetched and checked again before landing. Review the single **Commit message**
and edit it as needed; if the agent proposal is unavailable, enter it here without another model turn.
The first line is the subject, up to 94 characters, followed by optional details. The merge subject is
generated as `Merge <subject>` and previewed beneath the editor; details stay in the change commit.
If destination discovery fails, use **Retry destinations** once the worker is available. Returning to the
same final gate reads destinations again. Your unsent message stays available across both actions until
you reload the page or the run leaves that gate.
The confirmation names the exact destination and messages. Git identity must be configured in the intended
repository before committing; Orchestra never invents it or changes global Git settings. A failed attempt
keeps its target/messages on Continue; revise the change before retargeting. The selected push runs the
repository's own pre-push hook on the commit being landed, and what the hook refuses lands nothing: the
gate says why, in the hook's words. A hook changed or taken out since the run began lands nothing
either — put it back as it was, or stop the run and begin again. Should the base have moved again since
you were shown the gate, Merge lands your change on it as git merges the two — the same change, on the
base as it is, with no turn of a role and no second gate; the run's history says it was merged so. Git's
merge is no proof the two work together: nothing reads or tests the merged tree before it lands, as
with any merge git makes by itself. Where git finds a conflict, Merge lands nothing; the run brings the
base in, its engineer resolves the conflict, its architect judges the result, and it comes back to
you. A base that was rewound or rewritten under the run is never brought in: the run stops there and says so,
for you to continue once the base is as it was, or to stop the run and begin from the base as it is. Its
answers are the stop's own, as buttons. The note is labelled with the answers it is sent with, and a
note typed for a stop stays while you look at other runs; an answer the workflow refuses is said
beside what it concerns, and a merge or a discard asks first.

What an agent wrote reads as the Markdown it wrote — headings, lists, tables, code, emphasis — in a decision, in a
turn's history and in the parts of its prompt. A link opens only on the web, in a tab of its own; a path on the
agent's host stays its words, the path shown when you point at it; an image is its words, never loaded. Copy copies
the text as written, and a failure, the exact prompt and the raw record stay as written too.

The run's change sits under what it is doing now, below the decision when a decision judges it.
**Change** starts collapsed with its milestone count, or its file count when milestones are absent.
Updates and Refresh preserve your open or closed choice; opening another run starts collapsed again.
Expand it to review the milestone cards and export patches described below. Each turn's own change
also stays in the history. A missing or unreadable snapshot is unavailable rather than an empty change.

Both roles' terminals follow, the one at work open and an idle one closed until you open it. Each is the
vendor's own CLI: press Esc to interrupt a working agent — or *Pause*, at the top, which presses it for you —
and type to steer it. Its agent gets what you type and press and nothing of the page's own; the one thing
given up for that is F3 held with Shift, Alt or Ctrl, which a terminal spells exactly as one of its own
answers and the page therefore does not send. What you read in one is
never drawn again under you: after its worker restarts it keeps its record until its role's next turn,
which it then adds to. A terminal holds the whole session, including whatever you typed during a turn.

Large terminal histories show catch-up progress while replaying, then live output. Reconnecting keeps
the output already drawn. Viewing an open or waiting run warms both role displays even when their panels
are collapsed, so the next role can show its parsed tail without starting replay at the switch.
Navigating between open or waiting runs keeps a bounded cache of parsed screens;
returning shows the tail and reads only new bytes. Cached runs you navigate away from have no live socket.
Committed screen snapshots also survive refresh and browser reopening on the same Workbench address and
browser profile, resuming from the saved parsed position rather than replaying the entire recording.
Confirmed run closure clears them, including closure discovered when you return after being away.
Cache pressure can evict older screens. Missing, incompatible or unreadable snapshots fall back to the
recording; a storage failure is shown beside the terminal. Unsaved recent output may need a short replay.
This browser cache does not keep the agent's CLI initialized.

A worker marked *draining* is updating: its current work continues, and new
steps wait for its replacement. This is an update notice, not a down-worker warning. An agent command
that pipes its output through `tail` can still stay quiet until that command finishes.

If a role loses track of its instructions, Pause it and ask it to re-read the applicable `AGENTS.md`,
its current stage's skill if one is bound, and the approved todo, inspect the existing diff and verification evidence,
then continue the current stage while preserving completed work. The latest controller prompt is
available under that turn's *Received* history. Resuming a conversation retains history, but compaction
can summarize earlier details. Each new role invocation refreshes its current contract; Pi also keeps
that contract in a native system section during a long turn. These measures preserve context delivery,
not proof of model compliance. No WSL restart or new session is needed for this recovery.

If closeout reports that its saved todo path is missing after an approved rename, adopt the filename
already present in the architect's verified tree:

```bash
orchestrate --adopt-todo-name <run-id> concise-change.md
```

This updates the saved path while keeping the run paused. It does not move files or start an agent;
the old name must be absent from the verified tree and the selected active or finished name present. After checking the
updated Plan path, press **Continue** to run closeout again in the existing session. The usual model
usage applies to that continued turn. There is no need to repeat the build or verification.

A terminal is drawn to fit its box, all 160 columns of it, so in a narrow window its text is small. *Maximize*,
beside its name, fills the window with it, as a console window does: its text is drawn as large as the columns
allow across, and the agent's own terminal takes as many rows as fill the window down — on a portrait display,
about three times its usual 48. Every page watching it draws those rows too, and the role's next turns start at
them, until *Restore* puts back 48; Esc still reaches the agent. Scroll back through the session with the wheel or by dragging its scrollbar — Codex too,
which draws inline as Claude does, and shows its session's history again each time a turn resumes it. Select text
and press Ctrl+C to copy it, say into your guidance; with nothing selected, Ctrl+C goes to the agent, as in any
terminal.

The **↗** link beside each terminal opens that role's **full terminal history** in a separate window.
It replays the existing recording from the first interaction and freezes at the endpoint captured when opened.
It has no agent input or live updates, and window sizing changes only the viewer. **Beginning** and **End**
navigate its scrollback. The archive preserves scrollback clears so earlier turns remain readable; CLI redraws
may repeat output. Refresh captures a new endpoint and restores any compatible full-history cache before
reading newer bytes. Archive and live screens have separate cache identities within the same storage bounds;
closure removes both. If the full screen exceeds the cache allowance, it remains viewable but reopening
replays the recording; this does not disable live-screen caching. The archive also has separate recording
and row limits to bound rendering work. If exceeded, it reports that complete history cannot be shown;
the original recording stays on its host, and the live terminal remains available. The live terminal
retains its smaller recent-scrollback buffer.

**Change** lists milestone cards newest first. Each card compares only with the preceding checkpoint,
starting at the run's original point for milestone 1. Its header names that baseline and the accepted action.
The card name identifies the action that opened the interval, such as **After revision to engineer**.
The badge names the user action that closed it, or **Current** while it remains open. The role summary
and **Completed role turns** show which engineer/architect stages ran, with their exact rounds and episodes;
the current step is shown separately. Missing iteration context is labelled rather than guessed.
**Copy milestone** copies that exact interval, with snapshot labels and its full patch. Each accepted approval,
revision, guidance or Continue closes an interval; copying or terminal typing creates none.
The snapshot is captured before the next role starts: changes after your previous accepted action belong
to **Current** until your next accepted action saves that interval's endpoint.

**Copy all changes**, above the cards, copies this worktree's change against its working base.
It excludes changes already present in that base and never reads another checkout's uncommitted edits.
It never concatenates milestone patches: a file added and then removed disappears from the total. After
cleanup it compares the retained final snapshot with its recorded base. Missing snapshot/base evidence
is unavailable rather than inferred from another checkout or an older starting point.

The **Current** card starts after your latest accepted answer. Its file list refreshes while open; copying
samples a fresh immutable endpoint. Those files are not independently verified. A stage or base transition
during an interval read asks you to refresh. **Compare with an earlier checkpoint** exposes optional larger
ranges without changing the card's normal baseline. A base update between checkpoints does not block
comparison: Git first brings the previous snapshot onto the newer base without changing your files,
then shows only the interval's worktree changes. Incoming base changes are excluded. If Git cannot align
overlapping changes safely, the milestone says so; **Copy all changes** remains available. A base or stage
change during a live read invalidates that sample. Missing captures remain explicitly unavailable.
Existing runs gain exact boundaries from future supported answers,
not retroactively. Open a file for line-by-line changes; long file lists and copied patches read their
remaining pages from the same immutable snapshot.
Snapshots survive ordinary worktree cleanup and use disk until explicitly released through the
[run-scoped retention procedure](../app/workspace/docs/architecture/structure.md#review-snapshot-retention).

The history is the run as a transcript, phase by phase: each completed turn a row — its role, stage,
round, verdict, how long it ran from when a worker took it, and when — and your answers rows of their own
between them, in the phase of the step they answered, with your words and when the run took them — an answer
with words folded to their first line, as a turn is, and opened with a click. Open a turn to see what it received
and what it produced. *Received*
is the turn's own new prompt — the vendor keeps the conversation before it in its session — in the parts
it was built from: the stage's skill, the task, the run's saved persona and current-stage instructions
on every invocation, and what it was handed, such as the research brief to check, the
findings to address or your guidance; the exact prompt is beside them, to copy. A turn whose parts were
not recorded shows its exact prompt alone. *Produced* is its answer as the run kept it — the brief, the
plan's account, the verdict and findings — said once: what the decision above shows is pointed to, not
repeated, and said again in the turn once the decision moves on. An engineer's turn adds *Change since the previous review*: the files between the tree the
review before it judged, or the worktree's last commit, and the tree the review after it judged, each
opening in the same viewer. The worktree is live, so that is what the review judged, not proof of who
wrote each line. After a PATCH, a turn's change is only what that turn changed in answer to it. A review
records its tree only when the worktree did not move while it judged; where one between two engineer turns
recorded none, the two cannot be told apart, so their change is shown once, on the later turn, which says
so, and the earlier one points to it; a tree git has since pruned is said gone. A run that has landed, or
whose worktree was discarded or removed, still shows what each turn changed: those trees are read from the
repository for as long as git keeps them. A turn
retried in a fresh session, its first one lost, shows each attempt; a failed attempt's retry from before
you pressed Continue stays in the local logs but is not shown as the new turn's. A local record that has
been removed is reported as unavailable.

A run's own controls are a strip at the top of its page, named by the run's id, and stay there while the
page scrolls. While a role works, *Pause* is first: it presses Esc in that role's terminal for you, opens
the terminal and leaves the keyboard in it, so you type and press Enter with no click. It is an interrupt,
not a freeze — what you type steers the turn, the run moves on once the agent has answered it, and the
turn's time limit keeps running — and the run itself is told nothing, so its row still says the role works.
*Stop run* and *Reject* follow, quiet while the run waits for you, where nothing runs on its host. *Stop
run* ends a run from whatever it is doing — an agent at work, a stop waiting, a failed stage, the final
gate, a host whose worker is down — and keeps its worktree and branch as they are; a stopped run does not
start again. *Reject* ends it the same way and then deletes its worktree and branch, asked once: the run
ends `REJECTED`, its history stays, and its page says how far the cleanup got. Where its host's worker is
down or git refuses, the run is rejected all the same and says its cleanup is required, with *Remove
worktree and branch* beside it. Where the run has not closed by the time Reject stops waiting for it — its
own worker down, or its host still busy — Reject says it is still stopping and that nothing was removed;
once it has closed as rejected, it says its cleanup is required. A merge or discard already running is let
finish first, and decides how the run ends — as *Force terminate* does, pressed while a Reject waits for its
run to close. The line a Reject leaves beside the buttons then names that ending, never "rejected", and still
says, apart from it, what came of the run's worktree and branch. While a run works, *Force terminate* is offered too — a run whose status cannot be read is shown
working — and while a run is stopping it is the only one. It is for a run a Stop cannot finish: it closes
the run at once with no cleanup, but cannot stop what the run's host is already doing — a worktree's
creation, a merge or a discard already running goes on and may still change the repository — and its
confirmation says so.

A run that closed keeping its worktree and branch — stopped, force-terminated, ended `DONE` by a flow
with no build, or closed any other way short of a merge or a discard — says so at the top of its page; look at
its change, then *Remove worktree and branch*, in the same strip,
confirmed, deletes them through its host's own git as a discard would. It is refused while a merge
or discard of that run still runs on its host, and when git itself refuses, the page says why.

### Repositories

**Repositories** shares the picker with **New run**. Choose **Add repository** or **Edit** to set the
path, execution host and base branch. Automatic fields show their detected values when available.
**Advanced settings** groups Git and execution, todo lifecycle and closeout permissions. Blank
todo fields use the defaults shown. **Delete completed todo files** explicitly changes what happens
to a todo on completion.
Save checks the repository on its execution host. **Remove from list** removes only its saved entry.
Previously started runs keep their recorded repository and host. A list named by `ORCHESTRA_REPOS`
or linked from another location is managed outside the Workbench. For file-based setup, see the
[descriptor example](../.orchestra/repos.example.json).

Choosing a saved repository reads its worktrees immediately. For an unlisted repository, enter its path and choose
**Load worktrees**. Use **Refresh** to reread the selected repository. The base checkout appears
separately. Additional worktrees show their Git state and a copyable path. A run link requires the
displayed path and execution worker to match the run's recorded worktree. **Remove** appears for eligible
worktrees and requires confirmation. When Git reports a Windows path with different letter case, the
execution worker checks that both spellings point to the same directory.

### Settings

**Workflow defaults** shows the default flow above the role workspace. Open it to edit the flow, review
budgets or turn limit. The question marks beside the round columns explain when each budget applies.
In **Roles**, choose a profile and edit its model, reasoning effort and launcher where supported. **Edit** shows
all fields that runtime supports. **Save** returns the edits to Settings, where **Apply** writes them to disk.
Use **+** to configure, add and select a profile.
When adding a profile, **Advanced profile options** contains provider and launcher overrides where supported.
Choose **Browse other profiles…** in the Agent profile picker to select, edit or restore a profile.
**Use shared profile values** restores the profile's shared settings when available. Edits to a profile
used by both roles affect both on new runs.

**Stage skills** shows what each stage uses and the installed skills you can add. Select an available
skill or enter a name for another execution host. Click an active tag to remove it. Under **Instructions**,
choose **Preview** beside an item to open that part of the editor. The question mark explains when the
instructions apply. **Use persona file** restores file-based instructions for the selected role.
**Save to draft** keeps edits until you apply Settings.
A run snapshots the effective settings when it starts. The page reads the settings files
each time it loads, so a default edited in `.orchestra/settings.json` shows at the next reload, with no
restart.

To switch a paused existing run to the current engineer profile and turn limit, run
`orchestrate --use-engineer-defaults <run-id>`. This is explicit: changing Settings alone still affects
new runs only. The command keeps the run paused, preserves its worktree and architect session, and
starts a fresh engineer conversation on the next turn if its profile changed. Its existing persona
stays with the run. The Workbench's run facts show the effective engineer and per-turn limit.
Then use the stop's normal answer, such as Continue for a failed step, when ready to resume.

The role's **Workspace access** disclosure describes what holds it to its limits.
Codex is held by its own sandbox, which the operating system enforces: a read-only role cannot write, and
a writing one cannot write outside its worktree — which also keeps a tool whose cache or environment lies
elsewhere, such as this repository's test runner, from running in its turn. Claude Code is held by its own
rules alone: its file edits stay in the worktree, and what a command it runs may reach is what that host's
Claude settings allow. Those settings' own permission rules and hooks hold a role's turn as they hold any
session of yours there, so a guard you keep in them — one that refuses a recursive delete outside the
working folder, say — stands under a run's engineer too.

Apply writes only changed values to `.orchestra/settings.local.json`, so a fresh Workbench read keeps
them and unrelated hand-written local members survive. **Revert** in a section stages a return to its
shared defaults. **Apply** saves the draft. Model identifiers and efforts pass to the vendor CLI as configured.

Review budgets show the normal count plus the **After reflection** count as each phase's maximum (the
settings file calls the second value `extended`). After a non-`PASS` at the normal boundary, if the
second count is greater than zero, the engineer and architect each receive one code-owned convergence
reflection on their next turn; the loop then continues through the remaining budget. `BLOCKER` stops
immediately, and a non-`PASS` at the combined limit waits for operator guidance.

The **After normal rounds** and **Final round** previews show the built-in instructions
beside the editor. Optional additions follow the built-in guidance, which always applies.
Additions are shared by Plan and Build and
limited to 4,096 combined UTF-8 bytes. At exhaustion, the engineer gives the architect a factual
handoff in its final message. The architect's final feedback separates both roles' contributions,
explains why the phase did not converge with evidence, lists unresolved or disputed findings, and
states any operator decision needed.

#### Optional team skills

Install your team's skills where the selected agent CLI can find them on the host that runs the task.
In **Settings**, add skills in order for each stage you want to configure, then select **Apply**.
The first skill leads the prompt. The prompt asks the agent to read each supporting skill's `SKILL.md`
in order, using the run's worktree for repository-local discovery. The target worker checks the binding
before creating a worktree and checks the active stack again in the worktree before launching each turn.
Empty stages use built-in instructions. Saved settings accept a single skill name or an ordered array,
such as `"verify": ["review-code", "check-evidence"]` when both skills are installed.
Before using ordered stacks after upgrading, run `make reload` to update the execution workers after
their current activities finish.

To use GenosAI's approach, install its three skills using the [GenosAI skills guide](https://github.com/6r0m/GenosAI/tree/develop/agents#skills).
Choose these skills in **Settings**, or merge the example's `stage_skills` entries into
`.orchestra/settings.local.json` alongside your other settings.

```json
{
  "stage_skills": {
    "research": "architect",
    "plan": "investigate-change",
    "assess": "architect",
    "build": "implement-approved-change",
    "verify": "architect"
  }
}
```

## The command line

```bash
# this checkout's own environment, on this host's disk
export UV_PROJECT_ENVIRONMENT="$(uv run --no-project --managed-python --python 3.13 python app/foundation/envpath.py "$PWD")"
orchestrate() { uv run --locked python -m app.interfaces.cli "$@"; }

orchestrate --name first-run --repo first-run "<task>" # use the disposable repository from the first-run guide
orchestrate --name fix-webapp --repo work/webapp "<task>" # use a saved repository
orchestrate --name research --flow architect-research "<task>" # select a different flow
orchestrate --resume <run-id> --answer yes  # answer the current stop
orchestrate --continue <run-id>             # rerun a failed stage after fixing its cause
orchestrate --stop <run-id>                 # end the run and keep its worktree and branch
orchestrate --force-terminate <run-id>      # end a run that cannot stop gracefully
orchestrate --show <run-id>                 # the stage table and the architect's words
orchestrate --worktrees --repo work/webapp  # list worktrees and their merge state
```

Each stop prints what it asks and the answers it takes: `yes`, `yes <note for the next stage>` or
`revise <feedback>` at an approval — the plan's, with its summary, or the research's, with its brief; your guidance at a blocker or an
exhausted budget — for the engineer, or `guide architect <your guidance>` for the architect; `continue` after a
failed stage. A build that could not meet one of its plan's
completion criteria comes to you as such a blocker, naming the criterion: only your guidance sets one
aside, the engineer writes it into the todo as your decision, and the final gate shows it there. `--auto-proceed` skips the approvals, as the page's
*skip approvals* does. A run whose flow has no build ends `DONE`, keeping its worktree. At
`READY_FOR_HUMAN` — after the engineer's closeout, in a flow that has one — the run waits for `merge`,
`revise engineer <feedback>`, `revise architect <feedback>`, or `discard` with `--confirm`. `--stop` ends a run at any of them. Nothing is committed,
merged or removed before your `merge` or `discard`. A run waiting at a stop waits indefinitely, and
any process may answer it.

## Where to look when something is wrong

| to answer | read |
|---|---|
| what a run is doing now, and what it did | the workbench; the lines the CLI prints as it follows a run; the Temporal web UI on `http://localhost:8080`, namespace `orchestration`; `--show <run-id>` |
| what an agent showed in its terminal, turn after turn | the run's terminals in the page; afterwards `tmp/orchestration/<run-id>/terminals/<role>.out`, replayed there |
| raw evidence of one stage | `tmp/orchestration/<run-id>/logs/<stage>-e<episode>-<attempt>.{prompt,out,err,events}` |
| what a role actually said and did, in full | that role's own session store, kept by the vendor CLI on the host it ran on |
| a run's history across rounds, and how runs go over time | Langfuse, when it is configured — see below |

## The optional trace

With `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env`, each run writes a work item: its
phases, every role turn with the verdict and feedback, each stop and answer, and the final diff.
Without them a run behaves identically and records nothing. The Workbench optionally reads recorded
costs for display; no workflow decision depends on them. What the rows promise is in
[architecture/trace-contract.md](architecture/trace-contract.md).

Under a run's title, **Run elapsed**, **Role time** and **Recorded USD** show its timing and recorded
spend. Expand **Time and cost by role & iteration** for every role attempt, including failures and
unknown starts. The browser tab also keeps the amount visible. `≈` means estimated; `partial` means
some recorded requests are unpriced, an upload reported degradation or the trace read is truncated.
`API-equivalent` identifies a Standard API reference valuation, including the Codex model's long-context
rate; it does not measure subscription charges. Billing coverage remains unknown
even when every observed request has a price: this is a recorded subtotal, not an invoice. Usage may
arrive after a turn ends; costs refresh separately, and a store outage leaves the last amount marked
stale while the run's controls continue to work.

A self-hosted Langfuse keeps its traces in ClickHouse, whose own system logs can grow far past them — on one
such stack 8 GB of them beside 38 MB of traces, and ClickHouse kept busy merging them. Langfuse reads none of
`trace_log`, `text_log`, `metric_log`, `asynchronous_metric_log`, `opentelemetry_span_log` or `latency_log`;
[its FAQ](https://langfuse.com/faq/all/reduce-clickhouse-disk-size) shows how to switch them off in ClickHouse's
`config.d`. Turning a log off leaves its old table: drop that once the setting is seen to hold.

## The port

The workbench's port is `workbench_port` in `.orchestra/settings.json`. It has to be free on *both* sides on a
Windows + WSL machine: a Windows process listening on the same loopback port takes the connection
before WSL's forwarding does, and the page then never loads in a Windows browser. `netstat -ano |
findstr :<port>` on Windows names the holder. The default avoids the ports Unreal Editor uses, which
is the collision that prompted the rule.
