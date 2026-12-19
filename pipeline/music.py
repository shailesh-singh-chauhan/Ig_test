"""Background music: beat grid detection (for cutting on the beat) and the ducked mix.

Use only tracks you have the rights to (YouTube Audio Library, Pixabay Music, a paid
licence): put them in your Drive "Music" folder (or media/music/). Commercial chart songs get
Content ID claims. Without any track, pipeline/musicgen.py makes a royalty-free loop per video.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

from .media import ffmpeg_exe
from .settings import ROOT

MUSIC_DIR = ROOT / "media" / "music"
SR, HOP, NFFT = 22050, 512, 1024


def pick(name: str | None, seed: str) -> Path | None:
    if name:
        p = MUSIC_DIR / name
        if p.exists():
            return p
        print(f"  music {name} not found in media/music; continuing without")
        return None
    tracks = sorted(p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".flac"))
    if not tracks:
        return None
    return tracks[int(hashlib.sha1(seed.encode()).hexdigest(), 16) % len(tracks)]


def _decode(path: Path, seconds: float | None = None) -> np.ndarray:
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", str(path)]
    if seconds:
        cmd += ["-t", f"{seconds:.2f}"]
    cmd += ["-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def onset_envelope(x: np.ndarray) -> np.ndarray:
    """Spectral flux: how much new energy appears in each ~23 ms frame."""
    if len(x) < NFFT * 4:
        return np.zeros(1)
    frames = np.lib.stride_tricks.sliding_window_view(x, NFFT)[::HOP] * np.hanning(NFFT)
    mag = np.log1p(np.abs(np.fft.rfft(frames, axis=1)) * 10)
    flux = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    flux = flux - np.convolve(flux, np.ones(16) / 16, mode="same")       # remove slow loudness drift
    flux = np.maximum(flux, 0)
    return flux / (flux.max() + 1e-9)


def beat_grid(path: Path, seconds: float) -> dict:
    """{'bpm', 'beats': [s, ...], 'downbeats': [...]} for the first `seconds` of the track (cached)."""
    cache = path.with_suffix(path.suffix + f".beats{int(seconds)}.json")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    env = onset_envelope(_decode(path, seconds + 5))
    fps = SR / HOP
    smooth = np.convolve(env, [0.25, 0.5, 1.0, 0.5, 0.25], mode="same")     # tolerate fractional periods
    lags = np.arange(int(fps * 60 / 180), int(fps * 60 / 60) + 2)            # 60-180 BPM
    if len(smooth) <= lags[-1] * 2 or not smooth.any():
        res = {"bpm": 0, "beats": [], "downbeats": []}
    else:
        ac = np.array([np.dot(smooth[:-lag], smooth[lag:]) for lag in lags])
        bpm_of = 60 * fps / lags
        weight = np.exp(-0.5 * (np.log2(bpm_of / 110) / 0.9) ** 2)      # prefer ~110 BPM on octave ties
        i = int(np.argmax(ac * weight))
        if 0 < i < len(ac) - 1:                                            # parabolic refinement -> fractional lag
            a, b, c = ac[i - 1], ac[i], ac[i + 1]
            lag = lags[i] + 0.5 * (a - c) / (a - 2 * b + c + 1e-12)
        else:
            lag = float(lags[i])
        # double-time check: if half the lag scores nearly as well, the true beat is the faster one
        half = lag / 2
        if half >= lags[0]:
            ph = max(range(int(half) + 1), key=lambda o: sum(smooth[int(o + k * half)] for k in range(int((len(smooth) - o) / half))))
            on = sum(smooth[int(ph + k * half)] for k in range(0, int((len(smooth) - ph) / half), 2))
            off = sum(smooth[int(ph + k * half)] for k in range(1, int((len(smooth) - ph) / half), 2))
            if off > 0.6 * on:
                lag = half
        phase = max(range(int(lag) + 1), key=lambda o: sum(env[int(o + k * lag)] for k in range(int((len(env) - o) / lag))))
        beats = [float(round((phase + k * lag) / fps, 3)) for k in range(int((len(env) - phase) / lag) + 1)]
        beats = [b for b in beats if b <= seconds]
        strength = [sum(env[min(int(b * fps), len(env) - 1)] for b in beats[o::4]) for o in range(4)]
        o = int(np.argmax(strength)) if beats else 0
        res = {"bpm": round(60 * fps / lag, 1), "beats": beats, "downbeats": beats[o::4]}
    cache.write_text(json.dumps(res), encoding="utf-8")
    return res


def mix_args(voice_wav: Path, track: Path | None, seconds: float, sfx: Path | None = None) -> tuple[list[str], str]:
    """ffmpeg input args + filter graph producing [aout]: narration over music that ducks under
    speech, plus an optional sound-effects track (not ducked: effects sit on cuts, between words)."""
    norm = "loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    ins = ["-i", str(voice_wav)]
    sfx_in = None
    if track:
        ins += ["-stream_loop", "-1", "-i", str(track)]
    if sfx:
        sfx_in = ins.count("-i")          # index of the next input (-stream_loop args don't count)
        ins += ["-i", str(sfx)]
    if not track:
        if sfx_in is None:
            return ins, f"[0:a]{norm}"
        return ins, (f"[{sfx_in}:a]aresample=44100,volume=0.8[fx];"
                     f"[0:a][fx]amix=inputs=2:duration=first:normalize=0,{norm}")
    fade_out = max(0.0, seconds - 2.5)
    graph = (
        "[0:a]asplit=2[v][sc];"
        f"[1:a]aresample=44100,volume=0.30,afade=t=in:d=1.5,afade=t=out:st={fade_out:.2f}:d=2.5[m];"
        "[m][sc]sidechaincompress=threshold=0.02:ratio=9:attack=15:release=450:makeup=1[duck];"
    )
    if sfx_in is None:
        return ins, graph + f"[v][duck]amix=inputs=2:duration=first:normalize=0,{norm}"
    return ins, graph + (f"[{sfx_in}:a]aresample=44100,volume=0.8[fx];"
                         f"[v][duck][fx]amix=inputs=3:duration=first:normalize=0,{norm}")
