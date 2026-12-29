import tempfile
import unittest
from pathlib import Path

from studio.orchestrator import Orchestrator
from studio.policy import paid_generation_allowed, publishing_allowed
from studio.workflow import BASE_WORKFLOW, validate_workflow


class StudioFoundationTests(unittest.TestCase):
    def test_workflow_is_valid_and_has_expected_stages(self):
        validate_workflow()
        self.assertEqual(BASE_WORKFLOW[0].id, "brief")
        self.assertEqual(BASE_WORKFLOW[-1].id, "analytics_plan")

    def test_plan_creates_manifest_without_running_providers(self):
        with tempfile.TemporaryDirectory() as tmp:
            orchestrator = Orchestrator(Path(tmp))
            run = orchestrator.plan("Rajasthan hidden gems")
            self.assertEqual(len(run.tasks), 12)
            self.assertEqual(run.language, "Hindi + English")
            self.assertEqual(len(run.platforms), 4)
            path = orchestrator.save(run)
            self.assertTrue(path.exists())
            self.assertEqual(run.status, "planned")

    def test_paid_generation_fails_closed(self):
        self.assertFalse(paid_generation_allowed(enabled=False, approved_budget_usd=10, estimated_cost_usd=1))
        self.assertFalse(paid_generation_allowed(enabled=True, approved_budget_usd=None, estimated_cost_usd=1))
        self.assertTrue(paid_generation_allowed(enabled=True, approved_budget_usd=2, estimated_cost_usd=1))
        self.assertFalse(paid_generation_allowed(enabled=True, approved_budget_usd=2, estimated_cost_usd=3))

    def test_publishing_requires_all_gates(self):
        self.assertFalse(publishing_allowed(enabled=True, quality_passed=True, owner_approval=False))
        self.assertTrue(publishing_allowed(enabled=True, quality_passed=True, owner_approval=True))


if __name__ == "__main__":
    unittest.main()
