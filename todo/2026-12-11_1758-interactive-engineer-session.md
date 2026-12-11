# Interactive engineer session

**Status** · REVIEW REQUIRED  
**Scope** · Workbench start and session controls, Temporal lifecycle, execution workspace, and native agent session  
**Stable documentation** · [Orchestra architecture](../docs/architecture/structure.md) and [operator guide](../docs/using.md)

## Contents

- [Goal and authority](#goal) · [Evidence and gap](#verified-evidence) · [Proposed design](#decision)
- [Implementation and verification](#implementation-tasks) · [Documentation and rollout](#documentation-plan)

## Goal

Open a repository or a selected worktree in the Workbench, talk directly to one agent over repeated turns, and pick the conversation back up after a disconnect. The operator directs the work, including research, explanation, review or coding, and closes the session. Use the same infrastructure as an automated run.

## Authority register

### Operator decisions

- **D1** Interactive mode is one operator and one engineer. The operator controls iteration and completion. Automated mode keeps its independent architect, staged iteration and completion rules. Reason given: interactive mode is the team's manual coding workflow.
- **D2** Interactive mode reuses Temporal, workers, PTY, repository selection, vendor sessions, settings and observability. The operator may pick a repository or worktree. Reason given: keep the extension small.
- **D3** Interactive mode starts with one default skill and short engineering instructions. Keep the GenosAI skills available. Invoke the read-only architect skill when architectural judgment is needed. Reason given: mandatory architectural judgment would conflict with ordinary implementation.
- **D4** Interactive execution has an explicit lifecycle that preserves automated flow invariants. Reason given: the automated validator requires independent review after engineering work.
- **D5** `architect` is the single default skill for Interactive. The session has no default implementation skill. Reason given: the agent may be used for research, explanation and other tasks. This selects the default in D3.

### Operator gates

- **Q1 [CLOSED by D5]** Which skill should be the single default for ordinary interactive work?

### Working assumptions

- **A1 [ACTIVE]** Start with the Workbench. Keep the existing CLI entry points for automated runs and reuse the application boundary for Interactive. A second interactive CLI entry point has no stated use case.
- **A2 [ACTIVE]** Use existing operator-owned checkouts and worktrees. Exclude working directories still owned by an automated run. Closing releases the session and leaves the directory and its edits with the operator.
- **A3 [ACTIVE]** Keep one native CLI process through successive turns while the host remains up. After process loss, resume the same vendor conversation explicitly. A dead PTY is re-created on resume and its prior output record remains readable.
- **A4 [ACTIVE]** Make the default skill available in a neutral session. Apply it when the operator invokes it or requests architectural judgment, as in D3. The session opening itself submits neither a review request nor an implementation request.

## Non-goals

Automatic review loops, orchestration-driven landing or worktree cleanup for Interactive, a separate terminal service, cross-host conversation migration, and concurrent use of one subscription account. A vendor CLI must already have the requested native skill installed on the selected host.

## Verified evidence

| Verified | Source and consequence |
| --- | --- |
| The existing flows describe an automated lifecycle. | [`flows.check`](../app/foundation/flows.py) requires `assess` after `plan` and `verify` after `build`. [Stage ownership](../app/foundation/stages.py) has no general engineer session action. [`FeatureRun._run`](../app/orchestration/workflow.py) validates the recorded flow, prepares the host and creates a dedicated worktree before its stage loop. A JSON flow alone cannot start this mode or relinquish that worktree ownership. |
| The terminal already handles interactive input, output recordings and reconnect. | [`Terminal` and `run_turn`](../app/agents/terminal.py) expose the reusable PTY. The turn runner begins from a known automation prompt and returns when its vendor completion matches. The UI [allocates terminals for both roles](../app/interfaces/workbench/static/terminals.js). A Workbench reload can reconnect to a live terminal. The native process still requires a host-lifecycle owner. |
| The execution host already resolves Git identity and native skills. | [`repos.select` and `resolve`](../app/workspace/repos.py) choose and validate the host. [`Activities.worktree_view`](../app/application/activities.py) compares host filesystem identity and Git common directories for worktree and skill queries. Reuse those checks. Automated preparation also expects a merge base, a worktree root and role skills, which are unnecessary as entry requirements for an existing workspace. |
| Current prompt and settings paths are stage-specific. | [`run_policy`](../app/application/settings.py) snapshots both roles and filters `stage_skills` by steps. The [automated engineer persona](../roles/engineer.md) expects an architect, a todo and a staged closeout. [Adapters](../app/agents/adapters/__init__.py) own catalog and invocation syntax. The [GenosAI architect skill](https://github.com/6r0m/GenosAI/blob/develop/agents/skills/architect/SKILL.md) scopes its work to read-only architectural judgment. |
| Several callers assume that any displayed run can own a worktree. | [`client.runs`](../app/application/client.py) filters by `WorkflowType = 'FeatureRun'`. The same client exposes review, reject and worktree removal. [Workbench controls](../app/interfaces/workbench/static/run.js) and the [start form](../app/interfaces/workbench/static/start.js) expect automated stages. A new workflow needs explicit listing, rendering and command capability handling. |

**Inference.** The durable workspace and vendor conversation can be reused. Native multi-turn launch, conversation identity capture, and recovery after worker loss still need proof for every provider and host advertised by Interactive. The current single-turn APIs alone do not prove that behavior.

## Current architecture and source of truth

[Automated flow validation and replay](../app/orchestration/docs/architecture/structure.md#invariants) own D13 and D25. The [agents contract](../app/agents/docs/architecture/structure.md) owns PTY containment and provider-native conversations. The [Orchestra architecture](../docs/architecture/structure.md) owns account sequencing (D10), worktree lifecycle (D24), target resolution (D26), and Git authority (D27). Langfuse remains optional under the same observability contract.

## Problem and root cause

The Workbench carries out a validated automation plan. Its live terminal is a view and input channel for a role inside that plan. It has no first-class lifetime for a human-directed, multi-turn engineer session on a workspace the operator already owns.

## Decision

Add one distinct Temporal workflow for Interactive and expose it as a mode in the existing New run surface. Take a start snapshot of the resolved target, selected workspace identity, engineer profile and Interactive default skill (D5). Present one agent terminal, session status and Close, with Resume available when an interruption left a known conversation. On close, finish terminal cleanup and retain workspace and conversation. Native turn completion feeds telemetry while a session stays open. Use native discovery and invocation for the default and other installed skills. The default supplies read-only architectural judgment within the conversation when called for (A4). The engineer profile governs tool permissions, and Automated retains its independent reviewer.

**Premise / KISS.** Temporal already owns the durable state and the target worker already owns the process. Add one workflow and its host activity contract, with zero new services, ports, databases or agent processes beyond the one requested engineer. Interactive gives up automatic review and merging (D1/D4). A distinct workflow avoids branching through automated setup, phase routing and final-gate code.

**Alternatives considered.** An explicit Interactive branch inside `FeatureRun` would inherit current listing and detail wiring but would broaden a replay-sensitive input and lifecycle with different workspace ownership. A detached terminal would save a workflow definition but would need another durable owner for start, close, recovery and visibility. A flow file alone is ruled out by the verified validator and workspace setup.

### Proposed short session prompt

> Follow repository instructions and match the operator's request. Research and explain from evidence. Use the architect skill for read-only architectural judgment. Make changes when asked, keep them focused, and verify affected behavior. Report results and gaps briefly. Leave Git staging, commits, merges and pushes to the operator.

Keep the session prompt and the operator's request distinct. Use native provider syntax when the default skill is invoked. Start and resume with the same neutral session contract. Resume an existing conversation without replaying its initial request (D3, D5, A4).

## Required invariants

1. Only a human starts or resumes an engineer process. Keep the existing account-sequencing boundary across modes (D10). Use bounded, single-attempt, heartbeating execution. A late cancellation or timeout can leave an activity alive briefly, so prove the earlier process is gone before a replacement starts. [Temporal activity failure and heartbeat behavior](https://docs.temporal.io/encyclopedia/detecting-activity-failures)
2. Resolve and revalidate the selected workspace on its target host. Reject stale, foreign or automated-owned worktree selections. Protect the same workspace against duplicate or competing starts, including alias paths. Existing edits and staged content must survive start, close and a refused request. Keep the existing Git environment guards. Report unexpected Git authority changes without attempting a rollback over operator state.
3. Temporal owns session state and the vendor owns conversation contents. Keep only the exact opaque provider reference needed for recovery. Browser reconnect attaches to the same terminal. Worker loss, expiry or native process exit leaves a visible interruption. Resume requires explicit operator action, the same provider and workspace, and a known session. A missing session refuses visibly.
4. Closing is idempotent and ends the contained process. Browser navigation is independent of Close. Reject, remove worktree, automatic merge, automated approval and revise are inapplicable to Interactive at the server boundary. Leave the existing flow validation, replay, review, closeout and merge gates intact.
5. Keep existing terminal authentication and origin checks. Retain the terminal record and optional observability without secrets, provider session IDs in public artifacts, or traces being required for operation. Reuse the current worker budget and graceful drain route. A live session can occupy a slot until Close or bounded expiry, and that reason must be visible.

## Implementation tasks

- [ ] Add the red cases below. Resolve the default through the existing native skill catalog for the selected provider and host (D5).
- [ ] Add the Interactive start, status, close and resume contract under orchestration and the application client. Register its workflow and activity with existing workers. Start from the chosen host and workspace, and verify both workflow and target worker capability before offering a usable session.
- [ ] Reuse repository selection, target-host worktree identity and native skill discovery. Add only workspace validation and ownership admission needed for an operator-selected directory. Carry the mode explicitly through the read model and refuse automated mutation routes before anything can touch a workspace.
- [ ] Reuse the contained PTY, authenticated socket, log record and provider profile. Give the interactive activity its own lifetime around the terminal primitive. Capture the precise vendor resume reference through supported adapter behavior and verify that earlier process ownership has ended. Reuse the existing observability hooks where compatible.
- [ ] Add mode selection to New run and render one agent terminal with working directory, status, Close and recovery. Reuse repository and skill pickers. Maintain the automated start path, listing pagination and fallback when a worker is down.
- [ ] Verify the actual host routes below, update the durable owners, and review the final diff with the existing automated replay corpus.

## Test-first and verification plan

| Case | Red evidence to capture | Green proof |
| --- | --- | --- |
| **Open and iterate** | The current Workbench cannot start an engineer session on an existing directory. The automated terminal's completion remains keyed to the injected stage prompt. | Through Workbench and real Temporal, start the engineer in the selected screen-visible checkout or worktree. A fake native CLI accepts two operator messages in the same process, sends a native completion for each, and never starts an architect or demands a workflow answer. Reload the page between messages and assert the live process and conversation are the same. |
| **Skill and prompt** | Automated snapshot uses two roles and stage bindings. Its engineer persona requires the architect-mediated lifecycle. | Prove the neutral prompt offers exactly the default in D5. An explainer or research request is delivered without an injected review or implementation command. An explicit architect request uses provider-native syntax and the read-only skill contract. Report an unavailable default and refuse its invocation visibly. Another installed skill remains callable. Verify instruction delivery independently of model obedience. |
| **Close and ownership** | Current review/removal handlers assume FeatureRun ownership and have no Interactive mode guard. | Start with dirty and staged sentinels. Close twice and assert the contained process is gone, workspace and Git state remain intact, and no landing or cleanup runs. Reject stale/foreign/automated-owned targets and forged automated mutation calls without writes. Concurrent duplicate starts and path aliases never open two processes on the same workspace. |
| **Recover and drain** | Current worker loss and turn finish follow stage outcomes; there is no Interactive resume contract. | Lose a worker mid-session, assert observable interruption and no automatic restart. Resume the precise saved vendor identity once after old process death. Repeat with a missing identity and verify refusal. Exercise Close while a worker is missing, expiry, graceful drain, and opt-out observability. |
| **Automated regression** | Existing flow validator independently rejects engineer-only stage lists. Existing history is the control. | Run `bash run-tests.sh tests.foundation.test_flows tests.orchestration.test_replay` and Windows equivalent if changing launch or paths. Prove an existing automated flow still reaches its independent review and merge gate through Workbench. Prove both modes list, paginate and recover with the worker down. |

Put deterministic tests beside their owners. Use the existing [host and PTY suite](../tests/README.md) with stand-ins, then run `bash run-tests.sh` and `powershell -NoProfile -ExecutionPolicy Bypass -File run-tests.ps1` serially. Run at least one Workbench-to-worker scenario on each claimed host. Reuse native adapter probes where present. Any vendor behavior requiring a real authenticated session needs separately authorized operator-run evidence.

## Documentation plan

Update the [orchestration lifecycle](../app/orchestration/docs/architecture/structure.md) for states and replay and the [agent contract](../app/agents/docs/architecture/structure.md) for PTY and vendor resume. Update the [operator guide](../docs/using.md) for workspace selection, skill setup, closing and recovery. Update the existing topology view if its connections change. The automated [flow documentation](../flows/README.md) should route to Interactive without describing its lifecycle again.

## Rollout and rollback

Register both worker capabilities before exposing Interactive in Workbench. Record a small history from the new workflow once the lifecycle is implemented. Before rolling workers back, stop taking new Interactive starts and close or drain existing interactive executions on compatible workers. Preserve workspace edits and vendor conversations during rollback.

## Completion criteria

The operator can start, direct, reconnect, resume and close one agent through the same Workbench on the advertised hosts. The default and neutral prompt follow D3 and D5, other installed skills remain callable, and a close or refusal never mutates protected Git state. The red/green cases, native host proof, automated histories and durable docs support the claimed scope.

## Review record

### 2026-12-11 · Initial investigation

- Recorded D1–D4 and opened Q1. The clean checkout showed no existing Interactive lifecycle.
- Baseline `bash run-tests.sh tests.foundation.test_flows tests.orchestration.test_replay` passed 20 tests. The replay suite includes a control that rejects an unpatched change. Native Interactive execution remains to be demonstrated.

### 2026-12-11 · Default skill clarified

- D5 added and Q1 closed. The plan records A4 and tests the neutral prompt alongside explicit skill use.
