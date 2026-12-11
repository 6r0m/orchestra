// Starting a run: its task, its repository — from repos.json or a path — the flow it follows, and whether
// it skips the flow's approvals.

import { api } from "./api.js";
import { $, el, listedFlowName, report, sayRefused, score, showReading, wrote } from "./ui.js";
import { sourceChoice, reposRead } from "./picker.js";

const chosenRepo = sourceChoice("start");
const interactive = () => $("start-mode").value === "interactive";
$("start-mode").onchange = () => {
  const active = interactive();
  $("start").dataset.mode = active ? "interactive" : "automated";
  $("start-session-options").hidden = !active;
  for (const id of ["start-task", "start-name", "start-flow"]) $(id).disabled = active;
  if (!active) previewLanding();
};
$("start-name").oninput = () => { $("start-name-preview").textContent = $("start-name").value.toLowerCase() || "your-name"; };
let previewRequest = 0;
let previewRepo = null;
let previewRevision;
let previewError = "";
$("start-skills").onclick = async () => {
  const repo = chosenRepo(), flow = $("start-flow").value, from = location.hash;
  try {
    const { pickSkills } = await import("./skills.js");
    if (from !== location.hash || repo !== chosenRepo() || flow !== $("start-flow").value) return;
    await pickSkills({ repo, input: $("start-task"),
      isCurrent: () => from === location.hash && repo === chosenRepo() && flow === $("start-flow").value,
      stages: (listedFlows.find((row) => row.name === flow)?.steps || []).filter((step) => !step.startsWith("you:")) });
  } catch (error) { report($("start-result"), "Skill picker unavailable; reload the Workbench service. " + error.message, true); }
};
$("start-landing-retry").onclick = () => previewLanding();
async function previewLanding() {
  const wanted = () => location.hash === "#new" && !interactive();
  if (!wanted()) return;
  const request = ++previewRequest, repo = chosenRepo();
  const select = $("start-destination"), previous = previewRepo === repo ? select.value : "";
  previewRepo = repo;
  previewRevision = undefined;
  previewError = "";
  select.disabled = true;
  showReading("start-landing-reading", Boolean(repo));
  if (!repo) {
    select.replaceChildren();
    $("start-landing").textContent = "Choose a repository to see where Merge lands.";
    return;
  }
  $("start-landing").textContent = "Reading destinations…";
  try {
    const result = await api("/api/landing?repo=" + encodeURIComponent(repo));
    if (request !== previewRequest || !wanted()) return;
    if (typeof result.branch !== "string" || !Array.isArray(result.choices)) throw new Error("the target worker needs a graceful reload for destination selection");
    previewRevision = result.repository_revision;
    const target = result.remote ? result.remote + "/" + result.branch + " (remote base)"
      : result.branch + " (local base)";
    $("start-landing").textContent = "Work starts from: " + target +
      (!result.remote && result.upstream ? ". This branch tracks " + result.upstream +
        "; tracking does not authorize pushing. Choose a prepared remote at the final gate to push." : "") +
      (result.identity_ready ? "" : ". Git commit identity needs configuration before Merge.");
    select.replaceChildren();
    for (const destination of result.choices || []) {
      const option = el("option", destination.remote ? destination.remote + "/" + destination.branch + " (remote; push only after Merge confirmation)"
        : destination.branch + " (local; nothing pushed)");
      option.value = JSON.stringify({ branch: destination.branch, remote: destination.remote });
      select.append(option);
    }
    const preference = previous || JSON.stringify({ branch: result.branch, remote: result.remote || null });
    select.value = [...(select.options || [])].some((option) => option.value === preference) ? preference : "";
    select.disabled = !select.options?.length;
    $("start-landing").textContent += " The preferred Merge destination remains editable at the final gate. Nothing is pushed without confirmation.";
  } catch (error) {
    if (request === previewRequest && wanted()) {
      previewError = error.message;
      $("start-landing").textContent = "Merge destination unavailable: " + previewError +
        ". Refresh destinations after correcting the problem; your task and name stay unchanged.";
    }
  } finally {
    if (request === previewRequest) showReading("start-landing-reading", false);
  }
}
$("start-source").addEventListener("change", previewLanding);
$("start-path").addEventListener("input", () => {
  previewRequest++;
  previewRepo = null;
  previewRevision = undefined;
  previewError = "";
  showReading("start-landing-reading", false);
  $("start-destination").disabled = true;
  $("start-destination").replaceChildren();
  $("start-landing").textContent = "Finish entering the repository path to see its Merge destinations.";
});
$("start-path").addEventListener("blur", previewLanding);
// The runs started from this page, by id, with the repository each was started on, until the list reads them
// closed. Kept in memory, as an unsent note is: a reload forgets them.
const starting = new Map();

// Each run started here that the list now reads closed, its ending known: one refused — before any work, which
// is the only place a run is refused — says so in the page's window, in the refusal's own words, read from the
// run. One whose ending cannot be read yet is looked at again at the next read.
export async function noteStarts(runs) {
  for (const run of runs) {
    const started = starting.get(run.run_id);
    if (!started || run.state !== "closed" || !run.status) continue;
    starting.delete(run.run_id);
    if (run.status !== "REFUSED") continue;
    let reason = null;
    try {
      const status = await api("/api/runs/" + encodeURIComponent(run.run_id));
      reason = status.state && status.state.refusal;
    } catch (error) {
      reason = null;
    }
    sayRefused({ title: "The run was refused",
      said: "It was refused before any work: no worktree was made and no agent started.",
      reason: reason || "Its reason cannot be read now; the run's own page says it once it can.",
      what: (run.repo || started.repo) + " · " + run.run_id });
  }
}
// The flows as last shown, so an unchanged answer leaves an open list as it is.
let shownFlows = "";
let listedFlows = [];
// Whether the flow shown is one the operator chose, rather than the settings' default: a default applied in
// Settings is taken up, and a choice is kept.
let chosenFlow = false;

function showFlowSteps() {
  const chosen = listedFlows.find((flow) => flow.name === $("start-flow").value);
  const steps = $("start-flow-steps");
  steps.hidden = !(chosen && chosen.steps);
  if (chosen && chosen.steps) score(steps, chosen.steps);
  $("start-approval-options").hidden = Boolean(chosen?.steps?.length && !chosen.steps.includes("you:approve"));
}

async function loadFlows() {
  const answer = await api("/api/flows");
  const shown = JSON.stringify(answer);
  if (shown === shownFlows) return;
  shownFlows = shown;
  listedFlows = answer.flows;
  const select = $("start-flow");
  // The flow the operator chose, else the settings' default; "" when they name none.
  const chosen = listedFlowName(listedFlows, chosenFlow ? select.value : answer.default || "");
  const options = answer.flows.map((flow) => {
    // A flow that breaks a rule is listed, never offered: its reason is what to fix in its file. The one
    // chosen stays chosen, so a start on it is refused with that reason, never made on another flow.
    const option = el("option", flow.error ? flow.name + " (refused)" : flow.name);
    option.value = flow.name;
    option.disabled = Boolean(flow.error) && flow.name !== chosen;
    if (flow.error) option.title = flow.error;
    return option;
  });
  if (chosen && !answer.flows.some((flow) => flow.name === chosen)) {
    // So does a flow chosen, or named the default, that has no file.
    const missing = el("option", chosen + " (missing)");
    missing.value = chosen;
    options.unshift(missing);
  }
  if (!chosen) {
    const placeholder = el("option", "Choose a flow");
    placeholder.value = "";
    placeholder.disabled = true;
    options.unshift(placeholder);
  }
  select.replaceChildren(...options);
  select.value = chosen;
  showFlowSteps();
}

// flows/ is read again each time the list is opened, so a flow added or edited there shows without a reload.
let readingOptions = null;
export function reloadFlows() {
  if (location.hash !== "#new") return;
  if (readingOptions) return readingOptions;
  showReading("start-reading", !shownFlows);
  const readDestination = reposRead().then(async (ready) => {
    await previewLanding();
    if (ready === false) throw new Error("Saved repositories could not be read. Reopen the repository picker to retry.");
  });
  readingOptions = Promise.allSettled([loadFlows(), readDestination]).then((results) => {
    const failed = results.find((result) => result.status === "rejected");
    if (failed) report($("start-result"), failed.reason.message, true);
  }).finally(() => {
    showReading("start-reading", false);
    readingOptions = null;
  });
  return readingOptions;
}
$("start-flow").onfocus = reloadFlows;
$("start-flow").onchange = () => {
  chosenFlow = true;
  showFlowSteps();
};

function formValues() {
  return { repo: chosenRepo(), task: $("start-task").value, short_name: $("start-name").value,
    flow: $("start-flow").value, auto_proceed: $("start-auto").checked,
    destination: $("start-destination").value, destinationDisabled: $("start-destination").disabled,
    repositoryRevision: previewRevision };
}

let interactiveRequest;
async function openSession(button, repo) {
  const fields = { repo, workspace: $("start-workspace").value.trim() || null,
    title: $("start-session-title").value.trim() || null };
  const key = JSON.stringify(fields);
  if (interactiveRequest?.key !== key) interactiveRequest = { key, id: crypto.randomUUID().replaceAll("-", "") };
  const from = location.hash;
  button.disabled = true;
  report($("start-result"), "Opening session…");
  try {
    const session = await api("/api/runs", { ...fields, mode: "interactive", request_id: interactiveRequest.id });
    interactiveRequest = null;
    report($("start-result"), "Session opened.");
    wrote();
    if (location.hash === from && interactive() && chosenRepo() === repo) {
      location.hash = "#run=" + encodeURIComponent(session.run_id);
    }
  } catch (error) {
    report($("start-result"), error.message, true);
  } finally {
    button.disabled = false;
  }
}

$("start").onsubmit = async (event) => {
  event.preventDefault();
  const button = event.submitter || $("start").querySelector("button[type=submit]");
  const submitted = Object.freeze(formValues());
  const repo = submitted.repo;
  if (!repo) {
    report($("start-result"), "Choose a repository, or give its path.", true);
    return;
  }
  if (interactive()) return openSession(button, repo);
  if (!submitted.flow) {
    report($("start-result"), "Choose a flow for this run.", true);
    $("start-flow").focus();
    return;
  }
  // The run started opens only while the page is still where it was started from: an operator who moved
  // on meanwhile stays where they went, and finds it in the list.
  const from = location.hash;
  let sent = false;
  button.disabled = true;
  report($("start-result"), "starting…");
  try {
    if (previewRepo !== repo) {
      throw new Error("Use Refresh destinations to read Merge destinations for the selected repository.");
    }
    if (submitted.destinationDisabled || !submitted.destination) {
      throw new Error(previewError || "Choose a preferred Merge destination; use Refresh destinations if its last read failed.");
    }
    const request = { repo, task: submitted.task, short_name: submitted.short_name, flow: submitted.flow,
      auto_proceed: submitted.auto_proceed, merge_preference: JSON.parse(submitted.destination) };
    const support = await api("/api/landing?repo=" + encodeURIComponent(repo));
    if (support.version !== 1 || !Array.isArray(support.choices)) throw new Error("Reload the Workbench and target worker before choosing a Merge destination.");
    if (submitted.repositoryRevision !== support.repository_revision) {
      throw new Error("The repository changed since its Merge destinations were read. Refresh destinations.");
    }
    if (submitted.repositoryRevision !== undefined) request.repository_revision = submitted.repositoryRevision;
    sent = true;
    const started = await api("/api/runs", request);
    report($("start-result"), "started " + started.run_id);
    starting.set(started.run_id, { repo: repo });
    const current = formValues();
    const sameForm = Object.keys(submitted).every((key) => current[key] === submitted[key]);
    if (sameForm) {
      $("start-task").value = "";
      $("start-name").value = "";
      $("start-name").oninput();
    }
    wrote();
    if (sameForm && location.hash === from) location.hash = "#run=" + encodeURIComponent(started.run_id);
  } catch (error) {
    // An error in the destination check precedes the start. Once sent, only a 4xx proves the request was refused.
    const refused = !sent || (error.status >= 400 && error.status < 500);
    report($("start-result"), (refused ? "refused: " : "not confirmed: ") + error.message, true);
    sayRefused(refused
      ? { title: "The run was not started", said: "The Workbench refused it before making a run.",
        reason: error.message, what: repo }
      : { title: "The start was not confirmed", said: "Whether a run was made is not known: check the list of runs " +
        "before starting it again.", reason: error.message, what: repo });
  } finally {
    button.disabled = false;
  }
};
