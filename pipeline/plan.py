"""Weekly planner: trend signals -> configured API writer -> N topic ideas for the week.

The writer (OpenAI, Claude or Gemini; see writer.py) can search the web to verify anything the
free signals hint at (a new rail line, a festival date, a road closure).
Output: content/plans/<week_of>.json
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from . import writer
from .models import WeeklyPlan
from .settings import PLANS_DIR, load_brand
from .trends import collect, load_latest


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def recent_slugs(n_weeks: int = 8) -> list[str]:
    """Topics from recent plans, so Claude doesn't repeat itself."""
    slugs: list[str] = []
    for f in sorted(PLANS_DIR.glob("*.json"))[-n_weeks:]:
        try:
            slugs += [t["slug"] for t in json.loads(f.read_text(encoding="utf-8"))["topics"]]
        except Exception:  # noqa: BLE001
            pass
    return slugs


def make_plan(today: date | None = None, refresh_trends: bool = True) -> WeeklyPlan:
    today = today or date.today()
    brand = load_brand()
    n = int(brand["posting"]["posts_per_week"])
    signals = collect(today) if refresh_trends else (load_latest() or collect(today))

    # trim signal payload
    compact = {
        "seasonal": signals["seasonal"],
        "reddit_top_this_week": sorted(signals["reddit"], key=lambda x: -x["score"])[:40],
        "google_trends_india_travelish": signals["google_trends"][:20],
        "what_people_search": signals.get("searches", [])[:40],
        "youtube_most_viewed_recent": signals.get("youtube_top", [])[:20],
        "our_recent_performance": signals.get("own_analytics_summary", "")[:3000],
        "recently_covered_slugs_do_not_repeat": recent_slugs(),
    }
    weights = ", ".join(f"{p['key']}={p['weight']}" for p in brand["pillars"])

    user = f"""Today is {today.isoformat()}. Plan {n} carousel topics for the week of {week_start(today).isoformat()}.

Use the signals below. Roughly follow pillar weights ({weights}) but let strong trends override.
Every topic must be timely for the next 2-6 weeks (people plan ahead), concrete, and not a repeat.
Use web search only to verify something time-sensitive (festival dates, closures, new routes) - at most 5 searches.

Signals (JSON):
{json.dumps(compact, ensure_ascii=False)}
"""
    plan: WeeklyPlan = writer.structured(user, WeeklyPlan, search=True, max_searches=5)
    plan.week_of = week_start(today).isoformat()
    out = PLANS_DIR / f"{plan.week_of}.json"
    out.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    return plan


def load_plan(week_of: str | None = None) -> WeeklyPlan | None:
    if week_of:
        f = PLANS_DIR / f"{week_of}.json"
        return WeeklyPlan.model_validate_json(f.read_text(encoding="utf-8")) if f.exists() else None
    files = sorted(PLANS_DIR.glob("*.json"))
    return WeeklyPlan.model_validate_json(files[-1].read_text(encoding="utf-8")) if files else None
