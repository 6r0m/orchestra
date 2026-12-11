"""The operator-owned conversation lifecycle. The target worker owns the live PTY."""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError


@workflow.defn
class InteractiveRun:
    def __init__(self):
        self.state = {}
        self.queue = None
        self.request = None

    @workflow.run
    async def run(self, start):
        self.queue = start["queue"]
        repo = start["repository"]
        self.state = {"mode": "interactive", "run_id": workflow.info().workflow_id,
                      "task": start.get("title") or "Interactive session", "repo": repo["id"], "repo_path": repo["path"],
                      "target": repo["target"], "status": "STARTING", "skill": start["skill"]}
        session = None
        basis = None
        operation = "start"
        while True:
            self.state["status"] = "CLOSING" if operation == "close" else "STARTING"
            self.state.pop("detail", None)
            expires = None
            try:
                result = await workflow.execute_activity(
                    "interactive_terminal", {**start, "operation": operation, "run_id": self.state["run_id"],
                                             "session": session, "basis": basis},
                    task_queue=self.queue, schedule_to_close_timeout=timedelta(seconds=150),
                    start_to_close_timeout=timedelta(seconds=125), retry_policy=RetryPolicy(maximum_attempts=1))
                if operation == "close":
                    self.state.update(status="CLOSED", detail=result.get("detail"))
                    return self.state
                session = result["session"]
                expires = result["expires"]
                if basis is None:
                    basis = {key: result[key] for key in ("workspace", "guard", "branch")}
                self.state.update(status="LIVE", workspace=result["workspace"],
                                  repo_path=result["repo_path"], can_resume=True)
            except ActivityError as exc:
                cause = exc.cause
                refused = isinstance(cause, ApplicationError) and cause.type == "InteractiveRefusal"
                self.state.update(status="INTERRUPTED", detail=str(cause or exc),
                                  can_resume=bool(session) or (operation == "start" and not refused))
            if self.request is None and expires is not None:
                remaining = max(0, expires - workflow.now().timestamp())
                try:
                    await workflow.wait_condition(lambda: self.request is not None, timeout=timedelta(seconds=remaining))
                except TimeoutError:
                    self.state.update(status="INTERRUPTED", detail="The session reached its time limit. Resume or close it.")
            await workflow.wait_condition(lambda: self.request is not None)
            operation, self.request = self.request, None

    @workflow.update
    def control(self, action):
        if action == "close":
            if self.state.get("status") != "CLOSING":
                self.request = action
        elif action == "resume" and self.state.get("can_resume") and self.state["status"] in ("LIVE", "INTERRUPTED"):
            if self.request != "close":
                self.request = action
        else:
            raise ApplicationError("this conversation cannot be resumed now", non_retryable=True)

    @workflow.query
    def status(self):
        return {"state": self.state, "stop": None, "queue": self.queue, "timeline": [], "lines": []}
