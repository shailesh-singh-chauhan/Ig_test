"""Photo-led "gallery" carousels: full-bleed, colour-graded photos and a split-panel cover with
the place name in big letters across the panels. Text lives in the caption, not on the slides.

Slides (1080x1350):
  cover  -> one vertical strip per letter of `cover_word` (4-8 letters), each strip a different
            graded photo, a big letter per strip and an optional small word under it.
  photo  -> the photo alone, graded and cropped to 4:5, with a tiny location label at the bottom.
  cta    -> the photo, darker at the bottom, with a short line and the handle.
Phone watermarks ("Shot on OnePlus", bottom-left) are cropped away.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .settings import ROOT, load_brand

W, H = 1080, 1350
FONTS = ROOT / "assets" / "fonts"


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for f in (FONTS / name, Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(str(f), size)
        except OSError:
            continue
    return ImageFont.load_default()


# ------------------------------------------------------------------ grading
def _curve(x: np.ndarray, lift: float, crush: float, contrast: float) -> np.ndarray:
    x = 0.5 + (x - 0.5) * contrast                      # contrast around mid-grey
    x = np.clip(x, 0, 1)
    x = x * x * (3 - 2 * x) * 0.35 + x * 0.65           # gentle S-curve
    return lift + x * (1 - lift - crush)                # matte blacks, soft highlights


def grade(img: Image.Image, look: str = "cinematic") -> Image.Image:
    """Consistent moody look: lower exposure, S-curve, matte blacks, teal shadows / warm
    highlights, calmer greens, vignette, light sharpening and fine grain."""
    a = np.asarray(img.convert("RGB")).astype(np.float32) / 255.0
    a = a ** 1.12                                        # a touch darker overall
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])[..., None]
    # saturation: calm overall, keep warm tones, tame greens
    sat = np.full_like(lum, 0.86)
    green = np.clip((a[..., 1:2] - np.maximum(a[..., 0:1], a[..., 2:3])) * 4, 0, 1)
    sat = sat - 0.18 * green
    a = lum + (a - lum) * sat
    # split toning
    sh = np.clip(1 - lum * 2.2, 0, 1)
    hi = np.clip((lum - 0.55) * 2.2, 0, 1)
    a = a + sh * np.array([-0.035, 0.012, 0.045]) + hi * np.array([0.05, 0.018, -0.035])
    a = _curve(np.clip(a, 0, 1), lift=0.035, crush=0.03, contrast=1.08)
    # vignette
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32)
    r = np.sqrt(((xx - a.shape[1] / 2) / (a.shape[1] / 2)) ** 2 + ((yy - a.shape[0] / 2) / (a.shape[0] / 2)) ** 2)
    a = a * (1 - 0.32 * np.clip(r - 0.55, 0, 1) ** 1.5)[..., None]
    # grain
    rng = np.random.default_rng(7)
    a = a + rng.normal(0, 0.012, a.shape[:2])[..., None]
    out = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return out.filter(ImageFilter.UnsharpMask(radius=1.4, percent=60, threshold=3))


# ------------------------------------------------------------------ cropping
def _strip_watermark(img: Image.Image, cut: float = 0.105) -> Image.Image:
    """Phone watermark sits in the bottom ~9% (bottom-left). Cut that band off."""
    return img.crop((0, 0, img.width, int(img.height * (1 - cut))))


def _best_window(img: Image.Image, w: int, h: int) -> tuple[int, int]:
    """Top-left of the w x h window with the most detail (edges), slightly favouring the centre."""
    small = img.convert("L").resize((max(1, img.width // 8), max(1, img.height // 8)))
    e = np.asarray(small.filter(ImageFilter.FIND_EDGES)).astype(np.float32)
    sw, sh = max(1, w // 8), max(1, h // 8)
    best, pos = -1.0, (0, 0)
    xs = range(0, max(1, e.shape[1] - sw + 1), max(1, (e.shape[1] - sw) // 24 or 1))
    ys = range(0, max(1, e.shape[0] - sh + 1), max(1, (e.shape[0] - sh) // 24 or 1))
    cx, cy = (e.shape[1] - sw) / 2, (e.shape[0] - sh) / 2
    for y in ys:
        for x in xs:
            s = e[y:y + sh, x:x + sw].mean()
            s *= 1 - 0.25 * (abs(x - cx) / max(cx, 1)) - 0.1 * (abs(y - cy) / max(cy, 1))
            if s > best:
                best, pos = s, (x * 8, y * 8)
    return pos


def fit(img: Image.Image, w: int, h: int, watermark: bool = True) -> Image.Image:
    """Crop to the w:h aspect around the most detailed area, then resize to w x h."""
    if watermark:
        img = _strip_watermark(img)
    target = w / h
    if img.width / img.height > target:
        cw, ch = int(img.height * target), img.height
    else:
        cw, ch = img.width, int(img.width / target)
    x, y = _best_window(img, cw, ch)
    x, y = min(x, img.width - cw), min(y, img.height - ch)
    return img.crop((x, y, x + cw, y + ch)).resize((w, h), Image.LANCZOS)


# ------------------------------------------------------------------ slides
def _shadow_text(img: Image.Image, xy, text, font, fill=(255, 255, 255), anchor="mm", blur=10, alpha=150):
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).text(xy, text, font=font, fill=alpha, anchor=anchor)
    img.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text(xy, text, font=font, fill=fill, anchor=anchor)


def _spaced(draw, xy, text, font, fill, spacing):
    """Letter-spaced small caps line, centred on xy."""
    widths = [draw.textlength(c, font=font) for c in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = xy[0] - total / 2
    for c, cw in zip(text, widths):
        draw.text((x, xy[1]), c, font=font, fill=fill, anchor="lm")
        x += cw + spacing


def cover(photos: list[Path], word: str, sub: list[str] | None, handle: str) -> Image.Image:
    letters = list(word.upper())
    n = len(letters)
    canvas = Image.new("RGB", (W, H), (8, 10, 14))
    edges = [round(i * W / n) for i in range(n + 1)]
    for i, ch in enumerate(letters):
        sw = edges[i + 1] - edges[i]
        src = Image.open(photos[i % len(photos)])
        strip = grade(fit(src, sw, H))
        canvas.paste(strip, (edges[i], 0))
    # darken the band behind the letters a little
    a = np.asarray(canvas).astype(np.float32)
    yy = np.arange(H)[:, None, None]
    band = 1 - 0.28 * np.exp(-((yy - H * 0.36) ** 2) / (2 * (H * 0.14) ** 2))
    canvas = Image.fromarray(np.clip(a * band, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(canvas)
    for x in edges[1:-1]:                                   # hairline gaps between panels
        d.line([(x, 0), (x, H)], fill=(8, 10, 14), width=3)
    big = _font("Poppins-Medium.ttf", int(min(220, 0.95 * W / n)))
    small = _font("Poppins-Regular.ttf", 20 if n >= 6 else 24)
    for i, ch in enumerate(letters):
        cx = (edges[i] + edges[i + 1]) / 2
        _shadow_text(canvas, (cx, H * 0.34), ch, big)
        if sub and i < len(sub) and sub[i]:
            sh = Image.new("L", canvas.size, 0)
            _spaced(ImageDraw.Draw(sh), (cx, H * 0.34 + big.size * 0.66), sub[i].upper(), small, 170, 2)
            canvas.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(5)))
            _spaced(ImageDraw.Draw(canvas), (cx, H * 0.34 + big.size * 0.66), sub[i].upper(), small,
                    (245, 245, 245), 2)
    if handle:
        d = ImageDraw.Draw(canvas)
        _spaced(d, (W - 40 - 14 * len(handle), 46), handle, _font("Poppins-Light.ttf", 22), (235, 235, 235), 2)
    return canvas


def photo(src: Path, label: str | None) -> Image.Image:
    img = grade(fit(Image.open(src), W, H))
    if label:
        a = np.asarray(img).astype(np.float32)
        yy = np.arange(H)[:, None, None]
        a *= 1 - 0.45 * np.clip((yy - H * 0.78) / (H * 0.22), 0, 1)
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        _spaced(ImageDraw.Draw(img), (W / 2, H - 70), label.upper(), _font("Poppins-Regular.ttf", 24),
                (240, 240, 240), 5)
    return img


def cta(src: Path, line: str, handle: str) -> Image.Image:
    img = grade(fit(Image.open(src), W, H))
    a = np.asarray(img).astype(np.float32)
    yy = np.arange(H)[:, None, None]
    a *= 1 - 0.7 * np.clip((yy - H * 0.55) / (H * 0.45), 0, 1)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    _shadow_text(img, (W / 2, H - 230), line, _font("Poppins-Medium.ttf", 46), blur=8)
    d = ImageDraw.Draw(img)
    _spaced(d, (W / 2, H - 150), "SAVE  ·  SHARE  ·  FOLLOW", _font("Poppins-Regular.ttf", 22), (225, 225, 225), 4)
    if handle:
        _spaced(d, (W / 2, H - 100), handle, _font("Poppins-Light.ttf", 24), (225, 225, 225), 3)
    return img


def render(car, d: Path) -> list[Path]:
    """Render a gallery carousel into d/slide_NN.png."""
    from . import library
    handle = str(load_brand().get("handle", "")).strip()

    def path_of(pid: str | None) -> Path | None:
        it = library.get(pid) if pid else None
        return (library.ROOT / it["file"]) if it else None

    photos = [p for p in (path_of(s.photo_id) for s in car.slides) if p]
    cover_photos = [p for p in (path_of(x) for x in (car.cover_photo_ids or [])) if p] or photos[1:] or photos
    out = []
    for i, s in enumerate(car.slides, 1):
        if s.kind == "cover":
            img = cover(cover_photos, car.cover_word or s.title.split()[0], car.cover_words, handle)
        elif s.kind == "cta":
            img = cta(path_of(s.photo_id) or photos[-1], s.title, handle)
        else:
            img = photo(path_of(s.photo_id), s.title if s.title and s.title != "-" else None)
        p = d / f"slide_{i:02d}.png"
        img.save(p, "PNG", optimize=True)
        out.append(p)
    return out
