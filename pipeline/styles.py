"""Trend-driven carousel styles.

A style is a JSON file in config/styles/<slug>.json (StyleSpec below): which cover, slide and CTA
layout to use, the colour grade, fonts, colours, and the kind of photos that suit it (brightness,
saturation, warmth, contrast, light). Claude writes new styles after researching what travel
creators are doing now (see .claude/skills/trend-carousel/SKILL.md); this module renders any
post whose post.json has `"layout": "styled", "style": "<slug>"`.

Photos come from the owner's library (photo_id) or licensed stock (stock_query: Pixabay, Unsplash,
Openverse CC0/BY, Wikimedia CC0/BY, Pexels), ranked by how well they fit the style's palette.
Stock credits go to photo_credit.txt and from there into the caption.

Layout building blocks (add new ones here when a trend needs them):
  covers : split_letters, title_overlay, framed_magazine
  slides : full_bleed, framed, polaroid, diptych
  ctas   : photo_line, solid_text
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import List, Literal, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from pydantic import BaseModel, Field

from .gallery import H, W, _shadow_text, _spaced, fit
from .settings import CONFIG_DIR, ROOT, load_brand

STYLES_DIR = CONFIG_DIR / "styles"
FONTS = ROOT / "assets" / "fonts"


# ------------------------------------------------------------------ spec
class Palette(BaseModel):
    """Ranges (0-1) a photo should fall in to suit the style; used to rank candidates."""
    brightness: List[float] = Field(default=[0.25, 0.65], description="mean luminance")
    saturation: List[float] = Field(default=[0.15, 0.55], description="mean HSV saturation")
    warmth: List[float] = Field(default=[-0.05, 0.2], description="mean red minus blue")
    contrast: List[float] = Field(default=[0.15, 0.32], description="luminance standard deviation")


class StyleSpec(BaseModel):
    slug: str
    name: str
    summary: str = Field(description="What it looks like, in one or two sentences")
    why_trending: str = Field(default="", description="What the research found and why it works (saves, shares, dwell time)")
    sources: List[str] = Field(default_factory=list, description="Articles/pages the trend was seen in (no copying of anyone's posts)")
    updated: str = Field(default_factory=lambda: date.today().isoformat())
    grade: str = Field(default="moody_teal_orange", description="one of GRADES")
    grade_overrides: dict = Field(default_factory=dict)
    palette: Palette = Field(default_factory=Palette)
    prefer_light: List[str] = Field(default_factory=list, description="words matched in photo descriptions/tags: golden, sunset, dusk, blue hour, night, mist, snow...")
    fonts: dict = Field(default_factory=lambda: {"title": "Poppins-Medium.ttf", "label": "Poppins-Regular.ttf", "body": "Lora-Italic.ttf"})
    colors: dict = Field(default_factory=lambda: {"bg": "#0b0d12", "text": "#ffffff", "ink": "#16181d", "accent": "#e8a33d"})
    uppercase_titles: bool = True
    cover: Literal["split_letters", "title_overlay", "framed_magazine"] = "title_overlay"
    slide: Literal["full_bleed", "framed", "polaroid", "diptych"] = "full_bleed"
    cta: Literal["photo_line", "solid_text"] = "photo_line"
    label: Literal["bottom_spaced", "top_left", "under_photo", "none"] = "bottom_spaced"
    min_slides: int = 7
    max_slides: int = 10
    use_for: str = Field(default="", description="Which topics this style suits")
    avoid: str = Field(default="", description="What not to do with it")


def path(slug: str) -> Path:
    return STYLES_DIR / f"{slug}.json"


def load(slug: str) -> StyleSpec:
    return StyleSpec.model_validate_json(path(slug).read_text(encoding="utf-8"))


def all_styles() -> list[StyleSpec]:
    return [StyleSpec.model_validate_json(p.read_text(encoding="utf-8")) for p in sorted(STYLES_DIR.glob("*.json"))]


# ------------------------------------------------------------------ colour grades
GRADES = {
    "moody_teal_orange": dict(gamma=1.12, sat=0.86, green=0.18, sh=(-0.035, 0.012, 0.045), hi=(0.05, 0.018, -0.035),
                              lift=0.035, crush=0.03, contrast=1.08, vignette=0.32, grain=0.012),
    "warm_film": dict(gamma=1.0, sat=0.8, green=0.12, sh=(0.03, 0.012, -0.01), hi=(0.04, 0.03, 0.0),
                      lift=0.075, crush=0.05, contrast=0.95, vignette=0.2, grain=0.026),
    "clean_bright": dict(gamma=0.92, sat=1.05, green=0.05, sh=(0, 0, 0.01), hi=(0.01, 0.01, 0),
                         lift=0.02, crush=0.01, contrast=1.02, vignette=0.0, grain=0.0),
    "cool_blue_hour": dict(gamma=1.08, sat=0.9, green=0.2, sh=(-0.02, 0.0, 0.06), hi=(0.03, 0.012, -0.01),
                           lift=0.03, crush=0.02, contrast=1.1, vignette=0.3, grain=0.01),
    "mono": dict(gamma=1.05, sat=0.0, green=0.0, sh=(0, 0, 0), hi=(0, 0, 0),
                 lift=0.03, crush=0.02, contrast=1.2, vignette=0.25, grain=0.02),
}


def grade(img: Image.Image, name: str = "moody_teal_orange", **over) -> Image.Image:
    p = {**GRADES.get(name, GRADES["moody_teal_orange"]), **over}
    a = np.asarray(img.convert("RGB")).astype(np.float32) / 255.0
    a = a ** p["gamma"]
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])[..., None]
    green = np.clip((a[..., 1:2] - np.maximum(a[..., 0:1], a[..., 2:3])) * 4, 0, 1)
    a = lum + (a - lum) * (p["sat"] - p["green"] * green)
    sh = np.clip(1 - lum * 2.2, 0, 1)
    hi = np.clip((lum - 0.55) * 2.2, 0, 1)
    a = a + sh * np.array(p["sh"]) + hi * np.array(p["hi"])
    a = np.clip(0.5 + (np.clip(a, 0, 1) - 0.5) * p["contrast"], 0, 1)
    a = a * a * (3 - 2 * a) * 0.35 + a * 0.65
    a = p["lift"] + a * (1 - p["lift"] - p["crush"])
    if p["vignette"]:
        yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32)
        r = np.sqrt(((xx - a.shape[1] / 2) / (a.shape[1] / 2)) ** 2 + ((yy - a.shape[0] / 2) / (a.shape[0] / 2)) ** 2)
        a = a * (1 - p["vignette"] * np.clip(r - 0.55, 0, 1) ** 1.5)[..., None]
    if p["grain"]:
        a = a + np.random.default_rng(7).normal(0, p["grain"], a.shape[:2])[..., None]
    out = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return out.filter(ImageFilter.UnsharpMask(radius=1.4, percent=55, threshold=3))


# ------------------------------------------------------------------ photo fit
def _open(p: Path) -> Image.Image:
    """Open a photo the right way up (stock photos often rely on the EXIF orientation tag)."""
    return ImageOps.exif_transpose(Image.open(p))


def features(path_: Path) -> dict:
    """Colour/tone numbers (0-1) of a photo, plus a perceptual hash for spotting near-duplicates."""
    im = _open(path_).convert("RGB")
    im.thumbnail((256, 256))
    a = np.asarray(im).astype(np.float32) / 255.0
    lum = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    mx, mn = a.max(axis=2), a.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    g = np.asarray(im.convert("L").resize((9, 8))).astype(np.int16)
    dhash = int("".join("1" if b else "0" for b in (g[:, 1:] > g[:, :-1]).flatten()), 2)
    return {"brightness": float(lum.mean()), "saturation": float(sat.mean()),
            "warmth": float((a[..., 0] - a[..., 2]).mean()), "contrast": float(lum.std()),
            "portrait": im.height > im.width, "dhash": dhash}


def _in_range(v: float, lo: float, hi: float) -> float:
    if lo <= v <= hi:
        return 1.0
    d = lo - v if v < lo else v - hi
    return math.exp(-(d / 0.08) ** 2)


def fit_score(f: dict, style: StyleSpec, text: str = "", quality: int = 3) -> float:
    pal = style.palette
    s = (_in_range(f["brightness"], *pal.brightness) + _in_range(f["saturation"], *pal.saturation)
         + _in_range(f["warmth"], *pal.warmth) + _in_range(f["contrast"], *pal.contrast)) / 4
    t = text.lower()
    s += 0.15 * sum(1 for w in style.prefer_light if w.lower() in t)
    s += 0.08 * (quality - 3)
    return round(s, 3)


def similar(a: int, b: int, max_bits: int = 14) -> bool:
    return bin(a ^ b).count("1") <= max_bits


def rank_library(style: StyleSpec, place: str = "", min_quality: int = 4) -> list[dict]:
    from . import library
    out = []
    for it in library.load_catalog():
        if it.get("kind") != "photo" or it.get("status") != "ready" or (it.get("quality") or 0) < min_quality:
            continue
        if place and place.lower() not in (it.get("location") or "").lower():
            continue
        p = library.ROOT / it["file"]
        if not p.exists():
            continue
        f = features(p)
        text = " ".join([it.get("description", ""), " ".join(it.get("tags") or [])])
        out.append({"id": it["id"], "score": fit_score(f, style, text, it.get("quality") or 3),
                    "location": it.get("location", ""), "description": it.get("description", ""),
                    "used": len(it.get("used_in") or []), "dhash": f["dhash"], "path": p})
    out.sort(key=lambda r: (-r["score"], r["used"]))
    keep: list[dict] = []
    for r in out:                                     # drop near-duplicates of better-scoring shots
        if not any(similar(r["dhash"], k["dhash"]) for k in keep):
            keep.append(r)
    return keep


class Picker:
    """Resolves each slide's photo: library id, or the best-fitting licensed stock photo for a query."""

    def __init__(self, style: StyleSpec):
        self.style, self.used, self.hashes, self.credits = style, set(), [], []
        self.ai_generated = False

    def library(self, pid: str | None) -> Path | None:
        from . import library
        it = library.get(pid) if pid else None
        p = (library.ROOT / it["file"]) if it else None
        if p and p.exists():
            self.hashes.append(features(p)["dhash"])
            return p
        return None

    def stock(self, query: str | None) -> Path | None:
        if not query:
            return None
        from . import stock
        try:
            found = stock.search(query, kind="photo", orientation="portrait",
                                 sources=stock.configured_sources(), long_edge=1350)[:10]
        except Exception as e:  # noqa: BLE001
            print(f"  stock search '{query}' failed: {e}")
            found = []
        best, best_s = None, -1.0
        for a in found:
            if a.key in self.used:
                continue
            try:
                p = stock.download(a)
                f = features(p)
            except Exception as e:  # noqa: BLE001
                print(f"  stock photo skipped: {e}")
                continue
            if any(similar(f["dhash"], h) for h in self.hashes):
                continue
            s = fit_score(f, self.style, a.query) + (0.1 if a.orientation == "portrait" else 0) - 0.02 * a.rank
            if s > best_s:
                best, best_s = (a, p, f), s
        if not best:
            # Styled layouts also get an illustrated fallback when the licensed search is empty.
            from . import aiimage
            generated = aiimage.try_generate(
                f"Editorial travel illustration inspired by {query}; generic scenery, not an exact depiction of a real landmark",
                "4:5",
            )
            if generated:
                self.ai_generated = True
                self.credits.append(f"AI-generated illustration: {query}")
                self.hashes.append(features(generated)["dhash"])
                return generated
            return None
        a, p, f = best
        self.used.add(a.key)
        self.hashes.append(f["dhash"])
        self.credits.append(a.credit())
        return p

    def get(self, pid: str | None, query: str | None) -> Path | None:
        return self.library(pid) or self.stock(query)


# ------------------------------------------------------------------ drawing helpers
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for f in (FONTS / name, FONTS / "Poppins-Regular.ttf"):
        try:
            return ImageFont.truetype(str(f), size)
        except OSError:
            continue
    return ImageFont.load_default()


def _rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _darken(img: Image.Image, start: float, strength: float, top: bool = False) -> Image.Image:
    a = np.asarray(img).astype(np.float32)
    yy = np.arange(img.height)[:, None, None] / img.height
    ramp = np.clip((start - yy) / start, 0, 1) if top else np.clip((yy - start) / (1 - start), 0, 1)
    return Image.fromarray(np.clip(a * (1 - strength * ramp), 0, 255).astype(np.uint8))


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def _label(img: Image.Image, text: str, st: StyleSpec, where: str):
    if not text or where == "none":
        return img
    if where == "bottom_spaced":
        img = _darken(img, 0.8, 0.45)
        _spaced(ImageDraw.Draw(img), (W / 2, H - 70), text.upper(), _font(st.fonts.get("label", "Poppins-Regular.ttf"), 24),
                _rgb(st.colors.get("text", "#ffffff")), 5)
    elif where == "top_left":
        img = _darken(img, 0.2, 0.45, top=True)
        ImageDraw.Draw(img).text((56, 56), text.upper(), font=_font(st.fonts.get("label", "Poppins-Regular.ttf"), 26),
                                 fill=_rgb(st.colors.get("text", "#ffffff")))
    return img


def _g(img: Image.Image, st: StyleSpec) -> Image.Image:
    return grade(img, st.grade, **st.grade_overrides)


# ------------------------------------------------------------------ covers
def cover_split_letters(photos: list[Path], word: str, sub: list[str], st: StyleSpec, handle: str) -> Image.Image:
    letters = list(word.upper())
    n = len(letters)
    canvas = Image.new("RGB", (W, H), _rgb(st.colors.get("bg", "#0b0d12")))
    edges = [round(i * W / n) for i in range(n + 1)]
    for i in range(n):
        canvas.paste(_g(fit(_open(photos[i % len(photos)]), edges[i + 1] - edges[i], H), st), (edges[i], 0))
    a = np.asarray(canvas).astype(np.float32)
    yy = np.arange(H)[:, None, None]
    canvas = Image.fromarray(np.clip(a * (1 - 0.28 * np.exp(-((yy - H * 0.36) ** 2) / (2 * (H * 0.14) ** 2))), 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(canvas)
    for x in edges[1:-1]:
        d.line([(x, 0), (x, H)], fill=_rgb(st.colors.get("bg", "#0b0d12")), width=3)
    big = _font(st.fonts.get("title", "Poppins-Medium.ttf"), int(min(220, 0.95 * W / n)))
    small = _font(st.fonts.get("label", "Poppins-Regular.ttf"), 20 if n >= 6 else 24)
    for i, ch in enumerate(letters):
        cx = (edges[i] + edges[i + 1]) / 2
        _shadow_text(canvas, (cx, H * 0.34), ch, big, fill=_rgb(st.colors.get("text", "#ffffff")))
        if i < len(sub) and sub[i]:
            sh = Image.new("L", canvas.size, 0)
            _spaced(ImageDraw.Draw(sh), (cx, H * 0.34 + big.size * 0.66), sub[i].upper(), small, 170, 2)
            canvas.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(5)))
            _spaced(ImageDraw.Draw(canvas), (cx, H * 0.34 + big.size * 0.66), sub[i].upper(), small, (245, 245, 245), 2)
    if handle:
        _spaced(ImageDraw.Draw(canvas), (W - 40 - 14 * len(handle), 46), handle, _font("Poppins-Light.ttf", 22), (235, 235, 235), 2)
    return canvas


def cover_title_overlay(photo_: Path, title: str, kicker: str, st: StyleSpec, handle: str) -> Image.Image:
    img = _darken(_g(fit(_open(photo_), W, H), st), 0.45, 0.75)
    d = ImageDraw.Draw(img)
    t = title.upper() if st.uppercase_titles else title
    size = 150
    f = _font(st.fonts.get("title", "Anton-Regular.ttf"), size)
    lines = _wrap(d, t, f, W - 120)
    while len(lines) > 3 and size > 80:
        size -= 10
        f = _font(st.fonts.get("title", "Anton-Regular.ttf"), size)
        lines = _wrap(d, t, f, W - 120)
    y = H - 110 - len(lines) * size * 1.02
    if kicker:
        kf = _font(st.fonts.get("label", "Poppins-Regular.ttf"), 26)
        x = 62
        for c in kicker.upper():
            d.text((x, y - 44), c, font=kf, fill=_rgb(st.colors.get("accent", "#e8a33d")))
            x += d.textlength(c, font=kf) + 3
    for ln in lines:
        d.text((60, y), ln, font=f, fill=_rgb(st.colors.get("text", "#ffffff")))
        y += size * 1.02
    if handle:
        _spaced(d, (W / 2, 60), handle, _font("Poppins-Light.ttf", 22), (235, 235, 235), 3)
    return img


def cover_framed_magazine(photo_: Path, title: str, kicker: str, st: StyleSpec, handle: str) -> Image.Image:
    bg, ink = _rgb(st.colors.get("bg", "#f3efe7")), _rgb(st.colors.get("ink", "#16181d"))
    img = Image.new("RGB", (W, H), bg)
    m, top, ph = 64, 150, 860
    img.paste(_g(fit(_open(photo_), W - 2 * m, ph), st), (m, top))
    d = ImageDraw.Draw(img)
    brand = str(load_brand().get("name", "")).upper()
    _spaced(d, (W / 2, 78), brand, _font(st.fonts.get("label", "Poppins-Regular.ttf"), 26), ink, 8)
    d.line([(m, 112), (W - m, 112)], fill=ink, width=2)
    tf = _font(st.fonts.get("title", "Lora.ttf"), 92)
    lines = _wrap(d, title if not st.uppercase_titles else title.upper(), tf, W - 2 * m)[:2]
    y = top + ph + 40
    for ln in lines:
        d.text((m, y), ln, font=tf, fill=ink)
        y += 100
    if kicker:
        d.text((m, y + 6), kicker, font=_font(st.fonts.get("body", "Lora-Italic.ttf"), 34), fill=ink)
    if handle:
        d.text((W - m, H - 50), handle, font=_font("Poppins-Light.ttf", 22), fill=ink, anchor="rs")
    return img


# ------------------------------------------------------------------ slides
def slide_full_bleed(p: Path, label: str, st: StyleSpec) -> Image.Image:
    return _label(_g(fit(_open(p), W, H), st), label, st, st.label)


def slide_framed(p: Path, label: str, st: StyleSpec) -> Image.Image:
    bg, ink = _rgb(st.colors.get("bg", "#f3efe7")), _rgb(st.colors.get("ink", "#16181d"))
    img = Image.new("RGB", (W, H), bg)
    m = 64
    img.paste(_g(fit(_open(p), W - 2 * m, H - 2 * m - 110), st), (m, m))
    if label:
        ImageDraw.Draw(img).text((m, H - m - 70), label, font=_font(st.fonts.get("body", "Lora-Italic.ttf"), 38), fill=ink)
    return img


def slide_polaroid(p: Path, label: str, st: StyleSpec, i: int) -> Image.Image:
    bg = _rgb(st.colors.get("bg", "#e9e4da"))
    img = Image.new("RGB", (W, H), bg)
    a = np.asarray(img).astype(np.float32) + np.random.default_rng(i).normal(0, 4, (H, W, 1))   # paper texture
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    cw, chh, pad = 860, 1120, 40
    card = Image.new("RGB", (cw, chh), (250, 248, 243))
    card.paste(_g(fit(_open(p), cw - 2 * pad, cw - 2 * pad + 160), st), (pad, pad))
    if label:
        ImageDraw.Draw(card).text((cw / 2, chh - 95), label, font=_font(st.fonts.get("body", "Lora-Italic.ttf"), 40),
                                  fill=_rgb(st.colors.get("ink", "#16181d")), anchor="mm")
    angle = (-2.2, 1.6, -1.2, 2.4)[i % 4]
    card = card.convert("RGBA").rotate(angle, resample=Image.BICUBIC, expand=True)
    shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
    shadow.putalpha(card.getchannel("A").point(lambda v: 90 if v else 0))
    x, y = (W - card.width) // 2, (H - card.height) // 2
    img.paste(shadow.filter(ImageFilter.GaussianBlur(18)), (x + 10, y + 18), shadow.filter(ImageFilter.GaussianBlur(18)))
    img.paste(card, (x, y), card)
    return img


def slide_diptych(p1: Path, p2: Path | None, label: str, st: StyleSpec) -> Image.Image:
    bg = _rgb(st.colors.get("bg", "#0b0d12"))
    img = Image.new("RGB", (W, H), bg)
    if not p2:
        return slide_full_bleed(p1, label, st)
    hh = (H - 12) // 2
    img.paste(_g(fit(_open(p1), W, hh), st), (0, 0))
    img.paste(_g(fit(_open(p2), W, hh), st), (0, hh + 12))
    return _label(img, label, st, st.label if st.label != "under_photo" else "bottom_spaced")


# ------------------------------------------------------------------ ctas
def cta_photo_line(p: Path, line: str, st: StyleSpec, handle: str) -> Image.Image:
    img = _darken(_g(fit(_open(p), W, H), st), 0.55, 0.7)
    _shadow_text(img, (W / 2, H - 230), line, _font(st.fonts.get("title", "Poppins-Medium.ttf"), 46),
                 fill=_rgb(st.colors.get("text", "#ffffff")), blur=8)
    d = ImageDraw.Draw(img)
    _spaced(d, (W / 2, H - 150), "SAVE  ·  SHARE  ·  FOLLOW", _font(st.fonts.get("label", "Poppins-Regular.ttf"), 22), (225, 225, 225), 4)
    if handle:
        _spaced(d, (W / 2, H - 100), handle, _font("Poppins-Light.ttf", 24), (225, 225, 225), 3)
    return img


def cta_solid_text(line: str, body: str, st: StyleSpec, handle: str) -> Image.Image:
    bg, ink = _rgb(st.colors.get("bg", "#f3efe7")), _rgb(st.colors.get("ink", "#16181d"))
    if sum(bg) < 3 * 110:                       # dark background: light text
        ink = _rgb(st.colors.get("text", "#ffffff"))
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    tf = _font(st.fonts.get("title", "Lora.ttf"), 78)
    y = H * 0.36
    for ln in _wrap(d, line, tf, W - 160):
        d.text((W / 2, y), ln, font=tf, fill=ink, anchor="mm")
        y += 92
    if body:
        for ln in _wrap(d, body, _font(st.fonts.get("body", "Lora-Italic.ttf"), 36), W - 200):
            d.text((W / 2, y + 30), ln, font=_font(st.fonts.get("body", "Lora-Italic.ttf"), 36), fill=ink, anchor="mm")
            y += 48
    _spaced(d, (W / 2, H - 170), "SAVE  ·  SHARE  ·  FOLLOW", _font(st.fonts.get("label", "Poppins-Regular.ttf"), 22),
            _rgb(st.colors.get("accent", "#b5762a")), 4)
    if handle:
        _spaced(d, (W / 2, H - 115), handle, _font("Poppins-Light.ttf", 24), ink, 3)
    return img


# ------------------------------------------------------------------ render a post
def render(car, d: Path) -> list[Path]:
    """Render a `layout: styled` (or `gallery`) post into d/slide_NN.png; stock credits -> photo_credit.txt."""
    st = load(car.style or "split-letters-moody")
    handle = str(load_brand().get("handle", "")).strip()
    pick = Picker(st)
    slides = car.slides
    paths = [pick.get(
        s.photo_id,
        s.stock_query or (f"{car.photo_query} {s.title}" if s.kind in ("cover", "cta", "photo") else None),
    ) for s in slides]
    pool = [p for p in paths if p]
    if not pool:
        raise RuntimeError(f"{car.slug}: no photos found (library ids or stock queries)")
    # never show the same picture twice: a photo slide whose photo couldn't be found is dropped,
    # cover/cta borrow a picture no other slide uses (or the cover's, for the cta)
    spare = [p for p in pool if paths.count(p) == 1]
    keep = []
    for s, p in zip(slides, paths):
        if p is None and s.kind == "photo":
            print(f"  {car.slug}: no photo for '{s.title}', slide dropped")
            continue
        keep.append((s, p))
    if len(keep) < 5:
        raise RuntimeError(f"{car.slug}: only {len(keep)} slides with their own photo; need 5+ "
                           f"(stock sources may be rate-limited; re-run later or add own photos)")
    if keep and keep[0][0].kind == "cover" and keep[0][1] is None and not any(
            x for x in spare if x not in {p for _, p in keep if p}):
        # cover photo missing and nothing spare: the last photo slide's picture becomes the cover
        j = max((k for k, (s, p) in enumerate(keep) if s.kind == "photo" and p), default=None)
        if j is not None and len(keep) > 5:
            keep[0] = (keep[0][0], keep.pop(j)[1])
    shown = {p for _, p in keep if p}
    out, first = [], None
    for i, (s, p) in enumerate(keep, 1):
        if p is None:
            p = next((x for x in spare if x not in shown), None)
            if p is None and s.kind == "cover":
                raise RuntimeError(f"{car.slug}: no photo left for the cover without repeating one")
            if p:
                shown.add(p)
        first = first or p
        label = s.title if s.title and s.title != "-" else ""
        if s.kind == "cover":
            if st.cover == "split_letters":
                strips = [pick.get(x, None) for x in car.cover_photo_ids]
                strips += [pick.stock(q) for q in car.cover_stock_queries]
                strips = [x for x in strips if x] or pool
                img = cover_split_letters(strips, car.cover_word or label.split()[0], car.cover_words, st, handle)
            elif st.cover == "framed_magazine":
                img = cover_framed_magazine(p, label, s.body or "", st, handle)
            else:
                img = cover_title_overlay(p, label, s.body or "", st, handle)
        elif s.kind == "cta":
            # no unused photo left -> a text-only ending instead of repeating a picture
            img = (cta_solid_text(label, s.body or "", st, handle) if st.cta == "solid_text" or p is None
                   else cta_photo_line(p, label, st, handle))
        elif st.slide == "framed":
            img = slide_framed(p, label, st)
        elif st.slide == "polaroid":
            img = slide_polaroid(p, label, st, i)
        elif st.slide == "diptych":
            img = slide_diptych(p, pick.get(s.photo_id_2, s.stock_query_2), label, st)
        else:
            img = slide_full_bleed(p, label, st)
        # Keep AI provenance visible on every generated frame, not just in the caption.
        if (p and p.parent == (ROOT / "media" / "generated")) or (s.kind == "cover" and pick.ai_generated):
            badge = "AI ILLUSTRATION"
            bf = _font("Poppins-Light.ttf", 18)
            bd = ImageDraw.Draw(img)
            bb = bd.textbbox((0, 0), badge, font=bf)
            bw, bh = bb[2] - bb[0], bb[3] - bb[1]
            bx, by = W - bw - 88, 42
            bd.rounded_rectangle((bx - 14, by - 8, bx + bw + 14, by + bh + 10),
                                 radius=10, fill=_rgb(st.colors.get("ink", "#203c34")))
            bd.text((bx, by), badge, font=bf, fill=_rgb(st.colors.get("text", "#f8f5ed")))
        f = d / f"slide_{i:02d}.png"
        img.save(f, "PNG", optimize=True)
        out.append(f)
    cf = d / "photo_credit.txt"
    if pick.credits:
        cf.write_text("\n".join(dict.fromkeys(pick.credits)) + "\n", encoding="utf-8")
    marker = d / ".ai_generated"
    if pick.ai_generated:
        marker.write_text("This post contains AI-generated illustration(s).\n", encoding="utf-8")
    else:
        marker.unlink(missing_ok=True)
    return out
