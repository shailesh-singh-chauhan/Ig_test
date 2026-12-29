import os
import unittest
from unittest.mock import patch

from pipeline import voice


class VoiceProviderTests(unittest.TestCase):
    def test_auto_provider_uses_local_tts_when_cloud_keys_absent(self):
        with patch("pipeline.voice.env", return_value=""), \
             patch("pipeline.voice._vcfg", return_value={"provider": "auto"}), \
             patch("pipeline.local_tts.available", return_value=True):
            self.assertEqual(voice.provider(), "local")

    def test_explicit_local_provider_fails_closed_when_unavailable(self):
        with patch("pipeline.voice.env", side_effect=lambda name, default=None: "local" if name == "VOICE_PROVIDER" else ""), \
             patch("pipeline.voice._vcfg", return_value={"provider": "auto"}), \
             patch("pipeline.local_tts.available", return_value=False):
            self.assertIsNone(voice.provider())


if __name__ == "__main__":
    unittest.main()
