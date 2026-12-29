"""Narration: ElevenLabs (your cloned voice) or Google Gemini TTS (free tier, AI Studio key).

Which one is used: brand.yaml shorts.voice.provider = auto | local | elevenlabs | gemini.
auto = ElevenLabs when configured, else Gemini when configured, else local Piper/macOS say
when available. Gemini and local TTS do not provide word timestamps, so caption timing is
estimated from the trimmed audio (close, not frame-exact).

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
    """ElevenLabs keys are present."""
    return bool(env("ELEVENLABS_API_KEY") and env("ELEVENLABS_VOICE_ID"))


def _vcfg() -> dict:
    return load_brand().get("shorts", {}).get("voice", {})


_FORMAT: str | None = None      # "short" / "long": set per video by the storyteller
_DONE = 0                       # beats voiced so far in the current video
_ELEVEN_OFF: str = ""           # why ElevenLabs stopped working in this run (plan, quota, key)


def use_format(fmt: str | None) -> None:
    """Called at the start of each video: picks the provider for that format, resets the counter."""
    global _FORMAT, _DONE
    _FORMAT, _DONE = fmt, 0


def provider() -> str | None:
    """'elevenlabs', 'gemini', 'local' or None (nothing configured). Long videos use
    shorts.voice.long_provider when set (e.g. gemini, to keep ElevenLabs credits for Shorts).
    If ElevenLabs refused this run (free plan, quota, bad key), Gemini takes over."""
    cfg = _vcfg()
    want = (env("VOICE_PROVIDER")
            or (cfg.get("long_provider") if _FORMAT == "long" else None)
            or cfg.get("provider", "auto")).lower()
    if _ELEVEN_OFF and want in ("auto", "elevenlabs") and env("GEMINI_API_KEY"):
        return "gemini"
    if want == "elevenlabs":
        return "elevenlabs" if configured() else None
    if want == "gemini":
        if env("GEMINI_API_KEY"):
            return "gemini"
        from . import local_tts
        return "local" if local_tts.available() else None
    if want == "local":
        from . import local_tts
        return "local" if local_tts.available() else None
    if configured():
        return "elevenlabs"
    if env("GEMINI_API_KEY"):
        return "gemini"
    from . import local_tts
    return "local" if local_tts.available() else None


GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _pace(wav: Path, words: int, hindi: bool) -> None:
    """Gemini often reads Hindi slowly. Speed a slow line up to the target pace (pitch kept, at most
    1.3x) so Shorts fit their limit. Target: shorts.voice.gemini.target_wps (Hindi) / words_per_second."""
    g = _vcfg().get("gemini", {})
    target = float(g.get("target_wps_hindi", 2.3) if hindi else load_brand().get("shorts", {}).get("words_per_second", 2.6))
    secs = wav_duration(wav)
    if secs <= 0 or words < 3:
        return
    factor = min(float(g.get("max_speedup", 1.3)), secs / (words / target))
    if factor <= 1.04:
        return
    tmp = wav.with_name(wav.stem + ".pace.wav")
    run_ffmpeg(["-i", str(wav), "-af", f"atempo={factor:.3f}", "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(tmp)])
    tmp.replace(wav)


def gemini_tts(text: str, out_wav: Path) -> None:
    """Gemini TTS -> 44.1 kHz mono 16-bit WAV, leading/trailing silence trimmed.
    Tries each model in shorts.voice.gemini.models; retries rate limits with back-off."""
    import base64
    import time
    g = _vcfg().get("gemini", {})
    models = [env("GEMINI_TTS_MODEL")] if env("GEMINI_TTS_MODEL") else g.get(
        "models", ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"])
    style = " ".join(str(g.get("style", "Say this like a friendly Indian travel vlogger")).split()).rstrip(" :.")

    def body_for(styled: bool) -> dict:
        # Gemini TTS takes delivery directions as a short "Say ...: <text>" prefix. A separate
        # instruction paragraph gets read out loud (seen in the first renders), so keep it one line.
        prompt = f"{style}: {text}" if styled and style else text
        return {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": g.get("voice", "Kore")}}},
            },
        }

    import re as _re
    hindi = bool(_re.search(r"[\u0900-\u097f]", text))

    def too_long(secs: float) -> bool:
        """Far longer than the words need -> the direction was probably spoken too.
        Hindi is spoken a little slower than English, so it gets more room before a retry."""
        wps = float(load_brand().get("shorts", {}).get("words_per_second", 2.6)) * (0.8 if hindi else 1.0)
        return secs > 2.0 * len(text.split()) / wps + 2.0

    last = ""
    styled = True
    for model in models:
        for attempt in range(5):
            r = requests.post(GEMINI_API.format(model=model), headers={"x-goog-api-key": env("GEMINI_API_KEY")},
                              json=body_for(styled), timeout=180)
            if r.status_code == 429 or r.status_code >= 500:
                last = f"{model}: {r.status_code} {r.text[:200]}"
                if "PerDay" in r.text or "per day" in r.text.lower():
                    break  # daily quota gone: try the next model
                time.sleep(min(60, 8 * (attempt + 1)))
                continue
            if r.status_code >= 400:
                last = f"{model}: {r.status_code} {r.text[:300]}"
                break
            parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            audio = next((pt["inlineData"] for pt in parts if pt.get("inlineData")), None)
            if not audio:
                last = f"{model}: no audio in the response"
                break
            rate = 24000
            if "rate=" in audio.get("mimeType", ""):
                rate = int(audio["mimeType"].split("rate=")[1].split(";")[0])
            raw = out_wav.with_suffix(".pcm")
            raw.write_bytes(base64.b64decode(audio["data"]))
            trim = ("silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,"
                    "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.1,areverse")
            run_ffmpeg(["-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", str(raw), "-af", trim,
                        "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(out_wav)])
            raw.unlink(missing_ok=True)
            secs = wav_duration(out_wav)
            if too_long(secs):
                if styled:
                    print(f"  TTS ran long ({secs:.1f} s for {len(text.split())} words): retrying without the style direction")
                    styled = False
                    continue
                out_wav.unlink(missing_ok=True)
                raise RuntimeError(f"Gemini TTS audio is {secs:.1f} s for {len(text.split())} words even without "
                                   "a style direction; refusing to use it")
            _pace(out_wav, len(text.split()), hindi)
            return
    raise RuntimeError(f"Gemini TTS failed ({last}). Free-tier limits reset daily; re-run the render later.")


def synthesize(text: str, out_wav: Path, allow_silent: bool = False) -> tuple[float, bool]:
    """Write narration for `text` to out_wav (44.1 kHz mono 16-bit). Returns (seconds, was_silent)."""
    cache = out_wav.with_suffix(".txt")
    if out_wav.exists() and cache.exists() and cache.read_text(encoding="utf-8") == text:
        return wav_duration(out_wav), False

    cfg = load_brand().get("shorts", {})
    if provider() == "elevenlabs":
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
            if _eleven_refused(r):
                return synthesize(text, out_wav, allow_silent)
            raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
        mp3 = out_wav.with_suffix(".mp3")
        mp3.write_bytes(r.content)
        run_ffmpeg(["-i", str(mp3), "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(out_wav)])
        cache.write_text(text, encoding="utf-8")
        return wav_duration(out_wav), False

    if provider() == "gemini":
        gemini_tts(text, out_wav)
        cache.write_text(text, encoding="utf-8")
        return wav_duration(out_wav), False

    if provider() == "local":
        from . import local_tts
        local_tts.synthesize(text, out_wav)
        cache.write_text(text, encoding="utf-8")
        return wav_duration(out_wav), False

    if not allow_silent:
        raise VoiceNotConfigured(
            "No voice configured: set GEMINI_API_KEY (free Google TTS) or ELEVENLABS_API_KEY + "
            "ELEVENLABS_VOICE_ID. Add them (GitHub secrets for Actions, "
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
    def pause(w: str) -> float:
        return 1.6 if w[-1] in ".!?।" else 0.8 if w[-1] in ",;:" else 0
    def syl(w: str) -> float:
        dev = re.findall(r"[\u0904-\u0914]|[\u0915-\u0939\u0958-\u095f](?!\u094d)", w)
        if dev:   # Hindi: one syllable per independent vowel or consonant not joined by a virama
            return max(1, len(dev))
        w = re.sub(r"[^a-z0-9]", "", w.lower())
        if w.isdigit():
            return 1.0 + 0.8 * len(w)
        return max(1, len(re.findall(r"[aeiouy]+", w)))
    weights = [syl(w) + pause(w) for w in words]
    unit = seconds / max(sum(weights), 1e-6)
    out, t = [], 0.0
    for w, wt in zip(words, weights):
        speak = (wt - pause(w)) * unit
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


def _eleven_refused(r) -> bool:
    """A plan/quota/key problem (not a one-off): switch this run to Gemini if a video hasn't started."""
    global _ELEVEN_OFF
    if r.status_code in (401, 402, 403, 429) or "quota" in r.text.lower():
        _ELEVEN_OFF = f"ElevenLabs {r.status_code}: {r.text[:160]}"
        print(f"  {_ELEVEN_OFF}\n  -> using the free Gemini voice instead for the rest of this run")
        return _DONE == 0 and bool(env("GEMINI_API_KEY"))
    return False


def synthesize_timed(text: str, out_wav: Path, allow_silent: bool = False) -> tuple[float, list, bool]:
    """Narration plus per-word (word, start, end) timings. Uses ElevenLabs' with-timestamps
    endpoint when configured; otherwise silent audio and estimated timings (preview only)."""
    import base64, json
    side = out_wav.with_suffix(".words.json")
    if out_wav.exists() and side.exists():
        d = json.loads(side.read_text(encoding="utf-8"))
        if d.get("text") == text:
            return wav_duration(out_wav), [tuple(w) for w in d["words"]], d.get("silent", False)
    if provider() == "elevenlabs":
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
            if _eleven_refused(r):
                return synthesize_timed(text, out_wav, allow_silent)
            raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
        j = r.json()
        mp3 = out_wav.with_suffix(".mp3")
        mp3.write_bytes(base64.b64decode(j["audio_base64"]))
        run_ffmpeg(["-i", str(mp3), "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(out_wav)])
        words = _alignment_words(text, j.get("normalized_alignment") or j["alignment"]) if j.get("alignment") else None
        secs = wav_duration(out_wav)
        words = words if words and len(words) == len(text.split()) else _estimate_words(text, secs)
        silent = False
    elif provider() == "gemini":
        gemini_tts(text, out_wav)
        secs = wav_duration(out_wav)
        words, silent = _estimate_words(text, secs), False
    elif provider() == "local":
        from . import local_tts
        local_tts.synthesize(text, out_wav)
        secs = wav_duration(out_wav)
        words, silent = _estimate_words(text, secs), False
    elif allow_silent:
        cfg = load_brand().get("shorts", {})
        secs = max(1.2, len(text.split()) / float(cfg.get("words_per_second", 2.6)))
        write_silence(out_wav, secs)
        words, silent = _estimate_words(text, secs), True
    else:
        raise VoiceNotConfigured("No voice configured: set GEMINI_API_KEY (free Google TTS) or "
                                 "ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID (use --allow-silent for a preview)")
    side.write_text(json.dumps({"text": text, "words": words, "silent": silent}), encoding="utf-8")
    global _DONE
    _DONE += 1
    return secs, words, silent
