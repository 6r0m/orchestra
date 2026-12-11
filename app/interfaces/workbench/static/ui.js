// What every part of the page draws with, and the words it says a run's state in. Agent and run text is
// only ever set as text, never as markup.

export const $ = (id) => document.getElementById(id);

export function setDialogDismissal(dialog, protect) {
  dialog.setAttribute("closedby", protect ? "closerequest" : "any");
}

export function showReading(id, pending) {
  const bar = $(id);
  bar.hidden = !pending;
  bar.parentElement.setAttribute("aria-busy", String(pending));
}

export function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

// An identifier, a path or a name that is not prose: never translated, and in the code face.
export function code(text) {
  const node = el("code", text);
  node.translate = false;
  return node;
}

// The stack's parts by name: Temporal, and each host's worker.
export const PARTS = { temporal: "Temporal", wsl: "WSL worker", windows: "Windows worker" };

// Whether `node` last drew `value`: a part is drawn again only when what it shows has changed, so a
// selection, focus, an open disclosure and a scroll position survive a read that brought nothing new.
export function unchanged(node, value) {
  const drawn = JSON.stringify(value);
  if (node.dataset.drew === drawn) return true;
  node.dataset.drew = drawn;
  return false;
}

// The rest of the page reads again after one of its writes.
export function wrote() {
  document.dispatchEvent(new Event("workbench:wrote"));
}

// ---- times, each in the reader's own locale ---------------------------------------------------

const lasting = typeof Intl.DurationFormat === "function"
  ? new Intl.DurationFormat(undefined, { style: "short" }) : null;
const relative = new Intl.RelativeTimeFormat(undefined, { numeric: "auto", style: "short" });
const hourMinute = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
const dayHourMinute = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "2-digit",
  minute: "2-digit" });

function seconds(iso) {
  return Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 1000));
}

// `s` seconds said: "42 sec", "12 min", "1 hr, 5 min".
function spoken(s) {
  const parts = s < 60 ? { seconds: Math.max(1, s) } : s < 3600 ? { minutes: Math.floor(s / 60) }
    : { hours: Math.floor(s / 3600), minutes: Math.floor(s / 60) % 60 };
  if (lasting) return lasting.format(parts);
  return Object.entries(parts).map(([unit, n]) => n + " " + unit.slice(0, 3)).join(" ");
}

// How long since `iso`.
export function duration(iso) {
  const s = seconds(iso);
  return Number.isNaN(s) ? "" : spoken(s);
}

// How long from `start` to `end`.
export function lasted(start, end) {
  const s = Math.max(0, Math.round((Date.parse(end) - Date.parse(start)) / 1000));
  return Number.isNaN(s) ? "" : spoken(s);
}

// When `iso` was, from now: "4 hr. ago".
export function ago(iso) {
  const s = seconds(iso);
  if (Number.isNaN(s)) return "";
  if (s < 60) return relative.format(-s, "second");
  if (s < 3600) return relative.format(-Math.floor(s / 60), "minute");
  if (s < 86400) return relative.format(-Math.floor(s / 3600), "hour");
  return relative.format(-Math.floor(s / 86400), "day");
}

// The clock time of `iso`, with its day when that is not today.
export function at(iso) {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return "";
  return (when.toDateString() === new Date().toDateString() ? hourMinute : dayHourMinute).format(when);
}

// A time the page keeps current itself: `tick` rewrites its text, and no part is drawn again for it.
export function clock(iso, mode) {
  const node = el("span", mode === "ago" ? ago(iso) : duration(iso), "clock");
  node.dataset.since = iso;
  node.dataset.clock = mode || "for";
  return node;
}

export function tick() {
  for (const node of document.querySelectorAll("[data-since]")) {
    node.textContent = node.dataset.clock === "ago" ? ago(node.dataset.since) : duration(node.dataset.since);
  }
}

// ---- small controls ---------------------------------------------------------------------------

// The result of the operator's own action: said in its status line, or — refused — as an alert beside it.
export function report(line, text, refused) {
  let alert = line.nextElementSibling;
  if (!(alert && alert.getAttribute("role") === "alert")) {
    alert = el("p", null, "alert");
    alert.setAttribute("role", "alert");
    line.after(alert);
  }
  line.textContent = refused ? "" : text;
  alert.textContent = refused ? text : "";
}

// Puts `text` on the clipboard; `what` names it for a screen reader.
export function copyButton(text, what) {
  const button = el("button", "Copy", "copy");
  button.type = "button";
  button.setAttribute("aria-label", "Copy " + what);
  button.title = "Copy " + what;
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = "Copied";
    } catch (error) {
      button.textContent = "Copy failed";
    }
    setTimeout(() => { button.textContent = "Copy"; }, 1500);
  };
  return button;
}

// The page's own confirmation: `title` asks, `body` says what follows, `confirm` names the button that
// goes ahead. Cancel is focused first when the action is dangerous; Escape cancels; focus then goes back
// to `returnTo` — a control, or the function that finds it — or else to what asked.
export function confirmAction({ title, body, confirm, danger, returnTo }) {
  const dialog = $("confirm");
  const yes = $("confirm-yes");
  $("confirm-title").textContent = title;
  $("confirm-body").textContent = body || "";
  $("confirm-body").hidden = !body;
  yes.textContent = confirm;
  yes.className = danger ? "danger" : "primary";
  const asked = document.activeElement;
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => {
      resolve(dialog.returnValue === "confirm");
      const back = (typeof returnTo === "function" ? returnTo() : returnTo) || asked;
      if (back && back.isConnected && back.offsetParent !== null) back.focus();
    }, { once: true });
    dialog.returnValue = "";
    dialog.showModal();
    (danger ? $("confirm-no") : yes).focus();
  });
}

// The page's own word that something the operator did was refused, or not confirmed: `title` says what, `said`
// what came of it, `reason` the refusal's own words, whole, and `what` names what it concerns. It stays whatever
// the page does meanwhile, until the operator closes it — Close, or Escape; one said while it is shown waits
// behind it. Focus then goes back to what had it.
const refusals = [];
let beforeRefusals = null;

export function sayRefused(refusal) {
  refusals.push(refusal);
  if ($("refusal").open) return;
  beforeRefusals = document.activeElement;
  showRefusal();
}

function showRefusal() {
  const { title, said, reason, what } = refusals.shift();
  $("refusal-title").textContent = title;
  $("refusal-reason").textContent = reason;
  for (const [id, text] of [["refusal-said", said], ["refusal-what", what]]) {
    $(id).textContent = text || "";
    $(id).hidden = !text;
  }
  $("refusal").showModal();
  $("refusal-close").focus();
}

$("refusal").addEventListener("close", () => {
  if (refusals.length) return showRefusal();
  const back = beforeRefusals;
  beforeRefusals = null;
  if (back && back.isConnected && back.offsetParent !== null) back.focus();
});

// ---- a run in words ---------------------------------------------------------------------------

const DOING = { research: "researching", plan: "planning", assess: "assessing the plan", build: "building",
  verify: "verifying the build", closeout: "closing out the todo" };
// What the run does in a step no role takes.
const HOLDING = { setup: "Setting up its worktree", reconcile: "Checking its base for changes",
  reopen: "Reopening the change", merge: "Merging",
  discard: "Discarding", cleanup: "Cleaning up", "review-checkpoint": "Recording a review checkpoint" };

export function doing(stage) {
  return DOING[stage] || stage;
}

// What a stop asks of the operator, by why it stopped and — for an approval — what it approves.
export function decisionTitle(reason, phase) {
  if (reason === "approval") {
    return { research: "Approve the research brief", plan: "Approve the plan", build: "Approve the build" }[phase]
      || "Approve";
  }
  return { blocker: "The architect raised a blocker", exhausted: "The review rounds are used up",
    failed: "A step failed", final: "Ready to merge" }[reason] || reason;
}

// Where a rejected run's cleanup stands, beside its ending: its worktree and branch going, or still there —
// or, where its removal could not be read just now, nothing said of it.
const CLEANUP = { removing: "Rejected, removing its worktree and branch", required: "Rejected, cleanup required",
  unknown: "Rejected" };

// How a closed run ended: the workflow's word, or Temporal's when it ended the run itself. Read from the two
// facts a run's view carries of it, and a Reject's answer too.
export function ending({ execution, status }) {
  if (execution === "TERMINATED") return "Force terminated";
  if (execution && !["COMPLETED", "CANCELED"].includes(execution)) {
    return "Ended: " + execution.toLowerCase().replace(/_/g, " ");
  }
  return { MERGED: "Merged", DISCARDED: "Discarded", STOPPED: "Stopped", REJECTED: "Rejected", DONE: "Done",
    REFUSED: "Refused", ABORTED: "Aborted" }[status] || (status ? status.toLowerCase() : "Closed");
}

// That ending as a closed run shows it: a rejected run says where its cleanup stands beside it.
export function outcome(view) {
  const how = ending(view);
  return how === "Rejected" ? CLEANUP[view.cleanup] || "Rejected, cleaned up" : how;
}

// A run's state in a few words, and the voice it is said in: who is working, you, or trouble.
export function headline(view) {
  if (view.mode === "interactive") {
    const text = { STARTING: "Opening terminal…", LIVE: "Interactive session", CLOSING: "Closing session…",
      INTERRUPTED: "Session interrupted", CLOSED: "Session closed" }[view.status] || "Session status unavailable";
    return { text, tone: view.status === "INTERRUPTED" ? "bad" : "quiet" };
  }
  if (view.agent_prompt) return { text: "Agent needs input in terminal", tone: "you" };
  if (view.state === "waiting") return { text: decisionTitle(view.stop.reason, view.phase), tone: "you" };
  if (view.state === "failed") return { text: "A step failed", tone: "bad" };
  if (view.state === "stopping") return { text: "Stopping", tone: "quiet" };
  if (view.state === "running") {
    if (view.role) return { text: view.role + " " + doing(view.stage), tone: view.role };
    return { text: HOLDING[view.stage] || view.stage || "Starting", tone: "quiet" };
  }
  // A rejected run that still keeps its work is trouble the operator has to finish.
  return { text: outcome(view), tone: view.cleanup === "required" ? "bad" : "quiet" };
}

// The hosts whose down workers hold a run up.
export function blockedBy(view) {
  return view.blocked_by.map((host) => "the " + (PARTS[host] || host) + " is down");
}

export function drainingBy(view) {
  return (view.draining_by || []).map((host) => PARTS[host] || host);
}

// ---- a flow ---------------------------------------------------------------------------------

export function listedFlowName(flows, name) {
  return flows.find((flow) => flow.aliases?.includes(name))?.name ?? name;
}

const FLOW_STEP_LABELS = { "architect:research": "plan", "you:merge": "approve merge" };

// A flow drawn as its line of cues into `list`: each step `role action`, those before `current` done and
// the one at `current` ringed; `ended` marks where a closed run stopped, or every step done.
export function score(list, steps, current, ended, moving) {
  list.replaceChildren(...steps.map((step, index) => {
    const [role, action] = step.split(":");
    const item = el("li");
    item.dataset.role = role;
    let state = "plain";
    if (ended === "done") state = "done";
    else if (current !== null && current !== undefined) {
      state = index < current ? "done" : index > current ? "next" : ended === "stopped" ? "stopped" : "current";
    }
    item.dataset.state = state;
    if (state === "current") {
      item.setAttribute("aria-current", "step");
      if (moving) item.dataset.moving = "";
    }
    const mark = el("span", null, "mark");
    mark.setAttribute("aria-hidden", "true");
    item.append(mark, el("span", role, "role-word"), " " + (FLOW_STEP_LABELS[step] || action));
    if (state !== "plain") item.title = { done: "done", current: "now", next: "to come", stopped: "where it stopped" }[state];
    return item;
  }));
}
