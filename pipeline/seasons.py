"""Self-updating seasonal calendar.

brand.yaml `seasons` is only the *seed*. Once a month the planner (Claude Code routine, or the
API in API-key mode) refreshes config/seasons.json from fresh evidence:
  * what people search for each upcoming month (Google/YouTube autocomplete for
    "places to visit in <month> in india" and similar, see discovery_signals),
  * which places did well on our own channel (performance.py),
  * web search to verify this year's festival dates and weather/road windows.
The trend scanner then uses the learned calendar first and the seed only as a fallback, so the
destinations it researches change with the year instead of staying a fixed list.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from .models import SeasonCalendar
from .settings import CONFIG_DIR, cfg, load_brand

LEARNED = CONFIG_DIR / "seasons.json"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
        "October", "November", "December"]
DISCOVERY_PATTERNS = [
    "places to visit in {month} in {country}",
    "best places to visit in {country} in {month}",
    "{month} trip {country}",
    "festivals in {month} {country}",
]


def learned() -> SeasonCalendar | None:
    if not LEARNED.exists():
        return None
    return SeasonCalendar.model_validate_json(LEARNED.read_text(encoding="utf-8"))


def refresh_days() -> int:
    return int(cfg("seasons_refresh_days", 30))


def due(today: date | None = None) -> bool:
    cal = learned()
    if not cal:
        return True
    today = today or date.today()
    try:
        return today - date.fromisoformat(cal.updated) >= timedelta(days=refresh_days())
    except ValueError:
        return True


def places_for(month: str) -> list[str]:
    """Learned entries first (fresh, verified), then seed entries not already covered."""
    out: list[str] = []
    cal = learned()
    if cal:
        out += [e.place for e in cal.months.get(month, [])]
    seen = {p.lower() for p in out}
    for p in (load_brand().get("seasons") or {}).get(month, []):
        if p.lower() not in seen:
            out.append(p)
    return out


def entries_for(month: str) -> list[dict]:
    cal = learned()
    rows = [e.model_dump() for e in cal.months.get(month, [])] if cal else []
    seen = {r["place"].lower() for r in rows}
    rows += [{"place": p, "why": "seed list in brand.yaml (not verified this year)", "confidence": "low"}
             for p in (load_brand().get("seasons") or {}).get(month, []) if p.lower() not in seen]
    return rows


def upcoming(today: date | None = None, n: int = 3) -> list[str]:
    today = today or date.today()
    return [MONTHS[(today.month - 1 + i) % 12] for i in range(n)]


def discovery_signals(today: date | None = None) -> list[dict]:
    """Autocomplete for month-level queries: which places people associate with each upcoming month."""
    from .trends import search_suggestions
    country = cfg("region.country_name", "india")
    out = []
    for m in upcoming(today):
        month = FULL[MONTHS.index(m)].lower()
        for pat in cfg("trend_research.season_discovery_patterns", DISCOVERY_PATTERNS):
            q = pat.format(month=month, country=country)
            for yt in (False, True):
                try:
                    sugg = search_suggestions(q, youtube=yt)
                except Exception:  # noqa: BLE001
                    continue
                if sugg:
                    out.append({"month": m, "source": "youtube_search" if yt else "google_search",
                                "query": q, "suggestions": sugg[:10]})
    return out


def context(today: date | None = None) -> dict:
    """Everything needed to refresh the calendar (printed by `run.py seasons-context`)."""
    from . import performance
    today = today or date.today()
    cal = learned()
    discovery = discovery_signals(today)
    if not discovery:  # blocked network: use what the "Collect trends" GitHub Action stored
        from .trends import _latest_external
        prev = _latest_external(today) or {}
        discovery = prev.get("season_discovery", [])
    return {
        "today": today.isoformat(),
        "refresh_due": due(today),
        "last_updated": cal.updated if cal else None,
        "months_to_refresh": upcoming(today),
        "current_calendar": {m: entries_for(m) for m in upcoming(today)},
        "what_people_search_by_month": discovery,
        "our_best_places": performance.top_places(8),
        "schema": SeasonCalendar.model_json_schema(),
    }


def save(cal: SeasonCalendar) -> None:
    old = learned()
    months = dict(old.months) if old else {}
    months.update(cal.months)                       # refresh the months given, keep the rest
    bad = [m for m in months if m not in MONTHS]
    if bad:
        raise ValueError(f"unknown month keys {bad}; use {MONTHS}")
    merged = SeasonCalendar(updated=cal.updated, months={m: months[m] for m in MONTHS if m in months}, notes=cal.notes)
    LEARNED.write_text(merged.model_dump_json(indent=1), encoding="utf-8")


def validate_file() -> list[str]:
    if not LEARNED.exists():
        return ["config/seasons.json does not exist yet"]
    try:
        cal = learned()
    except Exception as e:  # noqa: BLE001
        return [f"invalid JSON/schema: {e}"]
    probs = [f"unknown month key {m}" for m in cal.months if m not in MONTHS]
    for m in upcoming():
        if len(cal.months.get(m, [])) < 4:
            probs.append(f"{m}: only {len(cal.months.get(m, []))} entries (want 6-12)")
    try:
        date.fromisoformat(cal.updated)
    except ValueError:
        probs.append("updated must be an ISO date")
    return probs


def refresh_with_api(today: date | None = None) -> SeasonCalendar:
    """API mode (Gemini or Claude, see writer.py): refreshes the next 3 months, verifying dates with web search."""
    from . import writer
    today = today or date.today()
    ctx = context(today)
    ctx.pop("schema")
    user = f"""Today is {today.isoformat()}. Refresh our seasonal travel calendar for {', '.join(ctx['months_to_refresh'])}.

For each of those months give 6-12 destinations or events that are genuinely good THAT month this year:
weather windows, festivals (verify this year's dates with web search), snow, blooms, wildlife, roads or
parks opening/closing. Use the search data to find places people are looking for, keep the good seed
entries, drop ones that don't fit, add new ones. Prefer places our audience can act on (budget, reachable).
Mark confidence low when you could not verify a date. Set updated to {today.isoformat()}.
Only include the months listed. Use at most 8 web searches.

Evidence (JSON):
{json.dumps(ctx, ensure_ascii=False)}
"""
    cal: SeasonCalendar = writer.structured(user, SeasonCalendar, search=True, max_searches=8)
    cal.updated = today.isoformat()
    save(cal)
    return cal
