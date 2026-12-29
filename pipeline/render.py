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


def background_pool(car: Carousel, d: Path, limit: int = 6) -> tuple[list[Path], list[str]]:
    """Photos for slides that have none: more of the owner's shots of the same places, else licensed
    stock for the post's photo_query (keyless sources work too). Returns (paths, credit lines)."""
    from . import library, stock
    used = {s.photo_id for s in car.slides if s.photo_id}
    places = {(library.get(i) or {}).get("location", "") for i in used} - {"", "unknown"}
    own = [it for it in library.load_catalog()
           if it.get("kind") == "photo" and it.get("status") == "ready" and it["id"] not in used
           and it.get("location") in places and (it.get("quality") or 0) >= 3]
    own.sort(key=lambda it: (len(it.get("used_in") or []), -(it.get("quality") or 0)))
    paths = [library.ROOT / it["file"] for it in own[:limit] if (library.ROOT / it["file"]).exists()]
    if paths or not car.photo_query:
        return paths, []
    credits = []
    try:
        for a in stock.search(car.photo_query, kind="photo", orientation="portrait",
                              sources=stock.configured_sources(), long_edge=1350)[:limit]:
            try:
                paths.append(stock.download(a))
                credits.append(a.credit())
            except Exception as e:  # noqa: BLE001
                print(f"  stock photo skipped: {e}")
    except Exception as e:  # noqa: BLE001
        print(f"  stock search failed: {e}")
    # If neither the owner's library nor licensed stock has a match, create one
    # clearly stylised illustration. The brand style forbids fake documentary photos.
    if not paths and car.photo_query:
        from . import aiimage
        generated = aiimage.try_generate(
            f"Editorial travel illustration inspired by {car.photo_query}; recognisable travel mood, "
            "generic scenery only, no claim to depict an exact landmark",
            "4:5",
        )
        if generated:
            paths.append(generated)
            credits.append(f"AI-generated illustration: {car.photo_query}")
    return paths, credits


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
        return cover_photo, bool(cover_photo and cover_photo.parent == (library.ROOT / "media" / "generated"))
    return None, False


def uses_ai(car: Carousel, pid: str | None = None) -> bool:
    explicit = any(s.ai_image_prompt and not s.photo_id for s in car.slides)
    marker = POSTS_DIR / pid / ".ai_generated" if pid else None
    return explicit or bool(marker and marker.exists())


def ai_disclosure() -> str:
    return "Some visuals are AI-generated illustrations; other images are owned or licensed media."


def render_html(car: Carousel, pid: str) -> list[Path]:
    """Write slide_NN.html files; returns their paths (used by render_pngs and for quick preview)."""
    b = load_brand()
    c = b["carousel"]
    d = POSTS_DIR / pid
    d.mkdir(parents=True, exist_ok=True)
    needs_stock = any(s.kind in ("cover", "cta") and not s.photo_id and not s.ai_image_prompt for s in car.slides)
    photo = fetch_pexels_photo(car.photo_query, d / "photo_cover.jpg") if needs_stock else None
    # every slide gets a picture: text slides show a dimmed photo of the same place behind the words
    pool, credits = background_pool(car, d) if c.get("photo_on_every_slide", True) else ([], [])
    if photo is None and needs_stock and credits:
        photo = pool[0]   # cover/cta: best licensed stock photo
    if credits:
        (d / "photo_credit.txt").write_text("\n".join(dict.fromkeys(credits)) + "\n", encoding="utf-8")
    nxt = 1 if photo is not None and pool and photo == pool[0] else 0
    tpl = _env.get_template("carousel.html")
    total = len(car.slides)
    paths = []
    any_ai = False
    for i, slide in enumerate(car.slides, start=1):
        img, is_ai = slide_image(slide, photo)
        if img is None and pool:
            img = pool[nxt % len(pool)]
            is_ai = img.parent == (Path(__file__).resolve().parents[1] / "media" / "generated")
            nxt += 1
        any_ai = any_ai or is_ai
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
    if any_ai:
        (d / ".ai_generated").write_text("This post contains AI-generated illustration(s).\\n", encoding="utf-8")
    else:
        (d / ".ai_generated").unlink(missing_ok=True)
    return paths


def render_pngs(car: Carousel, pid: str) -> list[Path]:
    from playwright.sync_api import sync_playwright  # lazy import

    if car.layout in ("gallery", "styled"):
        from . import styles, storyframe, library
        d = POSTS_DIR / pid
        if car.layout == "gallery" and not car.style:
            car.style = "split-letters-moody"
        pngs = styles.render(car, d)
        storyframe.make(pngs[0], storyframe.path_for(d))
        library.mark_used([s.photo_id for s in car.slides] + [s.photo_id_2 for s in car.slides]
                          + list(car.cover_photo_ids), f"post:{pid}")
        return pngs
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
