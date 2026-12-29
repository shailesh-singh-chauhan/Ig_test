import unittest
from pathlib import Path

import yaml


class StudioCloudWorkflowTests(unittest.TestCase):
    def test_cloud_production_is_manual_and_uploads_outputs(self):
        path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "studio-cloud-produce.yml"
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.assertIn("workflow_dispatch", workflow)
        job = workflow["jobs"]["produce"]
        self.assertEqual(job["runs-on"], "ubuntu-latest")
        steps = job["steps"]
        commands = "\n".join(step.get("run", "") for step in steps)
        self.assertIn("ollama pull", commands)
        self.assertIn("studio.cli produce", commands)
        self.assertIn("espeak-ng", commands)
        self.assertTrue(any(step.get("uses") == "actions/upload-artifact@v4" for step in steps))
        self.assertIn("PUBLISHING_ENABLED", str(job))


if __name__ == "__main__":
    unittest.main()
