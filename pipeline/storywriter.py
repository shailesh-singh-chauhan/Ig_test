"""Writes the week's video scripts (story.json) in API mode (OpenAI, Claude or Gemini via writer.py).

In routine mode a Claude Code agent writes these by following CLAUDE.md. Here the same
instructions are used: the "Story videos" section of CLAUDE.md is read at runtime and sent to
the writer, so there is one source of truth for how a good script looks. Every script is checked
with storyteller.validate(); problems are sent back to the writer for a fix (up to 2 rounds).

  Shorts: shorts.per_week, mostly based on this week's carousel topics (related_post), one per slot.
  Long:   long_video.per_week, the deepest version of the week's best topic.
"""
from __future__ import annotations

import json
import re

from . import approval, library, writer
from .models import Story, WeeklyPlan
from .settings import ROOT, load_brand
from .storyteller import story_dir, validate


def guide() -> str:
    md = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    m = re.search(r"## Story videos.*?(?=\n## )", md, re.S)
    rules = re.search(r"## Rules.*", md, re.S)
    return (m.group(0) if m else "") + "\n\n" + (rules.group(0) if rules else "")


def _slug(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")[:40]


def _brief(fmt: str, topic, slot, related: str | None, b: dict) -> str:
    lib = library.summary()
    sh = b["shorts"]
    length = (f"60-150 spoken words, <= {sh['max_seconds']} s, hook <= 15 words, 4-8 beats"
              if fmt == "short" else "800-1900 spoken words (6-12 min), 3+ chapters, cold-open hook")
    cover_brief = ("For BOTH Shorts and long videos, write thumbnail_text: 2-5 punchy words, readable on a phone, not a repeat of the title. "
                   "For Shorts/Reels, keep the headline inside the central safe area of a 9:16 cover.")
    return f"""Write one {'YouTube Short / Instagram Reel' if fmt == 'short' else 'long YouTube video'} script as a Story object.

format: {fmt}
slug: {_slug(topic.slug)}
Topic: {topic.title}
Pillar: {topic.pillar}
Angle: {topic.angle}
Why now: {topic.why_now}
Publishes on: {slot.isoformat()}
{f'related_post: {related} (the carousel on the same topic; end by pointing to it / the full video)' if related else ''}
Length: {length}.
{cover_brief}
Include route visuals (`route`) on journey/itinerary beats where a route helps.
Write narration for the ear: short sentences, numbers as words a voice reads naturally.
Every beat needs 1-4 visuals with concrete stock queries; use media_id only from the library below.

HOW TO WRITE IT (house rules):
{guide()}

MEDIA LIBRARY (owner's own photos/clips; empty means use stock queries and route maps):
{json.dumps(lib, ensure_ascii=False) if lib else '(empty)'}
"""


def write_story(fmt: str, topic, slot, related: str | None = None, rounds: int = 2) -> tuple[str, Story, list[str]]:
    b = load_brand()
    sid = f"{slot.strftime('%Y%m%d')}-{_slug(topic.slug)}" + ("-long" if fmt == "long" else "")
    prompt = _brief(fmt, topic, slot, related, b)
    story = writer.structured(prompt, Story, search=(fmt == "long"), max_searches=4)
    probs: list[str] = []
    for _ in range(rounds + 1):
        story.slug, story.format = sid, fmt
        if related:
            story.related_post = related
        probs = validate(story)
        if not probs:
            break
        print(f"  {sid}: fixing {len(probs)} problem(s): {'; '.join(probs)[:160]}")
        story = writer.structured(prompt + "\n\nYOUR PREVIOUS DRAFT:\n" + story.model_dump_json()
                                  + "\n\nIT HAS THESE PROBLEMS, fix all of them and return the whole corrected Story:\n- "
                                  + "\n- ".join(probs), Story)
    d = story_dir(sid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "story.json").write_text(story.model_dump_json(indent=2), encoding="utf-8")
    return sid, story, probs


def write_week(plan: WeeklyPlan) -> list[str]:
    """Write this week's Shorts and long video(s) for the plan. Skips slots that already have one."""
    b = load_brand()
    n_short = int(b["shorts"]["per_week"])
    n_long = int(b.get("long_video", {}).get("per_week", 0))
    topics = plan.topics
    if not topics:
        return []
    written = []
    carousel_slots = approval.CAROUSELS.all_rows()
    related_for = {}
    for r in carousel_slots:                         # topic slug -> its carousel post id
        for t in topics:
            if r["id"].endswith(_slug(t.slug)[:40]):
                related_for[t.slug] = r["id"]
    for i, slot in enumerate(approval.SHORTS.next_slots(n_short)):
        t = topics[i % len(topics)]
        if story_dir(f"{slot.strftime('%Y%m%d')}-{_slug(t.slug)}").exists():
            continue
        sid, _, probs = write_story("short", t, slot, related_for.get(t.slug))
        written.append(sid)
        print(f"  short {sid}{'  (still has problems: ' + '; '.join(probs)[:120] + ')' if probs else ''}")
    best = sorted(topics, key=lambda t: t.pillar != "itinerary")[:max(n_long, 0)]
    for t, slot in zip(best, approval.LONG.next_slots(n_long)):
        if story_dir(f"{slot.strftime('%Y%m%d')}-{_slug(t.slug)}-long").exists():
            continue
        sid, _, probs = write_story("long", t, slot, related_for.get(t.slug))
        written.append(sid)
        print(f"  long  {sid}{'  (still has problems: ' + '; '.join(probs)[:120] + ')' if probs else ''}")
    return written
