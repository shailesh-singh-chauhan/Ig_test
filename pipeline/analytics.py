"""Weekly analytics: pull insights for recent posts, have Claude write a short
"what worked / what to do next week" summary. That summary is fed back into the
next planning run (trends.py reads the latest summary_*.md).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from .approval import LONG, SHORTS, all_rows
from . import writer
from .publish import IG
from .settings import ANALYTICS_DIR


def collect(days: int = 28) -> dict:
    ig = IG()
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    posts = []
    for r in all_rows():
        if r["status"] != "published" or not r.get("ig_media_id") or r.get("published_at", "") < cutoff:
            continue
        try:
            m = ig.media_insights(r["ig_media_id"])
        except Exception as e:  # noqa: BLE001
            m = {"error": str(e)}
        posts.append({"id": r["id"], "pillar": r["pillar"], "hook": r["hook"],
                      "published_at": r["published_at"], "metrics": m})
    shorts = []
    for r in SHORTS.all_rows():
        if r["status"] == "published" and r.get("published_at", "") >= cutoff:
            shorts.append({"id": r["id"], "pillar": r["pillar"], "hook": r["hook"], "published_at": r["published_at"],
                           "yt_video_id": r.get("yt_video_id") or None, "ig_media_id": r.get("ig_media_id") or None})
    long_videos = [{"id": r["id"], "title": r["hook"], "published_at": r["published_at"],
                    "yt_video_id": r.get("yt_video_id") or None}
                   for r in LONG.all_rows() if r["status"] == "published" and r.get("published_at", "") >= cutoff]
    try:
        from . import youtube
        if youtube.configured():
            st = youtube.stats([s["yt_video_id"] for s in shorts + long_videos if s["yt_video_id"]])
            for s in shorts + long_videos:
                s["youtube"] = st.get(s["yt_video_id"] or "", {})
    except Exception as e:  # noqa: BLE001
        print(f"youtube stats skipped: {e}")
    for s in shorts:
        if s["ig_media_id"]:
            try:
                s["instagram"] = ig.media_insights(s["ig_media_id"])
            except Exception as e:  # noqa: BLE001
                s["instagram"] = {"error": str(e)}
    data = {"as_of": date.today().isoformat(), "account": ig.account_insights(7), "posts": posts, "shorts": shorts,
            "long_videos": long_videos}
    (ANALYTICS_DIR / f"insights_{date.today().isoformat()}.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def summarize(data: dict) -> str:
    if not data["posts"] and not data.get("shorts"):
        text = f"# Analytics {data['as_of']}\n\nNo published posts with insights yet.\n"
    else:
        prompt = ("Here are insights for our recent carousels (Instagram), Shorts/Reels and long videos (YouTube) as JSON. Write a concise markdown "
                "analysis (max 300 words): 1) top 3 posts and WHY they likely worked (pillar, hook style, "
                "topic), 2) what underperformed, 3) five concrete topic/format recommendations for next week, "
                "4) one experiment to run. Rank by saves and shares first, reach second.\n\n"
                + json.dumps(data, ensure_ascii=False))
        text = f"# Analytics {data['as_of']}\n\n" + writer.text(prompt)
    (ANALYTICS_DIR / f"summary_{data['as_of']}.md").write_text(text, encoding="utf-8")
    return text
