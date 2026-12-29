"""Dependency-aware execution engine with bounded, explicitly safe retries."""
from __future__ import annotations
import time
from datetime import datetime, timezone
from typing import Callable
from .agents import AgentContext, AgentRegistry, AgentResult, RetryableAgentError
from .models import TaskRecord, TaskStatus, WorkflowRun

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

class WorkflowRunner:
    def __init__(self, registry: AgentRegistry, *, max_attempts: int = 2,
                 retry_delay_seconds: float = 0.0, external_providers_enabled: bool = False,
                 paid_generation_enabled: bool = False, approved_budget_usd: float | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.registry = registry
        self.max_attempts = max_attempts
        self.retry_delay_seconds = max(0.0, retry_delay_seconds)
        self.external_providers_enabled = external_providers_enabled
        self.paid_generation_enabled = paid_generation_enabled
        self.approved_budget_usd = approved_budget_usd
        self.sleep = sleep

    def _block(self, record: TaskRecord, reason: str) -> None:
        record.status = TaskStatus.BLOCKED
        record.error = reason
        record.finished_at = _now()

    def run(self, workflow: WorkflowRun, save: Callable[[WorkflowRun], object] | None = None) -> WorkflowRun:
        records = {r.definition.id: r for r in workflow.tasks}
        if len(records) != len(workflow.tasks):
            raise ValueError("Workflow contains duplicate task IDs")
        workflow.status = "running"
        if save: save(workflow)
        while True:
            made_progress = False
            for record in workflow.tasks:
                if record.status not in (TaskStatus.PENDING, TaskStatus.READY):
                    continue
                definition = record.definition
                dependencies = [records[d] for d in definition.depends_on]
                if any(d.status in (TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.SKIPPED) for d in dependencies):
                    self._block(record, "A prerequisite task did not succeed.")
                    made_progress = True
                    if save: save(workflow)
                    continue
                if not all(d.status == TaskStatus.SUCCEEDED for d in dependencies):
                    continue
                handler = self.registry.get(definition.agent)
                if handler is None:
                    self._block(record, f"No agent handler registered for '{definition.agent}'.")
                    made_progress = True
                    if save: save(workflow)
                    continue
                record.status = TaskStatus.READY
                record.idempotency_key = "{}:{}".format(workflow.run_id, definition.id)
                dependency_outputs = {d.definition.id: d.output for d in dependencies}
                context = AgentContext(workflow, definition, dependency_outputs, 1, record.idempotency_key)
                if definition.requires_external_provider and not self.external_providers_enabled:
                    self._block(record, "External provider execution is disabled.")
                    made_progress = True
                    if save: save(workflow)
                    continue
                estimate = 0.0
                if definition.may_incur_cost:
                    estimator = getattr(handler, "estimate_cost_usd", None)
                    if not self.paid_generation_enabled or self.approved_budget_usd is None or not callable(estimator):
                        self._block(record, "Paid task requires an enabled spend switch, an approved budget and a cost estimate.")
                        made_progress = True
                        if save: save(workflow)
                        continue
                    try:
                        estimate = float(estimator(context))
                    except Exception as exc:
                        self._block(record, f"Cost estimate failed: {exc}")
                        made_progress = True
                        if save: save(workflow)
                        continue
                    remaining = self.approved_budget_usd - workflow.total_cost_usd
                    if estimate < 0 or estimate > remaining:
                        self._block(record, f"Estimated cost {estimate:.2f} USD exceeds remaining approved budget {remaining:.2f} USD.")
                        made_progress = True
                        if save: save(workflow)
                        continue
                record.status = TaskStatus.RUNNING
                record.started_at = _now()
                if save: save(workflow)
                for attempt in range(1, self.max_attempts + 1):
                    record.attempts = attempt
                    context = AgentContext(workflow, definition, dependency_outputs, attempt, record.idempotency_key)
                    try:
                        result = handler.run(context)
                        if not isinstance(result, AgentResult):
                            raise TypeError("Agent handler must return AgentResult")
                        result.validate()
                        if not result.success:
                            raise RuntimeError(result.error or "Agent failed")
                        if result.cost_usd > estimate and definition.may_incur_cost:
                            raise RuntimeError("Actual cost exceeded approved estimate; reconcile provider billing.")
                        record.output = result.output
                        record.cost_usd = result.cost_usd
                        workflow.total_cost_usd += result.cost_usd
                        record.status = TaskStatus.SUCCEEDED
                        record.error = None
                        break
                    except RetryableAgentError as exc:
                        record.error = f"{type(exc).__name__}: {exc}"
                        if attempt < self.max_attempts and self.retry_delay_seconds:
                            self.sleep(self.retry_delay_seconds * attempt)
                        elif attempt == self.max_attempts:
                            record.status = TaskStatus.FAILED
                    except Exception as exc:
                        record.error = f"{type(exc).__name__}: {exc}"
                        record.status = TaskStatus.FAILED
                        break
                if record.status == TaskStatus.RUNNING:
                    record.status = TaskStatus.FAILED
                record.finished_at = _now()
                made_progress = True
                if save: save(workflow)
            unfinished = [r for r in workflow.tasks if r.status in (TaskStatus.PENDING, TaskStatus.READY, TaskStatus.RUNNING)]
            if not unfinished or not made_progress:
                break
        if all(r.status == TaskStatus.SUCCEEDED for r in workflow.tasks):
            workflow.status = "succeeded"
        elif any(r.status == TaskStatus.FAILED for r in workflow.tasks):
            workflow.status = "failed"
        elif any(r.status == TaskStatus.BLOCKED for r in workflow.tasks):
            workflow.status = "blocked"
        else:
            workflow.status = "incomplete"
        if save: save(workflow)
        return workflow
