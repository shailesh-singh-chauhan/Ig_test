"""Carousel generator: topic idea -> full carousel (slides + caption + hashtags).

Output: content/posts/<id>/post.json  (then render.py turns it into PNGs)
"""
from __future__ import annotations

import json
import re
from datetime import date

from . import writer
from .models import Carousel, TopicIdea
from .settings import POSTS_DIR, load_brand


def post_id(slug: str, d: date) -> str:
    return f"{d.strftime('%Y%m%d')}-{re.sub(r'[^a-z0-9-]', '', slug.lower())[:40]}"


def generate_carousel(topic: TopicIdea) -> Carousel:
    b = load_brand()
    c = b["carousel"]
    h = b["hashtags"]
    user = f"""Write one Instagram carousel.

Topic: {topic.title}
Pillar: {topic.pillar}
Angle: {topic.angle}
Why now: {topic.why_now}

Structure: {c['min_slides']}-{c['max_slides']} slides.
- Slide 1 kind=cover: the hook. Max 8 words, promise a specific payoff. A short sub-line in body is OK.
- Middle slides kind=content: one idea per slide. Title + either body (1-3 short sentences) or 2-4 bullets. Use tag for labels like DAY 1, COST, WHEN, HOW TO REACH.
- Last slide kind=cta: ask to save/share and a question to invite comments. Mention {b['handle']}.
- Slide text must be short enough to read in 2 seconds. Hard limits: title <= 60 chars, bullet <= 70 chars, body <= 200 chars.

Caption: hook line first (same as cover), blank line, 3-6 lines of genuinely extra value not on the slides, then a soft CTA. No hashtags inside caption.
Hashtags: exactly {h['pool_size']} total; include {', '.join(h['always'])}; rest = destination + topic specific.
photo_query: {topic.photo_query}
slug: {topic.slug}
"""
    car: Carousel = writer.structured(user, Carousel)
    car.slug = topic.slug
    car.pillar = topic.pillar
    return car


def save_carousel(car: Carousel, pid: str) -> None:
    d = POSTS_DIR / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / "post.json").write_text(car.model_dump_json(indent=2), encoding="utf-8")
    (d / "caption.txt").write_text(car.caption + "\n\n" + " ".join(car.hashtags) + "\n", encoding="utf-8")


def load_carousel(pid: str) -> Carousel:
    return Carousel.model_validate_json((POSTS_DIR / pid / "post.json").read_text(encoding="utf-8"))
