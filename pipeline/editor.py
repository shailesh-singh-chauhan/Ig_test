"""Render an EDL from storyteller.plan() into a finished MP4 (9:16 Short or 16:9 long video).

Each shot is encoded on its own with identical settings, so the final join is a lossless
stream copy; then narration (+ ducked music) is mixed, normalised and muxed.
"""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import finish, music
from .media import run_ffmpeg
from .settings import ROOT, TEMPLATES_DIR, load_brand


def A(p: str) -> str:
    """EDL paths are repo-relative."""
    return str(p if Path(p).is_absolute() else ROOT / p)

_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=select_autoescape(["html"]))


# ------------------------------------------------------------------ overlay PNGs
def render_pngs(edl: dict, build: Path) -> None:
    """Adds 'png' to every overlay, chapter/card shot, plus edl['ai_png']."""
    from playwright.sync_api import sync_playwright
    brand = load_brand()
    W, H = edl["W"], edl["H"]
    tpl = _env.get_template("video_layer.html")
    base = {"W": W, "H": H, "theme": brand["carousel"]["theme"], "handle": brand["handle"]}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)

        def shot(name: str, transparent: bool = True, **ctx) -> str:
            path = build / name
            page.set_content(tpl.render(**base, **ctx))
            page.screenshot(path=str(path), omit_background=transparent)
            return str(path)

        for i, ov in enumerate(edl["overlays"]):
            ctx = {k: v for k, v in ov.items() if k not in ("type", "start", "end")}
            ov["png"] = shot(f"ov_{i:03d}.png", mode=ov["type"], **ctx)
        for i, sh in enumerate(edl["shots"]):
            if sh["type"] == "chapter":
                sh["png"] = shot(f"chapter_{i:03d}.png", False, mode="chapter", title=sh["title"], num=sh["num"])
            elif sh["type"] == "card":
                sh["png"] = shot(f"card_{i:03d}.png", False, mode="card", ghost=sh["ghost"])
        edl["ai_png"] = shot("ai_badge.png", mode="ai")
        browser.close()


def fit_still(src: str, W: int, H: int, out: Path) -> str:
    """Whole picture on a blurred, darkened fill of itself (for mismatched aspect ratios)."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    bg = ImageOps.fit(im, (W, H)).filter(ImageFilter.GaussianBlur(40))
    bg = ImageEnhance.Brightness(bg).enhance(0.6)
    fg = ImageOps.contain(im, (W, H))
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    bg.save(out, "JPEG", quality=92)
    return str(out)


# ------------------------------------------------------------------ one shot
def zoompan(motion: str, frames: int, W: int, H: int) -> str:
    fast = motion.startswith("fast_")
    m = motion.replace("fast_", "")
    amt = 0.2 if fast else 0.1
    N = max(frames - 1, 1)
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if m == "in":
        z, x, y = f"1+{amt}*on/{N}", cx, cy
    elif m == "out":
        z, x, y = f"{1 + amt}-{amt}*on/{N}", cx, cy
    elif m == "right":
        z, x, y = f"{1 + amt}", f"(iw-iw/zoom)*on/{N}", cy
    elif m == "left":
        z, x, y = f"{1 + amt}", f"(iw-iw/zoom)*(1-on/{N})", cy
    else:
        z, x, y = "1", cx, cy
    return (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps=30,setsar=1")


def render_shot(sh: dict, edl: dict, build: Path, out: Path, prev_png: Path | None = None,
                tail_png: Path | None = None) -> None:
    """tail_png: also save this shot's last frame *without* captions/headlines, for the next
    shot's transition (so old text doesn't fly across the cut)."""
    W, H, fps = edl["W"], edl["H"], edl["fps"]
    frames = sh["f1"] - sh["f0"]
    dur = frames / fps
    t0 = sh["f0"] / fps
    args: list[str] = []
    if sh["type"] == "video":
        if sh.get("in"):
            args += ["-ss", f"{sh['in']:.2f}"]
        if sh.get("loop"):
            args += ["-stream_loop", "-1"]
        args += ["-i", A(sh["path"])]
        slow = f"setpts=PTS/{sh['speed']}," if sh.get("speed", 1.0) < 0.999 else ""
        grade = finish.grade_chain(sh, edl, build, A(sh["path"])) or "null"
        if sh.get("fit"):
            bg = (f"[0:v]{slow}fps={fps},split[a][b];"
                  f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.18[blur];"
                  f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease,{grade}[fg];"
                  f"[blur][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[bg]")
        else:
            bg = f"[0:v]{slow}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps},{grade}[bg]"
    else:
        if sh["type"] in ("chapter", "card"):
            img, motion = sh["png"], ("in" if sh["type"] == "card" else "none")
        else:
            img = fit_still(A(sh["path"]), W, H, build / f"fit_{sh['f0']}.jpg") if sh.get("fit") else A(sh["path"])
            motion = sh.get("motion", "in")
        args += ["-i", img]
        grade = finish.grade_chain(sh, edl, build, img) if sh["type"] == "still" else ""
        bg = f"[0:v]{zoompan(motion, frames, W, H)}{',' + grade if grade else ''}[bg]"

    graph, last, idx = [bg], "bg", 1
    # transition first, so captions and headlines sit steady on top of it
    tr = sh.get("transition", "cut")
    if tr == "flash":
        steps, last = finish.transition_graph(tr, last, idx, W, H, fps)
        graph += steps
    elif tr != "cut" and prev_png is not None:
        if tr == "zoom":   # zoompan turns the single frame into the transition's frames itself
            args += ["-i", str(prev_png)]
        else:
            args += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", str(prev_png)]
        steps, last = finish.transition_graph(tr, last, idx, W, H, fps)
        graph += steps
        idx += 1
    if tail_png is not None:
        graph.append(f"[{last}]split[main][tsrc]")
        graph.append(f"[tsrc]select='eq(n\\,{frames - 1})'[tail]")
        last = "main"
    layers = [(o["png"], o["start"], o["end"]) for o in edl["overlays"]
              if o["start"] < sh["end"] and o["end"] > sh["start"] and sh["type"] != "chapter"]
    if sh.get("ai"):
        layers.append((edl["ai_png"], sh["start"], sh["end"]))
    for png, a, b in layers:
        args += ["-i", png]
        en = f":enable='between(t,{max(a - t0, 0):.3f},{b - t0:.3f})'" if (a > sh["start"] or b < sh["end"]) else ""
        graph.append(f"[{last}][{idx}:v]overlay=0:0{en}[o{idx}]")
        last, idx = f"o{idx}", idx + 1
    fades = []
    if sh.get("fade_in"):
        fades.append(f"fade=t=in:st=0:d={sh['fade_in']}")
    if sh.get("fade_out"):
        fades.append(f"fade=t=out:st={max(dur - sh['fade_out'], 0):.3f}:d={sh['fade_out']}")
    if fades:
        graph.append(f"[{last}]{','.join(fades)}[faded]")
        last = "faded"
    args += ["-filter_complex", ";".join(graph), "-map", f"[{last}]", "-frames:v", str(frames), "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(fps), str(out)]
    if tail_png is not None:
        args += ["-map", "[tail]", "-frames:v", "1", "-update", "1", str(tail_png)]
    run_ffmpeg(args)


# ------------------------------------------------------------------ whole video
def render(edl: dict, out_mp4: Path, progress: bool = True) -> Path:
    build = out_mp4.parent / "_build"
    build.mkdir(parents=True, exist_ok=True)
    render_pngs(edl, build)
    finish.assign_transitions(edl)
    parts = []
    shots = edl["shots"]
    for i, sh in enumerate(shots):
        part = build / f"shot_{i:03d}.mp4"
        prev_png = build / f"tail_{i - 1:03d}.png" if i else None
        if not (prev_png and prev_png.exists() and sh.get("transition", "cut") not in ("cut", "flash")):
            prev_png = None
        nxt = shots[i + 1] if i + 1 < len(shots) else None
        tail = build / f"tail_{i:03d}.png" if nxt and nxt.get("transition", "cut") not in ("cut", "flash") else None
        if tail is not None:
            tail.unlink(missing_ok=True)
        render_shot(sh, edl, build, part, prev_png, tail)
        parts.append(part)
        if progress and (i % 10 == 9 or i == len(edl["shots"]) - 1):
            print(f"  shots {i + 1}/{len(edl['shots'])}")
    lst = build / "shots.txt"
    lst.write_text("".join("file '" + p.resolve().as_posix().replace("'", "'\\''") + "'\n" for p in parts), encoding="utf-8")
    joined = build / "video_only.mp4"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])

    track = Path(A(edl["music"])) if edl.get("music") else None
    sfx = finish.sfx_track(edl, build / "sfx.wav")
    ins, graph = music.mix_args(Path(A(edl["voice"])), track, edl["total"], sfx)
    audio = build / "mix.wav"
    run_ffmpeg([*ins, "-filter_complex", graph, "-map", "[aout]", "-t", f"{edl['frames'] / edl['fps']:.3f}",
                "-ar", "44100", "-ac", "2", str(audio)])
    run_ffmpeg(["-i", str(joined), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_mp4)])
    if edl.get("format") == "short" and track:
        # Instagram copy without our background music: Instagram adds a song from its own library on top
        ins2, graph2 = music.mix_args(Path(A(edl["voice"])), None, edl["total"], sfx)
        audio2 = build / "mix_voice.wav"
        run_ffmpeg([*ins2, "-filter_complex", graph2, "-map", "[aout]", "-t", f"{edl['frames'] / edl['fps']:.3f}",
                    "-ar", "44100", "-ac", "2", str(audio2)])
        run_ffmpeg(["-i", str(joined), "-i", str(audio2), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                    str(out_mp4.with_name(out_mp4.stem + "_voice.mp4"))])
    (out_mp4.parent / "edl.rendered.json").write_text(json.dumps(edl, indent=1, ensure_ascii=False), encoding="utf-8")
    return out_mp4


# ------------------------------------------------------------------ thumbnails
def _thumbnail_from_frame(text: str, tag: str | None, mp4: Path, out: Path,
                          width: int, height: int, frame_at: float) -> Path:
    """Render a branded cover from a real frame of the final video."""
    import base64
    import re
    from playwright.sync_api import sync_playwright
    from .media import run_ffmpeg

    brand = load_brand()
    pic = out.with_name("thumb_src.jpg")
    pic.unlink(missing_ok=True)
    run_ffmpeg(["-ss", f"{max(frame_at, 0):.2f}", "-i", str(mp4), "-frames:v", "1",
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
                "-q:v", "2", str(pic)])
    text = (text or "CHALAIN GHOOMNE").strip()
    max_words = 5 if height > width else 6
    words = [[w, bool(re.search(r"[0-9₹]", w))] for w in text.split()][:max_words]
    uri = "data:image/jpeg;base64," + base64.b64encode(pic.read_bytes()).decode() if pic.exists() else None
    tpl = _env.get_template("video_layer.html")
    png = out.with_suffix(".png")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_content(tpl.render(W=width, H=height, theme=brand["carousel"]["theme"],
                                    handle=brand["handle"], mode="thumb", photo=uri,
                                    words=words, tag=tag or "TRAVEL GUIDE"))
        page.screenshot(path=str(png))
        browser.close()
    from PIL import Image
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.open(png).convert("RGB").save(out, "JPEG", quality=91, optimize=True)
    png.unlink(missing_ok=True)
    pic.unlink(missing_ok=True)
    return out


def thumbnail(story, edl: dict, mp4: Path, out: Path) -> Path:
    """Create a landscape 1280x720 long-video cover or portrait 1080x1920 Short/Reel cover."""
    is_short = edl.get("format") == "short"
    width, height = (1080, 1920) if is_short else (1280, 720)
    frame_at = 1.0
    if not is_short:
        # Prefer a real, non-AI picture from the opening 30 seconds.
        for sh in edl["shots"]:
            if sh["start"] > 30:
                break
            if sh["type"] in ("video", "still") and not sh.get("ai"):
                frame_at = (sh["start"] + sh["end"]) / 2
                break
    text = story.thumbnail_text or (story.beats[0].onscreen or story.title)
    return _thumbnail_from_frame(text, story.beats[0].tag, mp4, out, width, height, frame_at)


def short_thumbnail(title: str, onscreen: str | None, tag: str | None,
                    mp4: Path, out: Path) -> Path:
    """Create the portrait cover for the legacy ShortScript renderer."""
    return _thumbnail_from_frame(onscreen or title, tag, mp4, out, 1080, 1920, 1.0)
