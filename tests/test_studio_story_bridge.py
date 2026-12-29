import unittest
from unittest.mock import patch

from studio.story_bridge import _slug, _prompt


class StoryBridgeTests(unittest.TestCase):
    def test_slug_is_safe_and_stable(self):
        self.assertEqual(_slug("Rajasthan: Hidden Gems!"), "rajasthan-hidden-gems")

    def test_prompt_requires_existing_pipeline_story_contract(self):
        prompt = _prompt("Rajasthan by train", "short")
        self.assertIn("first beat role must be hook", prompt)
        self.assertIn("last beat role must be cta", prompt)
        self.assertIn("Do not invent current prices", prompt)
        self.assertIn("60-150 spoken words", prompt)

    def test_long_prompt_requires_chapters(self):
        prompt = _prompt("Himachal road trip", "long")
        self.assertIn("at least 3 distinct chapter titles", prompt)
        self.assertIn("800-1900 spoken words", prompt)


if __name__ == "__main__":
    unittest.main()
