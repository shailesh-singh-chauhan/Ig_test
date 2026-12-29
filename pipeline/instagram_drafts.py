"""Prepare Instagram Reel review packs; this module never calls the Instagram publishing API."""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from pathlib import Path

from . import approval, schedule
from .settings import CONTENT_DIR, SHORTS_DIR, load_brand

DRAFT_DIR = CONTENT_DIR / "drafts" / "instagram"


def _caption(sid: str) -> tuple[str, str]:
    """Return (title, Instagram caption) for either story-engine or legacy Short content."""
    from .storyteller import ai_note, load_story, story_dir

    sd = story_dir(sid)
    if (sd / "story.json").exists():
        s = load_story(sid)
        edl = json.loads((sd / "edl.json").read_text(encoding="utf-8")) if (sd / "edl.json").exists() else {
            "chapters": [], "ai_used": False, "credits": []
        }
        brand = load_brand()
        from .affiliate import instagram_line
        ai = f"\n\n{ai_note(edl)}" if ai_note(edl) else ""
        bio = f"\n\n{instagram_line()}" if instagram_line() else ""
        caption = (
            f"{(s.ig_caption or s.logline).strip()}{ai}{bio}\n\n"
            f"Watch more on YouTube: {brand.get('links', {}).get('youtube', '')}"
            f"\n.\n.\n{' '.join(dict.fromkeys([*s.hashtags, *brand['hashtags']['always']]))}"
        )
        return s.title, caption

    from .shorts import load_short, uses_ai
    s = load_short(sid)
    brand = load_brand()
    links = brand.get("links", {})
    ai = "\n\nSome visuals are AI-generated illustrations." if uses_ai(s) else ""
    caption = (
        f"{s.ig_caption.strip()}{ai}\n\nWatch more on YouTube: {links.get('youtube', '')}"
        f"\n.\n.\n{' '.join(dict.fromkeys([*s.hashtags, *brand['hashtags']['always']]))}"
    )
    return s.title, caption


def _repo() -> str:
    if os.getenv("GITHUB_REPOSITORY"):
        return os.environ["GITHUB_REPOSITORY"]
    return "shailesh-singh-chauhan/Ig_test"


def build() -> list[Path]:
    """Write a Markdown review pack and plain-text caption for each queued Short/Reel."""
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    repo = _repo()
    made: list[Path] = []
    for row in approval.SHORTS.all_rows():
        if row.get("status") not in ("pending", "approved") or approval.is_test_id(row["id"]):
            continue
        sid = row["id"]
        try:
            title, caption = _caption(sid)
        except (FileNotFoundError, ValueError, KeyError) as exc:
            print(f"skip draft {sid}: content unavailable ({exc})")
            continue

        post_date = date.fromisoformat(row["scheduled_for"])
        rec = schedule.recommendation("short", post_date)
        video_url = f"https://github.com/{repo}/releases/download/shorts-media/{sid}.mp4"
        cover_path = CONTENT_DIR / "videos" / sid / f"{sid}_thumb.jpg"
        if not cover_path.exists():
            cover_path = SHORTS_DIR / sid / f"{sid}_thumb.jpg"
        cover_line = (
            f"- **Cover image:** [Download portrait cover](https://github.com/{repo}/releases/download/shorts-media/{sid}_thumb.jpg)\\n"
            if cover_path.exists() else
            "- **Cover image:** Not generated — rerun the render step before review.\\n"
        )
        md_path = DRAFT_DIR / f"{sid}.md"
        txt_path = DRAFT_DIR / f"{sid}_caption.txt"
        txt_path.write_text(caption.strip() + "\n", encoding="utf-8")
        notes = (row.get("notes") or "").strip()
        confidence = rec["confidence"]
        basis = rec["basis"]
        md = (
            f"# Instagram Reel review draft — {title}\n\n"
            f"- **Queue status:** {row['status'].upper()} — review required\n"
            f"- **Planned date:** {post_date.strftime('%A, %d %B %Y')}\n"
            f"- **Recommended time:** {rec['time_ist']} IST\n"
            f"- **Timing confidence:** {confidence}\n"
            f"- **Why this time:** {basis}\n"
            f"- **Video:** [Watch / download the Reel]({video_url})\n"
            f"{cover_line}"
            f"- **Caption file:** [{txt_path.name}]({txt_path.name})\n\n"
            "## Instagram caption\n\n"
            f"{caption.strip()}\n\n"
            "## Before saving in Instagram\n\n"
            "1. Watch the complete video and check the facts/visuals.\n"
            "2. In Instagram, select **Edit cover** and choose the supplied portrait cover from your device.\n"
            "3. Upload the MP4, paste the caption, and choose any licensed Instagram audio manually.\n"
            "4. Use **Save draft** in Instagram, or its native scheduler if you decide to schedule it. For YouTube Shorts, use the same cover in YouTube Studio where custom Shorts thumbnails are available.\n\n"
            "> This is a review pack in the repository, not an Instagram in-app draft. "
            "Nothing is uploaded, scheduled, or published by this workflow.\n"
        )
        if notes:
            md += f"\n## Fact-check / editor notes\n\n{notes}\n"
        md_path.write_text(md, encoding="utf-8")
        made.append(md_path)
        print(f"draft pack: {md_path.relative_to(CONTENT_DIR.parent)} | {post_date} at {rec['time_ist']} IST ({confidence})")
    return made
