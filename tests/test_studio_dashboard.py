import unittest

from studio.server import ALLOWED, DASHBOARD


class StudioDashboardTests(unittest.TestCase):
    def test_dashboard_is_available_and_exposes_local_actions(self):
        self.assertIn("/jobs", DASHBOARD)
        self.assertIn("writeStory", DASHBOARD)
        self.assertIn("produce", DASHBOARD)
        self.assertIn("onclick=\\\"produce()\\\"", DASHBOARD)
        self.assertIn("renderPreview", DASHBOARD)

    def test_local_commands_are_allowlisted(self):
        self.assertTrue({
            "studio-plan", "studio-run-local", "studio-write-story", "studio-render-preview", "studio-produce", "studio-doctor"
        }.issubset(ALLOWED))


if __name__ == "__main__":
    unittest.main()
