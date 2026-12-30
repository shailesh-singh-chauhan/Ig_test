import unittest
from unittest.mock import patch

from pipeline.models import Beat, Story, Visual
from studio.story_bridge import _slug, _prompt, _visual_problems, _normalize_visual_sources


class StoryBridgeTests(unittest.TestCase):
    def test_slug_is_safe_and_stable(self):
        self.assertEqual(_slug("Rajasthan: Hidden Gems!"), "rajasthan-hidden-gems")

    def test_prompt_requires_existing_pipeline_story_contract(self):
        prompt = _prompt("Rajasthan by train", "short")
        self.assertIn("first beat role must be hook", prompt)
        self.assertIn("last beat role must be cta", prompt)
        self.assertIn("Do not invent current prices", prompt)
        self.assertIn("60-150 spoken words", prompt)

    def test_short_prompt_allows_useful_visual_count(self):
        prompt = _prompt("Rajasthan by train", "short")
        self.assertIn("1-4 useful visuals", prompt)
        self.assertIn("concrete English stock queries", prompt)
        self.assertIn("keep every named place inside that region", prompt)

    def test_visual_sources_are_normalized_and_repeated_queries_are_allowed(self):
        story = Story(
            slug="rajasthan", format="short", title="Rajasthan by train",
            logline="A rail journey through Rajasthan.",
            beats=[Beat(role="hook", narration="Explore Rajasthan by train.", visuals=[
                Visual(query="Rajasthan train", ai_image_prompt="realistic train station"),
                Visual(query="Rajasthan train")
            ])],
            yt_description="A Rajasthan rail journey.", tags=["rajasthan"], hashtags=["#rajasthan"]
        )
        _normalize_visual_sources(story)
        self.assertIsNone(story.beats[0].visuals[0].ai_image_prompt)
        self.assertEqual(_visual_problems(story), [])

    def test_long_prompt_requires_chapters(self):
        prompt = _prompt("Himachal road trip", "long")
        self.assertIn("at least 3 distinct chapter titles", prompt)
        self.assertIn("800-1900 spoken words", prompt)


if __name__ == "__main__":
    unittest.main()
