"""Posting times per weekday and format, from config/posting_schedule.json (written weekly by
agents/best_time). Falls back to posting.time_ist in brand.yaml."""
from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from . import approval
from .settings import CONFIG_DIR, cfg

IST = ZoneInfo("Asia/Kolkata")
FILE = CONFIG_DIR / "posting_schedule.json"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FORMATS = {"carousel": approval.CAROUSELS, "short": approval.SHORTS, "long": approval.LONG}
KEY = {"carousel": "carousel", "short": "reel", "long": "long"}


def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def slot_time(fmt: str, day: datetime) -> datetime:
    t = (load().get("days", {}).get(DAYS[day.weekday()], {}).get(KEY[fmt])
         or str(cfg("posting.time_ist", "18:30")))
    h, m = (int(x) for x in t.split(":"))
    return day.replace(hour=h, minute=m, second=0, microsecond=0)


def published_today(fmt: str, now: datetime) -> bool:
    for r in FORMATS[fmt].all_rows():
        if r["status"] == "published" and r.get("published_at"):
            try:
                when = datetime.fromisoformat(r["published_at"]).astimezone(IST)   # naive = this machine's time
            except ValueError:
                continue
            if when.date() == now.date():
                return True
    return False


def due_now(fmt: str, now: datetime | None = None) -> bool:
    """True from the slot time until midnight IST, unless this format already went out today."""
    now = now or datetime.now(IST)
    start = slot_time(fmt, now)
    return start <= now and not published_today(fmt, now)

def recommendation(fmt: str, on_date) -> dict:
    """Return the configured IST slot plus a transparent confidence note for review drafts."""
    data = load()
    day = datetime(on_date.year, on_date.month, on_date.day, tzinfo=IST)
    chosen = slot_time(fmt, day)
    weights = data.get("weights", {}).get(KEY.get(fmt, fmt), {})
    posts_used = int(weights.get("posts_used", 0) or 0)
    online_weight = float(weights.get("online_followers", 0) or 0)
    own_weight = float(weights.get("own_posts", 0) or 0)
    assumption_weight = float(weights.get("assumption", 1) or 0)
    followers = int(data.get("followers", 0) or 0)

    if not data:
        confidence = "Very low"
        basis = "No learned schedule is available; using the fallback time in brand.yaml."
    elif online_weight >= 0.30:
        confidence = "Higher"
        basis = f"Uses Instagram follower-online data (followers: {followers}) and recent post results."
    elif posts_used >= 10 and own_weight >= 0.20:
        confidence = "Medium"
        basis = f"Uses {posts_used} recent posts; follower-online data is not available."
    else:
        confidence = "Low"
        basis = (f"Only {posts_used} recent posts inform the model and the account has {followers} followers; "
                 f"about {assumption_weight:.0%} of the timing score is the general audience assumption.")
    return {"time_ist": chosen.strftime("%H:%M"), "confidence": confidence, "basis": basis}

