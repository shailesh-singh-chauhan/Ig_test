"""Turn a ShortScript (content/shorts/<id>/short.json) into a 1080x1920 MP4.

  per scene: ElevenLabs narration -> Pexels portrait clip (or branded still with slow zoom)
             -> headline/handle/progress layer + word-chunk captions timed to the narration
  then:      scenes concatenated, narration muxed, loudness normalised to -14 LUFS

All overlays are PNGs rendered by Playwright from templates/short_layer.html, so
fonts and the rupee sign render the same as on the carousels.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import broll, voice
from .media import concat_wavs, run_ffmpeg
from .models import ShortScript
from .settings import SHORTS_DIR, TEMPLATES_DIR, load_brand

W, H, FPS = 1080, 1920, 30
TAIL = 0.30  # seconds of breathing room after each scene's narration
BANNED = ("hidden gem", "paradise", "breathtaking", "bucket list", "wanderlust", "vibes")

_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=select_autoescape(["html"]))


# ---------------------------------------------------------------- io
def short_dir(sid: str) -> Path:
    return SHORTS_DIR / sid


def load_short(sid: str) -> ShortScript:
    return ShortScript.model_validate_json((short_dir(sid) / "short.json").read_text(encoding="utf-8"))


def save_short(s: ShortScript, sid: str) -> None:
    d = short_dir(sid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "short.json").write_text(s.model_dump_json(indent=2), encoding="utf-8")


def video_path(sid: str) -> Path:
    return short_dir(sid) / f"{sid}.mp4"


# ---------------------------------------------------------------- validation
def validate(s: ShortScript) -> list[str]:
    cfg = load_brand()["shorts"]
    p: list[str] = []
    n = len(s.scenes)
    if not 4 <= n <= 9:
        p.append(f"{n} scenes; need 4-9")
    words = sum(len(sc.voiceover.split()) for sc in s.scenes)
    if not cfg["min_words"] <= words <= cfg["max_words"]:
        p.append(f"{words} spoken words; need {cfg['min_words']}-{cfg['max_words']} (about {cfg['max_seconds']} s max)")
    if s.scenes and len(s.scenes[0].voiceover.split()) > 15:
        p.append("scene 1 (the hook) is over 15 words")
    for i, sc in enumerate(s.scenes, 1):
        if len(sc.voiceover.split()) > 38:
            p.append(f"scene {i} voiceover over 38 words")
        if sc.onscreen and len(sc.onscreen) > 40:
            p.append(f"scene {i} onscreen over 40 chars")
        if sc.tag and len(sc.tag) > 14:
            p.append(f"scene {i} tag over 14 chars")
        if not (sc.media_id or sc.ai_image_prompt or sc.broll_query):
            p.append(f"scene {i} has no background: set media_id, ai_image_prompt or broll_query")
        if sc.media_id:
            from . import library
            item = library.get(sc.media_id)
            if not item:
                p.append(f"scene {i} media_id {sc.media_id} not in the library")
            elif item["status"] != "ready":
                p.append(f"scene {i} media {sc.media_id} not described yet")
            elif sc.media_start is not None and item["kind"] == "video" and sc.media_start >= item["duration"]:
                p.append(f"scene {i} media_start beyond clip length {item['duration']} s")
    if len(s.title) > 90:
        p.append("title over 90 chars")
    if not 3 <= len(s.hashtags) <= 5 or any(not h.startswith("#") for h in s.hashtags):
        p.append("need 3-5 hashtags, each starting with #")
    if not 5 <= len(s.tags) <= 20:
        p.append("need 5-20 YouTube tags")
    if len(", ".join(s.tags)) > 450:
        p.append("YouTube tags too long in total (450 chars)")
    if "#" in s.ig_caption or "#" in s.yt_description:
        p.append("no hashtags inside ig_caption / yt_description")
    if len(s.ig_caption) > 1000:
        p.append("ig_caption over 1000 chars")
    text = " ".join([s.title, s.yt_description, s.ig_caption] + [sc.voiceover for sc in s.scenes]).lower()
    p += [f"banned phrase: {b}" for b in BANNED if b in text]
    return p


# ---------------------------------------------------------------- captions
def chunk_words(text: str, max_words: int = 4) -> list[list[str]]:
    chunks, cur = [], []
    for w in text.split():
        cur.append(w)
        if len(cur) >= max_words or re.search(r"[.,!?;:]$", w):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def caption_timings(text: str, speech: float, scene: float) -> list[tuple[list[str], float, float]]:
    """Spread chunks over the narration in proportion to their length; the last one holds to scene end."""
    chunks = chunk_words(text)
    weights = [sum(len(w) for w in c) + 2 * len(c) for c in chunks]
    total = sum(weights) or 1
    out, t = [], 0.0
    for i, (c, wt) in enumerate(zip(chunks, weights)):
        end = scene if i == len(chunks) - 1 else t + speech * wt / total
        out.append((c, t, end))
        t = end
    return out


# ---------------------------------------------------------------- layers
def render_layers(s: ShortScript, build: Path, timings: list, need_card: list[bool],
                  ai: list[bool] | None = None) -> list[dict]:
    from playwright.sync_api import sync_playwright

    brand = load_brand()
    theme = brand["carousel"]["theme"]
    tpl = _env.get_template("short_layer.html")
    n = len(s.scenes)
    scenes: list[dict] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)

        def shot(path: Path, transparent: bool = True, **ctx) -> Path:
            page.set_content(tpl.render(theme=theme, **ctx))
            page.screenshot(path=str(path), omit_background=transparent)
            return path

        for i, sc in enumerate(s.scenes):
            entry: dict = {
                "frame": shot(build / f"frame_{i:02d}.png", mode="frame", tag=sc.tag, onscreen=sc.onscreen,
                              handle=brand["handle"], progress=round((i + 1) / n * 100),
                              ai_badge=bool(ai and ai[i])),
                "caps": [],
                "card": None,
            }
            for k, (words, a, b) in enumerate(timings[i]):
                p = shot(build / f"cap_{i:02d}_{k:02d}.png", mode="caption",
                         words=[(w, bool(re.search(r"[0-9₹]", w))) for w in words])
                entry["caps"].append((p, a, b))
            if need_card[i]:
                entry["card"] = shot(build / f"card_{i:02d}.png", transparent=False, mode="bg",
                                     ghost=(sc.tag or sc.onscreen or "")[:18], photo=None)
            scenes.append(entry)
        browser.close()
    return scenes


# ---------------------------------------------------------------- backgrounds
def scene_background(sc, build: Path, used: set) -> dict | None:
    """{'kind': 'video'|'still', 'path', 'start', 'fit', 'ai', 'media_id'} or None (branded card)."""
    from . import aiimage, library
    if sc.media_id:
        item = library.get(sc.media_id)
        if item and item["status"] == "ready":
            path = library.fetch_original(item)
            if item["kind"] == "photo":
                return {"kind": "still", "path": path, "ai": False, "media_id": item["id"]}
            start = sc.media_start
            if start is None:
                segs = item.get("best_segments") or []
                start = segs[0]["start"] if segs else 0.0
            return {"kind": "video", "path": path, "start": float(start), "ai": False, "media_id": item["id"],
                    "fit": item["orientation"] != "portrait"}  # landscape -> full frame on a blurred fill
        print(f"  media {sc.media_id} missing or not described; falling back")
    if sc.ai_image_prompt:
        p = aiimage.try_generate(sc.ai_image_prompt, "9:16")
        if p:
            return {"kind": "still", "path": p, "ai": True}
    if sc.broll_query:
        clip = broll.find_clip(sc.broll_query, build, used)
        if clip:
            is_ai = clip.name.startswith("hf_ai_")
            return {"kind": "video", "path": clip, "start": 0.0, "fit": False, "ai": is_ai, "loop": True}
    return None


# ---------------------------------------------------------------- video
def scene_video(bg_src: dict | None, layer: dict, frames: int, out: Path) -> None:
    args: list[str] = []
    grade = "eq=brightness=-0.04:saturation=1.1"
    if bg_src and bg_src["kind"] == "video":
        if bg_src.get("start"):
            args += ["-ss", f"{bg_src['start']:.2f}"]
        args += ["-stream_loop", "-1", "-i", str(bg_src["path"])]
        if bg_src.get("fit"):
            bg = (f"[0:v]fps={FPS},split[a][b];"
                  f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,"
                  f"eq=brightness=-0.18[blur];"
                  f"[b]scale={W}:-2,{grade}[fg];[blur][fg]overlay=0:(H-h)/2,setsar=1[bg]")
        else:
            bg = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},"
                  f"{grade}[bg]")
    else:
        still = bg_src["path"] if bg_src else layer["card"]
        args += ["-i", str(still)]
        # cover-crop first so photos of any shape are never stretched, then a slow Ken Burns zoom
        bg = (f"[0:v]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
              f"zoompan=z='min(zoom+0.0006,1.12)':x='iw/2-(iw/zoom/2)':"
              f"y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},setsar=1[bg]")
    args += ["-i", str(layer["frame"])]
    graph = [bg, "[bg][1:v]overlay=0:0[v0]"]
    last = "v0"
    for k, (png, a, b) in enumerate(layer["caps"]):
        args += ["-i", str(png)]
        graph.append(f"[{last}][{k + 2}:v]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[v{k + 1}]")
        last = f"v{k + 1}"
    args += ["-filter_complex", ";".join(graph), "-map", f"[{last}]", "-frames:v", str(frames), "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS),
             str(out)]
    run_ffmpeg(args)


def render_short(s: ShortScript, sid: str, allow_silent: bool = False) -> tuple[Path, float, bool]:
    """Returns (mp4 path, seconds, silent?)."""
    build = short_dir(sid) / "_build"
    build.mkdir(parents=True, exist_ok=True)

    # 1. narration, one file per scene
    speech, wavs, silent = [], [], False
    for i, sc in enumerate(s.scenes):
        wav = build / f"vo_{i:02d}.wav"
        secs, was_silent = voice.synthesize(sc.voiceover, wav, allow_silent=allow_silent)
        speech.append(secs)
        wavs.append(wav)
        silent = silent or was_silent
    frames = [math.ceil((sp + TAIL) * FPS) for sp in speech]
    scene_len = [f / FPS for f in frames]
    concat_wavs(wavs, [L - sp for L, sp in zip(scene_len, speech)], build / "voice.wav")

    # 2. backgrounds
    used: set[int] = set()
    clips = [scene_background(sc, build, used) for sc in s.scenes]

    # 3. overlay layers
    timings = [caption_timings(sc.voiceover, sp, L) for sc, sp, L in zip(s.scenes, speech, scene_len)]
    layers = render_layers(s, build, timings, [c is None for c in clips], [bool(c and c["ai"]) for c in clips])

    # 4. one clip per scene, identical encoding so concat can stream-copy
    parts = []
    for i, (clip, layer, f) in enumerate(zip(clips, layers, frames)):
        out = build / f"scene_{i:02d}.mp4"
        scene_video(clip, layer, f, out)
        parts.append(out)

    # 5. join + narration
    lst = build / "scenes.txt"
    lst.write_text("".join("file '" + p.resolve().as_posix().replace("'", "'\\''") + "'\n" for p in parts),
                   encoding="utf-8")
    final = video_path(sid)
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(build / "voice.wav"),
                "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
                "-shortest", "-movflags", "+faststart", str(final)])
    from . import library
    library.mark_used([c.get("media_id") for c in clips if c], f"short:{sid}")
    return final, sum(scene_len), silent


def uses_ai(s: ShortScript) -> bool:
    from . import broll, higgsfield
    return any(
        (sc.ai_image_prompt and not sc.media_id)
        or (sc.broll_query and not sc.media_id and higgsfield.cached_video_path(sc.broll_query).exists())
        for sc in s.scenes
    )
