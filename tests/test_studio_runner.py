import unittest
from studio.agents import AgentRegistry, AgentResult, RetryableAgentError
from studio.models import TaskDefinition, TaskRecord, WorkflowRun, TaskStatus
from studio.runner import WorkflowRunner

class Handler:
    def __init__(self, fail_first=False, cost=0.0):
        self.calls = []
        self.fail_first = fail_first
        self.cost = cost
    def estimate_cost_usd(self, context):
        return self.cost
    def run(self, context):
        self.calls.append(context)
        if self.fail_first and context.attempt == 1:
            raise RetryableAgentError("temporary failure")
        return AgentResult({"task": context.task.id, "attempt": context.attempt}, cost_usd=self.cost)

def make_run(*definitions):
    return WorkflowRun("test-run", "Test topic", "Hindi + English", ["Instagram Reels"],
                       tasks=[TaskRecord(d) for d in definitions])

class WorkflowRunnerTests(unittest.TestCase):
    def test_dependencies_execute_in_order_and_outputs_are_passed(self):
        first, second = Handler(), Handler()
        registry = AgentRegistry()
        registry.register("first", first)
        registry.register("second", second)
        run = make_run(TaskDefinition("a", "first", "A"), TaskDefinition("b", "second", "B", ("a",)))
        result = WorkflowRunner(registry).run(run)
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(second.calls[0].dependency_outputs["a"]["task"], "a")
        self.assertEqual([r.status for r in result.tasks], [TaskStatus.SUCCEEDED, TaskStatus.SUCCEEDED])

    def test_retries_are_bounded_and_keep_idempotency_key(self):
        handler = Handler(fail_first=True)
        registry = AgentRegistry()
        registry.register("a", handler)
        run = make_run(TaskDefinition("a", "a", "A"))
        WorkflowRunner(registry, max_attempts=2).run(run)
        self.assertEqual(run.tasks[0].status, TaskStatus.SUCCEEDED)
        self.assertEqual(run.tasks[0].attempts, 2)
        self.assertEqual(handler.calls[0].idempotency_key, handler.calls[1].idempotency_key)

    def test_unclassified_error_is_not_retried(self):
        class UnsafeHandler:
            def __init__(self): self.calls = 0
            def run(self, context):
                self.calls += 1
                raise RuntimeError("unknown provider outcome")
        handler = UnsafeHandler()
        registry = AgentRegistry()
        registry.register("unsafe", handler)
        run = make_run(TaskDefinition("a", "unsafe", "A"))
        WorkflowRunner(registry, max_attempts=3).run(run)
        self.assertEqual(handler.calls, 1)
        self.assertEqual(run.tasks[0].status, TaskStatus.FAILED)

    def test_external_provider_is_disabled_by_default(self):
        handler = Handler()
        registry = AgentRegistry()
        registry.register("external", handler)
        run = make_run(TaskDefinition("a", "external", "A", requires_external_provider=True))
        WorkflowRunner(registry).run(run)
        self.assertEqual(run.tasks[0].status, TaskStatus.BLOCKED)
        self.assertEqual(handler.calls, [])

    def test_missing_agent_blocks_task_and_dependants(self):
        run = make_run(TaskDefinition("a", "missing", "A"), TaskDefinition("b", "later", "B", ("a",)))
        WorkflowRunner(AgentRegistry()).run(run)
        self.assertEqual(run.tasks[0].status, TaskStatus.BLOCKED)
        self.assertEqual(run.tasks[1].status, TaskStatus.BLOCKED)

    def test_paid_task_fails_closed_without_budget(self):
        handler = Handler(cost=1.0)
        registry = AgentRegistry()
        registry.register("paid", handler)
        run = make_run(TaskDefinition("paid", "paid", "Paid", may_incur_cost=True))
        WorkflowRunner(registry, paid_generation_enabled=True).run(run)
        self.assertEqual(run.tasks[0].status, TaskStatus.BLOCKED)
        self.assertEqual(handler.calls, [])

    def test_paid_task_respects_approved_budget(self):
        handler = Handler(cost=1.0)
        registry = AgentRegistry()
        registry.register("paid", handler)
        run = make_run(TaskDefinition("paid", "paid", "Paid", may_incur_cost=True))
        WorkflowRunner(registry, paid_generation_enabled=True, approved_budget_usd=0.5).run(run)
        self.assertEqual(run.tasks[0].status, TaskStatus.BLOCKED)
        self.assertEqual(handler.calls, [])

    def test_save_callback_persists_transitions(self):
        registry = AgentRegistry()
        registry.register("a", Handler())
        run = make_run(TaskDefinition("a", "a", "A"))
        snapshots = []
        WorkflowRunner(registry).run(run, save=lambda value: snapshots.append(value.to_dict()))
        self.assertGreaterEqual(len(snapshots), 4)
        self.assertEqual(snapshots[-1]["status"], "succeeded")

if __name__ == "__main__":
    unittest.main()
