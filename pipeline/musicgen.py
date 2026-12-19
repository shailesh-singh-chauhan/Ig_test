"""Built-in background music: a short, seamless loop made fresh for each video.

Used when no track is available in media/music (your Drive "Music" folder). Everything is
synthesised here with numpy, so there are no licences and no Content ID claims.

  upbeat (Shorts)   ~96-112 BPM: drone + pad + plucked arpeggio + soft kick, tabla-like hits, shaker
  calm   (long)     ~72-84 BPM:  drone + pad + sparse plucks, no drums

The key, chord progression, tempo and instrument balance come from the video id, so every video
sounds a little different but a re-render sounds the same. The loop is a whole number of bars and
wraps its release tails around, so ffmpeg can repeat it without a click. Beats are known exactly,
so the editor can cut on them without beat detection.
"""
from __future__ import annotations

import hashlib
import wave
from pathlib import Path

import numpy as np

SR = 44100
NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# scale degrees (semitones from the key) for chord roots, with chord quality
PROGRESSIONS = {
    "upbeat": [[(0, "M"), (7, "M"), (9, "m"), (5, "M")],     # I V vi IV
               [(0, "M"), (5, "M"), (9, "m"), (7, "M")],     # I IV vi V
               [(9, "m"), (5, "M"), (0, "M"), (7, "M")]],    # vi IV I V
    "calm":   [[(0, "M"), (4, "m"), (5, "M"), (7, "M")],     # I iii IV V
               [(9, "m"), (5, "M"), (0, "M"), (7, "M")],
               [(0, "M"), (9, "m"), (5, "M"), (5, "M")]],
}
KEYS = ["C", "D", "E", "F", "G", "A"]


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _chord(root: int, quality: str) -> list[int]:
    return [root, root + (4 if quality == "M" else 3), root + 7]


def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / max(decay, 1e-4))


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    """Cheap smoothing filter (moving average twice), good enough for pads."""
    k = max(1, int(SR / cutoff))
    w = np.ones(k) / k
    return np.convolve(np.convolve(x, w, mode="same"), w, mode="same")


def _add(buf: np.ndarray, sig: np.ndarray, start: int, pan: float) -> None:
    """Mix a mono signal into the stereo buffer (wrapping past the end, for seamless loops)."""
    left, right = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    idx = (start + np.arange(len(sig))) % len(buf)
    np.add.at(buf[:, 0], idx, sig * left)
    np.add.at(buf[:, 1], idx, sig * right)


def _pad(freqs: list[float], n: int, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f in freqs:
        for detune in (-0.12, 0.0, 0.11):
            ff = f * 2 ** (detune / 12)
            ph = rng.uniform(0, 2 * np.pi)
            for h, amp in ((1, 1.0), (2, 0.35), (3, 0.18), (4, 0.08)):
                out += amp * np.sin(2 * np.pi * ff * h * t + ph * h)
    fade = min(int(0.6 * SR), n // 3)
    shape = np.ones(n)
    shape[:fade] = np.linspace(0, 1, fade)
    shape[-fade:] = np.linspace(1, 0, fade)
    return _lowpass(out * shape, 1800) / (len(freqs) * 3)


def _drone(f: float, n: int) -> np.ndarray:
    """Tanpura-like drone: root and fifth with a slow shimmer in the upper harmonics."""
    t = np.arange(n) / SR
    out = np.zeros(n)
    for base, amp in ((f, 1.0), (f * 1.5, 0.6), (f * 2, 0.5)):
        for h in range(1, 7):
            shimmer = 0.6 + 0.4 * np.sin(2 * np.pi * (0.13 * h) * t + h)
            out += amp * shimmer * np.sin(2 * np.pi * base * h * t) / h ** 1.3
    return out / 6


def _pluck(f: float, dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for h, amp, decay in ((1, 1.0, 0.9), (2, 0.5, 0.5), (3, 0.3, 0.3), (4, 0.15, 0.2), (5, 0.1, 0.12)):
        out += amp * np.sin(2 * np.pi * f * h * t) * np.exp(-t / decay)
    return out * np.clip(t / 0.004, 0, 1) / 2


def _kick() -> np.ndarray:
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    freq = 50 + 70 * np.exp(-t / 0.04)
    return np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t / 0.12)


def _tabla(rng: np.random.Generator, high: bool) -> np.ndarray:
    """A tabla-ish hit: pitched membrane with a downward bend plus a little noise."""
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    f0 = (330 if high else 150) * (1 + 0.25 * np.exp(-t / 0.03))
    body = np.sin(2 * np.pi * np.cumsum(f0) / SR) * np.exp(-t / (0.09 if high else 0.16))
    noise = rng.standard_normal(n) * np.exp(-t / 0.01) * 0.3
    return body + np.diff(noise, prepend=0)


def _shaker(rng: np.random.Generator) -> np.ndarray:
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    x = np.diff(np.diff(rng.standard_normal(n), prepend=0), prepend=0)
    return x * np.exp(-t / 0.018) * np.clip(t / 0.005, 0, 1) * 0.25


def generate(out_wav: Path, seed: str, mood: str = "upbeat", bars: int = 16) -> dict:
    """Write a seamless stereo loop to out_wav. Returns {'bpm', 'loop_seconds', 'key'}."""
    rng = np.random.default_rng(int(hashlib.sha1(seed.encode()).hexdigest()[:12], 16))
    mood = mood if mood in PROGRESSIONS else "upbeat"
    bpm = float(rng.integers(96, 113) if mood == "upbeat" else rng.integers(72, 85))
    key = KEYS[int(rng.integers(len(KEYS)))]
    prog = PROGRESSIONS[mood][int(rng.integers(len(PROGRESSIONS[mood])))]
    beat = 60.0 / bpm
    bar = 4 * beat
    n = int(round(bars * bar * SR))
    buf = np.zeros((n, 2))
    tonic = 48 + NOTE[key]                     # around C3

    _add(buf, _drone(_hz(tonic - 12), n) * 0.16, 0, 0.0)
    for b in range(bars):
        root, q = prog[b % len(prog)]
        notes = _chord(tonic + root, q)
        start = int(b * bar * SR)
        _add(buf, _pad([_hz(m + 12) for m in notes], int(bar * SR * 1.25), rng) * 0.22, start, -0.2)
        # plucked arpeggio: 8ths when upbeat, quarters (and sparser) when calm
        step = beat / 2 if mood == "upbeat" else beat
        pattern = [0, 1, 2, 1, 0, 2, 1, 2] if mood == "upbeat" else [0, 2, 1, 2]
        for i, deg in enumerate(pattern):
            if mood == "calm" and rng.random() < 0.3:
                continue
            m = notes[deg] + 24 + (12 if (i == len(pattern) - 1 and rng.random() < 0.3) else 0)
            _add(buf, _pluck(_hz(m), 1.2) * 0.13, start + int(i * step * SR), 0.35 * (1 if i % 2 else -1))
        if mood == "upbeat" and b >= 1:        # drums come in after the first bar
            for k in range(4):
                t0 = start + int(k * beat * SR)
                if k in (0, 2):
                    _add(buf, _kick() * 0.32, t0, 0.0)
                _add(buf, _tabla(rng, high=k % 2 == 1) * (0.13 if k % 2 else 0.1), t0 + int(beat * SR / 2) * (k % 2), 0.15)
                _add(buf, _shaker(rng), t0 + int(beat * SR / 2), 0.4)

    buf /= np.max(np.abs(buf)) + 1e-9
    buf *= 0.89                                # about -1 dBFS
    pcm = (buf * 32767).astype("<i2")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return {"bpm": bpm, "loop_seconds": n / SR, "key": key, "mood": mood}


def grid(bpm: float, seconds: float) -> dict:
    """Exact beat grid of a generated loop for the editor (same shape as music.beat_grid)."""
    beat = 60.0 / bpm
    beats = [round(k * beat, 3) for k in range(int(seconds / beat) + 1)]
    return {"bpm": bpm, "beats": beats, "downbeats": beats[::4]}
