"""Finishing pass for story videos: colour grading, transitions and sound effects.

All three are plain FFmpeg / numpy, so they cost nothing and run on GitHub Actions.
Settings live in config/brand.yaml under `video_style` (each part can be switched off).

GRADE        Every real shot (your clips, stock, photos) is first *corrected* from a sampled
             frame: partial grey-world white balance, exposure towards a common mid-grey and a
             gentle levels stretch, so clips from five different stock sites match. Then one
             channel *look* is applied on top (S-curve, warm highlights / cool shadows, a little
             saturation, soft vignette). Graphics (cards, chapter cards, maps) are not graded.
TRANSITIONS  Chosen per cut from the story: inside a beat it is a hard cut (what editors do
             most); at a new beat it depends on energy and format: zoom-through and whip-pans
             on fast Shorts beats, a short flash on reveals, crossfades on calm long-form beats.
             The outgoing shot's last frame is laid over the start of the incoming shot, so
             timing stays frame-exact with the narration and the final join is still lossless.
SOUND FX     Synthesised (no licensing questions): whoosh under zoom/whip transitions and map
             routes, a low hit on flashes and the hook, a soft pop when a Short's headline
             changes, ticks as a route reaches each stop. Mixed under the voice.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

from .media import run_ffmpeg
from .settings import cfg, load_brand

SR = 44100
_TRANSITION_DEFAULT = {"fade": 0.4, "zoom": 0.3, "whip": 0.24, "flash": 0.22}
LOOKS = {   # brand.yaml video_style.looks can override or add looks
    "warm": {"curves": "0/0.025 0.25/0.21 0.5/0.5 0.75/0.79 1/0.975",
             "colorbalance": "rs=-0.03:gs=0.0:bs=0.045:rh=0.045:gh=0.01:bh=-0.04", "saturation": 1.1},
    "neutral": {"curves": "0/0.015 0.25/0.23 0.5/0.5 0.75/0.77 1/0.985", "colorbalance": "", "saturation": 1.04},
}


def transition_seconds() -> dict:
    return cfg("video_style.transition_seconds", _TRANSITION_DEFAULT)


def style() -> dict:
    s = {"grade": "warm", "transitions": True, "sfx": True, "sfx_volume": 0.55, "vignette": True}
    s.update(load_brand().get("video_style") or {})
    return s


# ------------------------------------------------------------------ colour grading
_stats_cache: dict[str, dict | None] = {}


def _sample(src: str, t: float, build: Path, is_video: bool) -> dict | None:
    """Mean RGB (0-1) and 2nd/98th luma percentiles of one downscaled frame."""
    key = f"{src}@{t:.2f}"
    if key in _stats_cache:
        return _stats_cache[key]
    from PIL import Image
    try:
        if is_video:
            png = build / f"probe_{abs(hash(key)) % 10**10}.png"
            run_ffmpeg(["-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", "-vf", "scale=160:-2", str(png)])
            im = Image.open(png).convert("RGB")
        else:
            im = Image.open(src).convert("RGB")
            im.thumbnail((160, 160))
        a = np.asarray(im, dtype=np.float32) / 255.0
        luma = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        st = {"rgb": a.reshape(-1, 3).mean(0).tolist(), "luma": float(luma.mean()),
              "p2": float(np.percentile(luma, 2)), "p98": float(np.percentile(luma, 98))}
    except Exception as e:  # noqa: BLE001 - grading is cosmetic, never fail the render for it
        print(f"  grade probe skipped ({str(e)[:60]})")
        st = None
    _stats_cache[key] = st
    return st


def correction(st: dict | None) -> list[str]:
    """Per-shot normalisation filters from frame stats."""
    if not st:
        return []
    f = []
    r, g, b = st["rgb"]
    grey = (r + g + b) / 3
    if grey > 0.04:  # partial grey-world white balance (50 %), clamped so sunsets stay warm
        gains = [min(max((grey / max(c, 1e-3)) ** 0.5, 0.88), 1.12) for c in (r, g, b)]
        if max(abs(x - 1) for x in gains) > 0.015:
            f.append("colorchannelmixer=rr={:.3f}:gg={:.3f}:bb={:.3f}".format(*gains))
    lo, hi = st["p2"], st["p98"]
    if hi - lo > 0.2 and (lo > 0.04 or hi < 0.9):  # flat or washed-out: stretch part of the way
        imin = round(min(lo, 0.12) * 0.6, 3)
        imax = round(1 - (1 - max(hi, 0.75)) * 0.6, 3)
        f.append(f"colorlevels=rimin={imin}:gimin={imin}:bimin={imin}:rimax={imax}:gimax={imax}:bimax={imax}")
    m = min(max(st["luma"], 0.05), 0.95)
    gamma = min(max(math.log(0.44) / math.log(m), 0.8), 1.25)  # exposure towards mid-grey
    if abs(gamma - 1) > 0.03:
        f.append(f"eq=gamma={1 / gamma:.3f}")
    return f


def look(W: int, H: int) -> list[str]:
    s = style()
    name = s.get("grade", "warm")
    if name == "off":
        return []
    looks = {**LOOKS, **(s.get("looks") or {})}
    lk = {**LOOKS["neutral"], **looks.get(name, LOOKS["warm"])}
    f = []
    if lk.get("curves"):
        f.append(f"curves=master='{lk['curves']}'")
    if lk.get("colorbalance"):
        f.append(f"colorbalance={lk['colorbalance']}")
    if float(lk.get("saturation", 1)) != 1:
        f.append(f"eq=saturation={float(lk['saturation'])}")
    if s.get("vignette", True):
        f.append("vignette=angle=PI/5.5")
    return f


def grade_chain(sh: dict, edl: dict, build: Path, src: str) -> str:
    """Comma-joined grade filters for a real shot ('' when grading is off or it's a graphic)."""
    if style().get("grade", "warm") == "off" or sh.get("graphic") or sh.get("ai"):
        return ""
    is_video = sh["type"] == "video"
    t = (sh.get("in") or 0.0) + (min((sh["end"] - sh["start"]) * 0.5, 2.0) if is_video else 0)
    parts = correction(_sample(src, t, build, is_video)) + look(edl["W"], edl["H"])
    return ",".join(parts)


# ------------------------------------------------------------------ transitions
def assign_transitions(edl: dict) -> None:
    """Sets shot['transition'] for every shot (the cut *into* that shot)."""
    shots = edl["shots"]
    on = style().get("transitions", True)
    short = edl["format"] == "short"
    flip = 0
    for i, sh in enumerate(shots):
        sh.setdefault("transition", "cut")
        if not on or i == 0:
            sh["transition"] = "cut"
            continue
        prev = shots[i - 1]
        if "chapter" in (sh["type"], prev["type"]) or sh.get("fade_in") or prev.get("fade_out"):
            sh["transition"] = "cut"      # chapter cards already fade in and out
            continue
        if sh.get("beat") == prev.get("beat"):
            sh["transition"] = "cut"
            continue
        energy, role = sh.get("energy", "mid"), sh.get("role", "")
        if role in ("payoff", "tension") and energy == "high":
            t = "flash"
        elif short:
            t = ("zoom", "whip")[flip % 2] if energy != "low" else "fade"
            flip += 1
        elif energy == "low" or role in ("recap", "promise"):
            t = "fade"
        elif energy == "high":
            t = ("zoom", "whip")[flip % 2]
            flip += 1
        else:
            t = "fade" if flip % 3 == 0 else "cut"
            flip += 1
        dur = (sh["f1"] - sh["f0"]) / edl["fps"]
        if dur < transition_seconds().get(t, 0) * 2.2:
            t = "cut"                      # too short to carry a transition
        sh["transition"] = t


def last_frame(mp4: Path, out: Path) -> Path:
    run_ffmpeg(["-sseof", "-0.08", "-i", str(mp4), "-frames:v", "1", "-update", "1", str(out)])
    return out


def transition_graph(kind: str, last: str, idx: int, W: int, H: int, fps: int) -> tuple[list[str], str]:
    """Filter steps that lay the previous shot's last frame (input #idx) over the start of this
    shot. Returns (filters, new last label)."""
    d = float(transition_seconds()[kind])
    n = max(int(round(d * fps)), 2)
    g: list[str] = []
    if kind == "flash":
        g.append(f"[{last}]fade=t=in:st=0:d={d}:color=white[tr]")
        return g, "tr"
    if kind == "fade":
        g.append(f"[{idx}:v]format=rgba,fade=t=out:st=0:d={d}:alpha=1[pv]")
        g.append(f"[{last}][pv]overlay=0:0:shortest=0:eof_action=pass:enable='lt(t,{d})'[tr]")
        return g, "tr"
    if kind == "zoom":  # previous frame rushes towards the camera and dissolves
        g.append(f"[{idx}:v]scale={W * 2}:{H * 2},zoompan=z='1+0.55*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                 f":d={n}:s={W}x{H}:fps={fps},format=rgba,fade=t=out:st=0:d={d}:alpha=1,setpts=PTS-STARTPTS[pv]")
        g.append(f"[{last}][pv]overlay=0:0:eof_action=pass:enable='lt(t,{d})'[tr0]")
        g.append(f"[tr0]gblur=sigma=12:steps=1:enable='lt(t,{d * 0.7:.3f})'[tr]")
        return g, "tr"
    # whip: previous frame is yanked out to the left with heavy horizontal motion blur
    g.append(f"[{idx}:v]format=rgba[pv]")
    g.append(f"[{last}][pv]overlay=x='-{W}*pow(t/{d},2)':y=0:eof_action=pass:enable='lt(t,{d})'[tr0]")
    g.append(f"[tr0]gblur=sigma=45:sigmaV=0.01:steps=2:enable='lt(t,{d * 0.85:.3f})'[tr]")
    return g, "tr"


# ------------------------------------------------------------------ sound effects
def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) / max(decay, 1e-4))


def _lowpass_sweep(x: np.ndarray, f_start: float, f_peak: float, f_end: float) -> np.ndarray:
    """One-pole low-pass whose cutoff sweeps up then down (the 'swish')."""
    n = len(x)
    half = n // 2
    fc = np.concatenate([np.geomspace(f_start, f_peak, half), np.geomspace(f_peak, f_end, n - half)])
    a = 1 - np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(n):
        acc += a[i] * (x[i] - acc)
        y[i] = acc
    return y


def synth(kind: str, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if kind == "whoosh":
        n = int(0.5 * SR)
        noise = rng.standard_normal(n).astype(np.float64)
        y = _lowpass_sweep(noise, 250, 5200, 600) - _lowpass_sweep(noise, 80, 400, 80) * 0.6
        t = np.linspace(0, 1, n)
        env = np.sin(np.pi * t) ** 2.2
        y = y * env
    elif kind == "hit":
        n = int(0.7 * SR)
        t = np.arange(n) / SR
        f = 48 + 60 * np.exp(-t * 18)
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.004, 0.22)
        y += rng.standard_normal(n) * _env(n, 0.001, 0.02) * 0.35
    elif kind == "pop":
        n = int(0.09 * SR)
        t = np.arange(n) / SR
        f = 950 - 4000 * t
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.025)
    elif kind == "tick":
        n = int(0.05 * SR)
        t = np.arange(n) / SR
        y = (np.sin(2 * np.pi * 2300 * t) * 0.6 + rng.standard_normal(n) * 0.25) * _env(n, 0.0008, 0.008)
    else:
        raise ValueError(kind)
    return (y / (np.abs(y).max() + 1e-9)).astype(np.float32)


_GAIN_DEFAULT = {"whoosh": 0.5, "hit": 0.7, "pop": 0.35, "tick": 0.3}
# where the sound's "moment" is inside the sample (so a whoosh peaks on the cut)
CENTER = {"whoosh": 0.25, "hit": 0.0, "pop": 0.0, "tick": 0.0}


def sfx_events(edl: dict) -> list[tuple[float, str]]:
    ev: list[tuple[float, str]] = []
    for sh in edl["shots"]:
        t = sh["f0"] / edl["fps"]
        tr = sh.get("transition", "cut")
        if tr in ("zoom", "whip"):
            ev.append((t, "whoosh"))
        elif tr == "flash":
            ev.append((t, "hit"))
        if sh["type"] == "chapter":
            ev.append((t + 0.05, "whoosh"))
        for e in sh.get("sfx", []):
            ev.append((t + e["t"], e["kind"]))
    if edl["format"] == "short":
        ev.append((0.0, "hit"))
        seen = set()
        for ov in edl["overlays"]:
            if ov["type"] == "frame" and ov.get("onscreen") and ov["start"] > 0.2 and ov["start"] not in seen:
                seen.add(ov["start"])
                ev.append((ov["start"], "pop"))
    # thin out: nothing within 0.12 s of another sound of the same kind
    ev.sort()
    out: list[tuple[float, str]] = []
    for t, k in ev:
        if not any(k == k2 and abs(t - t2) < 0.12 for t2, k2 in out):
            out.append((t, k))
    return out


def sfx_track(edl: dict, out: Path) -> Path | None:
    s = style()
    if not s.get("sfx", True):
        return None
    ev = sfx_events(edl)
    if not ev:
        return None
    total = edl["frames"] / edl["fps"]
    buf = np.zeros(int(total * SR) + SR, dtype=np.float32)
    cache: dict[str, np.ndarray] = {}
    gains = cfg("video_style.sfx_gain", _GAIN_DEFAULT)
    for i, (t, k) in enumerate(ev):
        if k not in cache:
            cache[k] = synth(k, seed=len(cache))
        smp = cache[k] * float(gains.get(k, 0.4)) * float(s.get("sfx_volume", 0.55))
        a = int(max(t - CENTER[k], 0) * SR)
        b = min(a + len(smp), len(buf))
        buf[a:b] += smp[: b - a]
    buf = np.clip(buf[: int(total * SR)], -1, 1)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((buf * 32767).astype("<i2").tobytes())
    return out
