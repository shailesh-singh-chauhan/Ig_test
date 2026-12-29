import unittest
from types import SimpleNamespace
from unittest.mock import patch

import run


class StoryRenderFailureTests(unittest.TestCase):
    @patch("run._render_one_story", return_value=None)
    def test_blocked_single_story_render_exits_nonzero(self, render):
        args = SimpleNamespace(id="sample-story", allow_silent=False, offline=False)
        with self.assertRaises(SystemExit) as raised:
            run.cmd_story_render(args)
        self.assertEqual(raised.exception.code, 1)
        render.assert_called_once_with("sample-story", False, False)


if __name__ == "__main__":
    unittest.main()
