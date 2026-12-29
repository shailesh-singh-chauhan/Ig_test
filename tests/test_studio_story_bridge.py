import unittest
from unittest.mock import patch

from pipeline.models import Beat, Story, Visual
from studio.story_bridge import _slug, _prompt, _visual_problems


class StoryBridgeTests(unittest.TestCase):
    def test_slug_is_safe_and_stable(self):
        self.assertEqual(_slug("Rajasthan: Hidden Gems!"), "rajasthan-hidden-gems")

    def test_prompt_requires_existing_pipeline_story_contract(self):
        prompt = _prompt("Rajasthan by train", "short")
        self.assertIn("first beat role must be hook", prompt)
        self.assertIn("last beat role must be cta", prompt)
        self.assertIn("Do not invent current prices", prompt)
        self.assertIn("60-150 spoken words", prompt)

    def test_short_prompt_requires_distinct_visuals_and_natural_queries(self):
        prompt = _prompt("Rajasthan by train", "short")
        self.assertIn("3-4 DIFFERENT visuals", prompt)
        self.assertIn("never hyphenated slugs", prompt)
        self.assertIn("keep every named place inside that region", prompt)

    def test_visual_validation_rejects_slug_and_duplicate_queries(self):
        story = Story(
            slug="rajasthan", format="short", title="Rajasthan by train",
            logline="A rail journey through Rajasthan.",
            beats=[Beat(role="hook", narration="Explore Rajasthan by train.", visuals=[
                Visual(query="rajasthan-stepwell"), Visual(query="rajasthan-stepwell")
            ])],
            yt_description="A Rajasthan rail journey.", tags=["rajasthan"], hashtags=["#rajasthan"]
        )
        problems = _visual_problems(story)
        self.assertTrue(any("not a slug" in p for p in problems))
        self.assertTrue(any("duplicate stock query" in p for p in problems))
        self.assertTrue(any("3-4 distinct visuals" in p for p in problems))

    def test_long_prompt_requires_chapters(self):
        prompt = _prompt("Himachal road trip", "long")
        self.assertIn("at least 3 distinct chapter titles", prompt)
        self.assertIn("800-1900 spoken words", prompt)


if __name__ == "__main__":
    unittest.main()
