"""9:16 Story image for a carousel (Instagram Stories are 1080x1920; a 4:5 slide gets cropped).

Slide 1 sits as a card in the middle, on a blurred, darkened copy of itself, with a "NEW POST"
label above and a pointer to the full post below, all kept out of the top/bottom strips Instagram covers with its UI.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .settings import load_brand

W, H = 1080, 1920
CARD_W = 900
FONTS = ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "Arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
         "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]


def _font(size: int) -> ImageFont.ImageFont:
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _rgb(hexs: str) -> tuple[int, int, int]:
    hexs = hexs.lstrip("#")
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def make(slide: Path, out: Path) -> Path:
    brand = load_brand()
    theme = brand.get("carousel", {}).get("theme", {})
    accent = _rgb(theme.get("accent", "#f59e0b"))
    text = _rgb(theme.get("text", "#f8fafc"))

    src = Image.open(slide).convert("RGB")
    # background: the slide stretched to cover 9:16, blurred and darkened
    scale = max(W / src.width, H / src.height)
    bg = src.resize((round(src.width * scale), round(src.height * scale)), Image.LANCZOS)
    left, top = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.45)

    # card: the whole slide, rounded, with a soft shadow
    card_h = round(src.height * CARD_W / src.width)
    card = src.resize((CARD_W, card_h), Image.LANCZOS)
    x, y = (W - CARD_W) // 2, 330 + max(0, (1125 - card_h) // 2)
    mask = Image.new("L", card.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *card.size), radius=36, fill=255)
    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((x, y + 18, x + CARD_W, y + card_h + 18), radius=36, fill=170)
    bg.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(30)))
    bg.paste(card, (x, y), mask)

    d = ImageDraw.Draw(bg)
    # "NEW POST" pill above the card
    f = _font(40)
    label = "NEW POST"
    tw = d.textlength(label, font=f)
    px, py = (W - tw) / 2, y - 100
    d.rounded_rectangle((px - 32, py - 14, px + tw + 32, py + 58), radius=36, fill=accent)
    d.text((px, py), label, font=f, fill=(15, 23, 42))
    # pointer to the full post below the card (the slide already shows the handle)
    line = load_brand().get("story_frame_line", "Pura post profile pe dekho")
    f2 = _font(44)
    tw = d.textlength(line, font=f2)
    d.text(((W - tw) / 2, y + card_h + 44), line, font=f2, fill=text)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out, "PNG", optimize=True)
    return out


def path_for(post_dir: Path) -> Path:
    return post_dir / "story.png"
