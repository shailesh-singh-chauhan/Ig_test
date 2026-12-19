"""Posting times per weekday and format, from config/posting_schedule.json (written weekly by
agents/best_time). Falls back to posting.time_ist in brand.yaml."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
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


def due_now(fmt: str, now: datetime | None = None, window_minutes: int = 150) -> bool:
    """True from the slot time until `window_minutes` later, unless this format already went out today."""
    now = now or datetime.now(IST)
    start = slot_time(fmt, now)
    return start <= now < start + timedelta(minutes=window_minutes) and not published_today(fmt, now)
