"""Render a carousel's slides to 1080x1350 PNGs with Playwright (headless Chromium).

Optional: a licensed background photo from Pexels (free API key) on the cover
and CTA slides. Without a key, slides use the brand gradient.
"""
from __future__ import annotations

import base64
from pathlib import Path

import requests
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .models import Carousel
from .settings import POSTS_DIR, TEMPLATES_DIR, env, load_brand

_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=select_autoescape(["html"]))


def fetch_pexels_photo(query: str, dest: Path) -> Path | None:
    key = env("PEXELS_API_KEY")
    if not key:
        return None
    if dest.exists():
        return dest
    try:
        r = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "orientation": "portrait", "per_page": 5, "size": "large"},
            headers={"Authorization": key},
            timeout=20,
        )
        r.raise_for_status()
        photos = r.json().get("photos", [])
        if not photos:
            return None
        p = photos[0]
        img = requests.get(p["src"]["large2x"], timeout=30)
        img.raise_for_status()
        dest.write_bytes(img.content)
        # Pexels licence does not require attribution, but we keep it on file.
        (dest.parent / "photo_credit.txt").write_text(
            f"Photo by {p['photographer']} on Pexels: {p['url']}\n", encoding="utf-8"
        )
        return dest
    except Exception as e:  # noqa: BLE001
        print(f"  pexels skipped: {e}")
        return None


def _data_uri(path: Path | None) -> str | None:
    if not path or not path.exists():
        return None
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def slide_image(slide, cover_photo: Path | None) -> tuple[Path | None, bool]:
    """Background for one slide -> (path, is_ai). Order: own photo > AI illustration > stock (cover/cta)."""
    from . import aiimage, library
    if slide.photo_id:
        item = library.get(slide.photo_id)
        if item and item["kind"] == "photo":
            return library.ROOT / item["file"], False
        print(f"  photo {slide.photo_id} not in library; falling back")
    if slide.ai_image_prompt:
        p = aiimage.try_generate(slide.ai_image_prompt, "4:5")
        if p:
            return p, True
    if slide.kind in ("cover", "cta"):
        return cover_photo, False
    return None, False


def uses_ai(car: Carousel) -> bool:
    return any(s.ai_image_prompt and not s.photo_id for s in car.slides)


def ai_disclosure() -> str:
    return "Illustrations in this post are AI-generated; photos are our own."


def render_html(car: Carousel, pid: str) -> list[Path]:
    """Write slide_NN.html files; returns their paths (used by render_pngs and for quick preview)."""
    b = load_brand()
    c = b["carousel"]
    d = POSTS_DIR / pid
    d.mkdir(parents=True, exist_ok=True)
    needs_stock = any(s.kind in ("cover", "cta") and not s.photo_id and not s.ai_image_prompt for s in car.slides)
    photo = fetch_pexels_photo(car.photo_query, d / "photo_cover.jpg") if needs_stock else None
    tpl = _env.get_template("carousel.html")
    total = len(car.slides)
    paths = []
    for i, slide in enumerate(car.slides, start=1):
        img, is_ai = slide_image(slide, photo)
        html = tpl.render(
            slide=slide,
            index=i,
            total=total,
            progress=round(i / total * 100),
            handle=b["handle"],
            theme=c["theme"],
            width=c["width"],
            height=c["height"],
            photo_data_uri=_data_uri(img),
            ai_badge=is_ai,
        )
        p = d / f"slide_{i:02d}.html"
        p.write_text(html, encoding="utf-8")
        paths.append(p)
    return paths


def render_pngs(car: Carousel, pid: str) -> list[Path]:
    from playwright.sync_api import sync_playwright  # lazy import

    b = load_brand()["carousel"]
    htmls = render_html(car, pid)
    pngs = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": b["width"], "height": b["height"]}, device_scale_factor=1)
        for h in htmls:
            page.goto(h.resolve().as_uri())
            page.wait_for_timeout(100)
            out = h.with_suffix(".png")
            page.screenshot(path=str(out), full_page=False)
            pngs.append(out)
        browser.close()
    for h in htmls:  # keep repo small; HTML can be regenerated
        h.unlink(missing_ok=True)
    if pngs:  # 9:16 version of slide 1 for the Instagram Story
        from . import storyframe
        storyframe.make(pngs[0], storyframe.path_for(pngs[0].parent))
    from . import library
    library.mark_used([s.photo_id for s in car.slides], f"post:{pid}")
    return pngs
