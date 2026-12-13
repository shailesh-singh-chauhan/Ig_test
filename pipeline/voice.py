"""Narration with ElevenLabs (your cloned voice).

One request per scene, so scene timing is exact. Results are cached next to
the WAV (same text -> no second request), which saves characters on re-renders.
Without a key, `allow_silent=True` writes silence of the estimated length so
the layout can still be previewed; real renders refuse to run silent.
"""
from __future__ import annotations

from pathlib import Path

import requests

from .media import run_ffmpeg, wav_duration, write_silence
from .settings import env, load_brand

API = "https://api.elevenlabs.io/v1"


class VoiceNotConfigured(RuntimeError):
    pass


def configured() -> bool:
    return bool(env("ELEVENLABS_API_KEY") and env("ELEVENLABS_VOICE_ID"))


def synthesize(text: str, out_wav: Path, allow_silent: bool = False) -> tuple[float, bool]:
    """Write narration for `text` to out_wav (44.1 kHz mono 16-bit). Returns (seconds, was_silent)."""
    cache = out_wav.with_suffix(".txt")
    if out_wav.exists() and cache.exists() and cache.read_text(encoding="utf-8") == text:
        return wav_duration(out_wav), False

    cfg = load_brand().get("shorts", {})
    if configured():
        v = cfg.get("voice", {})
        r = requests.post(
            f"{API}/text-to-speech/{env('ELEVENLABS_VOICE_ID')}",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": env("ELEVENLABS_API_KEY"), "Accept": "audio/mpeg"},
            json={
                "text": text,
                "model_id": env("ELEVENLABS_MODEL", v.get("model", "eleven_multilingual_v2")),
                "voice_settings": {
                    "stability": v.get("stability", 0.45),
                    "similarity_boost": v.get("similarity_boost", 0.8),
                    "style": v.get("style", 0.15),
                    "use_speaker_boost": True,
                },
            },
            timeout=120,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
        mp3 = out_wav.with_suffix(".mp3")
        mp3.write_bytes(r.content)
        run_ffmpeg(["-i", str(mp3), "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(out_wav)])
        cache.write_text(text, encoding="utf-8")
        return wav_duration(out_wav), False

    if not allow_silent:
        raise VoiceNotConfigured(
            "ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID are not set. Add them (GitHub secrets for Actions, "
            ".env locally), or pass --allow-silent for a silent layout preview."
        )
    seconds = max(1.4, len(text.split()) / float(cfg.get("words_per_second", 2.6)))
    write_silence(out_wav, seconds)
    return seconds, True


# ------------------------------------------------------------------ word-timed narration
def _estimate_words(text: str, seconds: float) -> list[tuple[str, float, float]]:
    """Spread words over `seconds` by syllable weight, with pauses at punctuation."""
    import re
    words = text.split()
    def syl(w: str) -> float:
        w = re.sub(r"[^a-z0-9]", "", w.lower())
        if w.isdigit():
            return 1.0 + 0.8 * len(w)
        return max(1, len(re.findall(r"[aeiouy]+", w)))
    weights = [syl(w) + (1.6 if w[-1] in ".!?" else 0.8 if w[-1] in ",;:" else 0) for w in words]
    unit = seconds / max(sum(weights), 1e-6)
    out, t = [], 0.0
    for w, wt in zip(words, weights):
        speak = (wt - (1.6 if w[-1] in ".!?" else 0.8 if w[-1] in ",;:" else 0)) * unit
        out.append((w, round(t, 3), round(t + speak, 3)))
        t += wt * unit
    return out


def _alignment_words(text: str, al: dict) -> list[tuple[str, float, float]]:
    chars, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    out, cur, s0, e0 = [], "", None, 0.0
    for c, a, b in zip(chars, st, en):
        if c.isspace():
            if cur:
                out.append((cur, s0, e0)); cur, s0 = "", None
            continue
        if s0 is None:
            s0 = a
        cur += c; e0 = b
    if cur:
        out.append((cur, s0, e0))
    return [(w, round(a, 3), round(b, 3)) for w, a, b in out]


def synthesize_timed(text: str, out_wav: Path, allow_silent: bool = False) -> tuple[float, list, bool]:
    """Narration plus per-word (word, start, end) timings. Uses ElevenLabs' with-timestamps
    endpoint when configured; otherwise silent audio and estimated timings (preview only)."""
    import base64, json
    side = out_wav.with_suffix(".words.json")
    if out_wav.exists() and side.exists():
        d = json.loads(side.read_text(encoding="utf-8"))
        if d.get("text") == text:
            return wav_duration(out_wav), [tuple(w) for w in d["words"]], d.get("silent", False)
    if configured():
        v = load_brand().get("shorts", {}).get("voice", {})
        r = requests.post(
            f"{API}/text-to-speech/{env('ELEVENLABS_VOICE_ID')}/with-timestamps",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": env("ELEVENLABS_API_KEY")},
            json={"text": text, "model_id": env("ELEVENLABS_MODEL", v.get("model", "eleven_multilingual_v2")),
                  "voice_settings": {"stability": v.get("stability", 0.45), "similarity_boost": v.get("similarity_boost", 0.8),
                                     "style": v.get("style", 0.15), "use_speaker_boost": True}},
            timeout=180)
        if r.status_code >= 400:
            raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
        j = r.json()
        mp3 = out_wav.with_suffix(".mp3")
        mp3.write_bytes(base64.b64decode(j["audio_base64"]))
        run_ffmpeg(["-i", str(mp3), "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(out_wav)])
        words = _alignment_words(text, j.get("normalized_alignment") or j["alignment"]) if j.get("alignment") else None
        secs = wav_duration(out_wav)
        words = words if words and len(words) == len(text.split()) else _estimate_words(text, secs)
        silent = False
    elif allow_silent:
        cfg = load_brand().get("shorts", {})
        secs = max(1.2, len(text.split()) / float(cfg.get("words_per_second", 2.6)))
        write_silence(out_wav, secs)
        words, silent = _estimate_words(text, secs), True
    else:
        raise VoiceNotConfigured("ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID not set (use --allow-silent for a preview)")
    side.write_text(json.dumps({"text": text, "words": words, "silent": silent}), encoding="utf-8")
    return secs, words, silent
