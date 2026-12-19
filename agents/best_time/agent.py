"""Best-time-to-post agent for @chalain.ghoomne.

Reads Instagram data with the official Graph API and writes config/posting_schedule.json:
the best posting time (IST) for each weekday, separately for carousels, Reels and long videos.
The Daily publish workflow then posts each item at its slot.

Signals, blended by how much data there is:
  1. When your followers are online (`online_followers`; Instagram gives it only to accounts
     with 100+ followers, last 30 days).
  2. How your own recent posts did by the hour they went out (reach, saves, shares, comments).
  3. A starting assumption for an Indian travel audience (evening peak, weekend late morning),
     used fully while the account is new and fading out as real data comes in.

Run:  python agents/best_time/agent.py            (writes the schedule)
      python agents/best_time/agent.py --dry-run  (prints it only)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline.settings import cfg  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
OUT = ROOT / "config" / "posting_schedule.json"
SLOTS = [h * 2 + m for h in range(7, 24) for m in (0, 1)]          # half-hours 07:00 .. 23:30


def _defaults() -> dict:
    return cfg("best_time", {
        "earliest": "08:00", "latest": "22:30",
        "min_gap_minutes": 120,              # carousel and Reel on the same day stay this far apart
        "min_posts_for_full_weight": 20,     # own-post signal reaches full weight at this many posts
        "online_followers_tz": "America/Los_Angeles",  # Instagram reports online_followers hours in Pacific time
        "lookback_days": 60,
    })


def slot_label(s: int) -> str:
    return f"{s // 2:02d}:{'30' if s % 2 else '00'}"


def label_slot(t: str) -> int:
    h, m = (int(x) for x in t.split(":"))
    return h * 2 + (1 if m >= 30 else 0)


# ------------------------------------------------------------------ signal 3: starting assumption
def prior(day: int, slot: int) -> float:
    """Indian travel audience: small lunch bump, big evening peak (~20:00-21:30 IST); weekends
    also late morning. Values 0..1. An assumption, replaced by data as it arrives."""
    h = slot / 2
    evening = math.exp(-((h - 20.5) ** 2) / (2 * 1.8 ** 2))
    lunch = 0.45 * math.exp(-((h - 13.0) ** 2) / (2 * 1.0 ** 2))
    morning = (0.7 if day >= 5 else 0.25) * math.exp(-((h - 11.0) ** 2) / (2 * 1.2 ** 2))
    early = 0.2 * math.exp(-((h - 8.5) ** 2) / (2 * 0.8 ** 2))
    return max(evening, lunch, morning, early)


# ------------------------------------------------------------------ Instagram data
class Data:
    def __init__(self, ig):
        self.ig = ig
        self.notes: list[str] = []

    def followers(self) -> int:
        try:
            return int(self.ig._get(self.ig.user_id, fields="followers_count").get("followers_count", 0))
        except Exception as e:  # noqa: BLE001
            self.notes.append(f"followers_count unavailable: {str(e)[:120]}")
            return 0

    def online(self, tz_name: str) -> dict[tuple[int, int], float]:
        """(weekday, half-hour slot in IST) -> average followers online. Empty if unavailable."""
        try:
            until = int(datetime.now(timezone.utc).timestamp())
            res = self.ig._get(f"{self.ig.user_id}/insights", metric="online_followers", period="lifetime",
                               since=until - 29 * 86400, until=until)
        except Exception as e:  # noqa: BLE001
            self.notes.append(f"online_followers unavailable: {str(e)[:120]}")
            return {}
        src = ZoneInfo(tz_name)
        acc: dict[tuple[int, int], list[float]] = defaultdict(list)
        for block in res.get("data", []):
            for v in block.get("values", []):
                hours = v.get("value") or {}
                if not isinstance(hours, dict) or not hours:
                    continue
                end = datetime.fromisoformat(v["end_time"].replace("+0000", "+00:00"))
                day0 = (end.astimezone(src) - timedelta(days=1)).date()
                for hr, n in hours.items():
                    t = datetime(day0.year, day0.month, day0.day, int(hr), tzinfo=src).astimezone(IST)
                    for half in (0, 1):
                        acc[(t.weekday(), t.hour * 2 + half)].append(float(n))
        return {k: sum(v) / len(v) for k, v in acc.items()}

    def own_posts(self, lookback_days: int) -> list[dict]:
        """Recent media with IST posting time, format and an engagement score."""
        try:
            media = self.ig._get(f"{self.ig.user_id}/media",
                                 fields="id,timestamp,media_product_type,media_type,like_count,comments_count",
                                 limit=100).get("data", [])
        except Exception as e:  # noqa: BLE001
            self.notes.append(f"media list unavailable: {str(e)[:120]}")
            return []
        cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
        out = []
        for m in media:
            ts = datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00"))
            if ts < cutoff or ts > datetime.now(timezone.utc) - timedelta(days=2):   # needs 2 days to settle
                continue
            fmt = "reel" if m.get("media_product_type") == "REELS" else "carousel"
            ins = {}
            try:
                ins = self.ig.media_insights(m["id"])
            except Exception:  # noqa: BLE001
                pass
            reach = float(ins.get("reach") or 0)
            score = (3 * float(ins.get("saved") or 0) + 3 * float(ins.get("shares") or 0)
                     + 2 * float(m.get("comments_count") or 0) + float(m.get("like_count") or 0))
            local = ts.astimezone(IST)
            out.append({"format": fmt, "day": local.weekday(), "slot": local.hour * 2 + (local.minute >= 30),
                        "reach": reach, "score": score + reach / 50})
        return out


# ------------------------------------------------------------------ scoring
def _norm(d: dict) -> dict:
    hi = max(d.values()) if d else 0
    return {k: v / hi for k, v in d.items()} if hi > 0 else {}


def post_signal(posts: list[dict], fmt: str) -> tuple[dict, int]:
    """(weekday, slot) -> 0..1 from how this format's posts did, smoothed over ±1.5 h and all days."""
    ps = [p for p in posts if p["format"] == fmt] or posts
    if not ps:
        return {}, 0
    mean = sum(p["score"] for p in ps) / len(ps) or 1.0
    raw: dict[tuple[int, int], float] = {}
    for d in range(7):
        for s in SLOTS:
            num = den = 0.0
            for p in ps:
                w = math.exp(-((p["slot"] - s) ** 2) / (2 * 3.0 ** 2)) * (1.0 if p["day"] == d else 0.35)
                num += w * p["score"] / mean
                den += w
            raw[(d, s)] = num / den if den > 0.05 else 0.0
    return _norm(raw), len(ps)


def build(online: dict, posts: list[dict], followers: int, conf: dict) -> dict:
    lo, hi = label_slot(conf["earliest"]), label_slot(conf["latest"])
    window = [s for s in SLOTS if lo <= s <= hi]
    on = _norm(online)
    sched: dict = {}
    weights: dict = {}
    for fmt in ("carousel", "reel", "long"):
        ps, n = post_signal(posts, "reel" if fmt == "long" else fmt)
        w_posts = 0.45 * min(1.0, n / conf["min_posts_for_full_weight"]) if ps else 0.0
        w_on = 0.45 if on else 0.0
        w_prior = 1.0 - w_posts - w_on
        weights[fmt] = {"online_followers": round(w_on, 2), "own_posts": round(w_posts, 2),
                        "assumption": round(w_prior, 2), "posts_used": n}
        for d in range(7):
            scored = sorted(window, key=lambda s: -(w_on * on.get((d, s), 0) + w_posts * ps.get((d, s), 0)
                                                    + w_prior * prior(d, s)))
            sched.setdefault(DAYS[d], {})[fmt] = scored
    gap = conf["min_gap_minutes"] // 30
    days = {}
    for d in DAYS:
        car = sched[d]["carousel"][0]
        reel = next(s for s in sched[d]["reel"] if abs(s - car) >= gap)
        long_ = next(s for s in sched[d]["long"] if abs(s - car) >= gap and abs(s - reel) >= gap // 2)
        days[d] = {"carousel": slot_label(car), "reel": slot_label(reel), "long": slot_label(long_)}
    return {"days": days, "weights": weights}


def run(dry_run: bool = False) -> dict:
    from pipeline.publish import IG
    conf = _defaults()
    data = Data(IG())
    followers = data.followers()
    online = data.online(conf["online_followers_tz"]) if followers >= 100 else {}
    if followers < 100:
        data.notes.append(f"{followers} followers: Instagram shares 'when followers are online' only from 100.")
    posts = data.own_posts(conf["lookback_days"])
    res = build(online, posts, followers, conf)
    src = [k for k, v in (("online_followers", online), ("own_posts", posts)) if v] or ["assumption"]
    out = {"updated": date.today().isoformat(), "timezone": "Asia/Kolkata", "followers": followers,
           "sources": src, "days": res["days"], "weights": res["weights"],
           "notes": data.notes + ["Times are when posting starts; GitHub may run up to ~30 min late."]}
    if dry_run:
        print(json.dumps(out, indent=2))
    else:
        OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)} (sources: {', '.join(src)})")
        for d, v in out["days"].items():
            print(f"  {d}: carousel {v['carousel']}  reel {v['reel']}  long {v['long']}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    run(ap.parse_args().dry_run)
