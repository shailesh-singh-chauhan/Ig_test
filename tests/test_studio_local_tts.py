import unittest
from unittest.mock import patch

from pipeline import voice


class LocalTTSProviderTests(unittest.TestCase):
    def test_auto_selects_local_when_no_cloud_provider_is_configured(self):
        with patch("pipeline.voice.env", return_value=""), \
             patch("pipeline.voice._vcfg", return_value={"provider": "auto"}), \
             patch("pipeline.local_tts.available", return_value=True):
            self.assertEqual(voice.provider(), "local")

    def test_long_form_gemini_preference_falls_back_to_local_without_key(self):
        with (
            patch("pipeline.voice.env", return_value=""),
            patch("pipeline.voice._vcfg", return_value={"provider": "auto", "long_provider": "gemini"}),
            patch("pipeline.local_tts.available", return_value=True),
        ):
            voice.use_format("long")
            self.assertEqual(voice.provider(), "local")
        voice.use_format(None)

    def test_explicit_local_provider_fails_closed_when_unavailable(self):
        with patch("pipeline.voice.env", side_effect=lambda name, default=None: "local" if name == "VOICE_PROVIDER" else ""), \
             patch("pipeline.voice._vcfg", return_value={"provider": "auto"}), \
             patch("pipeline.local_tts.available", return_value=False):
            self.assertIsNone(voice.provider())


if __name__ == "__main__":
    unittest.main()
