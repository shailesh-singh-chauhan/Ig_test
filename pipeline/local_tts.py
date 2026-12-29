"""Optional local text-to-speech adapters. No network calls or API keys.

Piper is preferred when PIPER_MODEL points to a downloaded voice model. On macOS,
the built-in `say` command is a zero-install fallback (voice quality/language support
depends on installed system voices).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .media import run_ffmpeg


def available() -> bool:
    model = os.getenv("PIPER_MODEL", "").strip()
    if model and Path(model).is_file() and shutil.which(os.getenv("PIPER_BIN", "piper")):
        return True
    if sys.platform == "darwin" and shutil.which("say"):
        return True
    return bool(shutil.which("espeak-ng") or shutil.which("espeak"))


def synthesize(text: str, out_wav: Path) -> None:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    model = os.getenv("PIPER_MODEL", "").strip()
    piper = shutil.which(os.getenv("PIPER_BIN", "piper"))
    if model and Path(model).is_file() and piper:
        command = [piper, "--model", model, "--output_file", str(out_wav)]
        if os.getenv("PIPER_CONFIG"):
            command += ["--config", os.environ["PIPER_CONFIG"]]
        result = subprocess.run(command, input=text, text=True, capture_output=True, timeout=180)
        if result.returncode:
            raise RuntimeError(f"Piper TTS failed: {result.stderr[-800:]}")
        if not out_wav.is_file() or out_wav.stat().st_size < 1000:
            raise RuntimeError("Piper did not create a valid WAV file")
        normalized = out_wav.with_name(out_wav.stem + ".normalized.wav")
        run_ffmpeg(["-i", str(out_wav), "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(normalized)])
        normalized.replace(out_wav)
        return
    if sys.platform == "darwin" and shutil.which("say"):
        aiff = out_wav.with_suffix(".aiff")
        command = ["say", "-o", str(aiff), "--data-format=LEI16@44100"]
        voice = os.getenv("STUDIO_SAY_VOICE", "").strip()
        if voice:
            command += ["-v", voice]
        command.append(text)
        result = subprocess.run(command, capture_output=True, text=True, timeout=180)
        if result.returncode:
            raise RuntimeError(f"macOS say TTS failed: {result.stderr[-800:]}")
        try:
            run_ffmpeg(["-i", str(aiff), "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(out_wav)])
        finally:
            aiff.unlink(missing_ok=True)
        return
    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    if espeak:
        raw = out_wav.with_name(out_wav.stem + ".espeak.wav")
        voice = os.getenv("STUDIO_ESPEAK_VOICE", "hi")
        result = subprocess.run([espeak, "-v", voice, "-s", "150", "-w", str(raw), text],
                                capture_output=True, text=True, timeout=180)
        if result.returncode:
            raise RuntimeError(f"eSpeak TTS failed: {result.stderr[-800:]}")
        try:
            run_ffmpeg(["-i", str(raw), "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(out_wav)])
        finally:
            raw.unlink(missing_ok=True)
        return
    raise RuntimeError("Local TTS unavailable. Configure Piper, or install eSpeak NG / use macOS say.")
