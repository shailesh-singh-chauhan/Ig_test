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

    def test_timed_narration_uses_local_tts_and_estimated_word_timings(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder, \
             patch("pipeline.voice.provider", return_value="local"), \
             patch("pipeline.local_tts.synthesize") as synthesize, \
             patch("pipeline.voice.wav_duration", return_value=2.5):
            output = Path(folder) / "narration.wav"
            seconds, words, silent = voice.synthesize_timed("Hello Rajasthan friends", output)
            synthesize.assert_called_once_with("Hello Rajasthan friends", output)
            self.assertEqual(seconds, 2.5)
            self.assertEqual([item[0] for item in words], ["Hello", "Rajasthan", "friends"])
            self.assertFalse(silent)


if __name__ == "__main__":
    unittest.main()
