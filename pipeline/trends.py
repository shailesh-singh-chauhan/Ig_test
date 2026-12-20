"""Trend scanner: collects free public signals about what people are asking about
India travel right now, and writes them to content/trends/<date>.json.

Sources (all free, no login):
  * Reddit top posts of the week from travel subreddits (RSS feed; the .json endpoint
    returns 403 to scripts, and Reddit may block cloud IPs entirely, so this can be empty)
  * Google and YouTube search autocomplete for this/next month's seasonal places:
    what people are actually typing ("spiti trip in may", "goa budget 3 days")
  * YouTube: the most-viewed India travel videos of the last 14 days (needs the YT_* secrets)
  * Google Trends daily trending searches RSS for India
  * The seasonal calendar in brand.yaml (this month + next month)
  * Our own analytics summary, if one exists (what worked for *us*)

Claude later ranks these in plan.py. Everything here is best-effort: a source
that fails is skipped, never fatal.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import requests

from .settings import ANALYTICS_DIR, TRENDS_DIR, cfg, load_brand

UA = {"User-Agent": "india-travel-ig-planner/0.2 (content research script)"}
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"}
SUGGEST_URL = "https://suggestqueries.google.com/complete/search"
# Defaults; override in brand.yaml under trend_research. Which patterns get probed is decided by
# how each pillar performs on our channel (performance.pillar_weights).
PILLAR_PATTERNS = {
    "itinerary": ["itinerary", "trip plan", "in 3 days"],
    "offbeat": ["offbeat places", "places near", "alternative"],
    "costs_hacks": ["budget", "trip cost", "how to reach"],
    "seasonal": ["best time to visit", "in {month}"],
    "mistakes": ["tips", "things to know"],
}
# autocomplete noise: other meanings of the words, other-language channels, songs, news
SUGGEST_NOISE = ["tripura", "tripathi", "tripadvisor", "psc", " live", "song", "malayalam", "tamil", "telugu",
                 "kannada", "highlights", "collection", "tmkoc", "dress", "budget 20", "vlog"]


def noise_words() -> list[str]:
    return cfg("trend_research.noise", SUGGEST_NOISE)
TIMEOUT = 15


def reddit_top(subreddit: str, limit: int = 15) -> list[dict]:
    """Top posts of the week via RSS. RSS has no score, so rank is the feed order (1 = top)."""
    import feedparser  # lazy: optional dependency

    url = f"https://www.reddit.com/r/{subreddit}/top/.rss?t=week&limit={limit}"
    r = requests.get(url, headers=BROWSER_UA, timeout=TIMEOUT)
    r.raise_for_status()
    feed = feedparser.parse(r.content)
    return [
        {"source": f"r/{subreddit}", "title": e.get("title", ""), "score": limit - i, "rank": i + 1}
        for i, e in enumerate(feed.entries[:limit])
    ]


def search_suggestions(query: str, youtube: bool = False) -> list[str]:
    """Google (or YouTube) autocomplete for a query: real searches people make."""
    params = {"client": "firefox", "hl": cfg("region.language", "en"), "gl": cfg("region.country_code", "in"), "q": query}
    if youtube:
        params["ds"] = "yt"
    r = requests.get(SUGGEST_URL, params=params, headers=BROWSER_UA, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    return [x for x in (data[1] if len(data) > 1 else [])
            if isinstance(x, str) and x.lower() != query.lower() and not any(n in x.lower() for n in noise_words())]


def _place_name(entry: str) -> str:
    """'Holi in Mathura/Vrindavan' -> 'Mathura', 'Rann of Kutch (Rann Utsav)' -> 'Rann of Kutch'."""
    name = entry.split("(")[0].strip()
    if " in " in name:
        name = name.split(" in ", 1)[1]
    return name.split("/")[0].strip()


def ordered_patterns(weights: dict[str, float]) -> list[tuple[str, str]]:
    """(pillar, pattern) pairs, best-performing pillars first, interleaved for variety."""
    pats = cfg("trend_research.pillar_patterns", PILLAR_PATTERNS)
    order = sorted(pats, key=lambda p: -weights.get(p, 0.5))
    out, i = [], 0
    while any(i < len(pats[p]) for p in order):
        out += [(p, pats[p][i]) for p in order if i < len(pats[p])]
        i += 1
    return out


def seasonal_searches(season: dict, max_places: int | None = None, today: date | None = None) -> list[dict]:
    """Autocomplete for '<place> <pattern>': places = our best performers + this/next month's calendar;
    patterns = picked by how each content pillar performs for us."""
    from . import performance
    today = today or date.today()
    max_places = max_places or int(cfg("trend_research.max_places", 8))
    per_place = int(cfg("trend_research.patterns_per_place", 3))
    month = date(today.year, today.month, 1).strftime("%B").lower()
    places: list[str] = [p["place"] for p in performance.top_places(int(cfg("trend_research.performer_places", 3)))]
    for block in season.values():
        for entries in block.values():
            for e in entries:
                p = _place_name(e)
                if p and p.lower() not in [x.lower() for x in places] and "planning" not in p.lower():
                    places.append(p)
    pats = ordered_patterns(performance.pillar_weights())
    out = []
    for i, place in enumerate(places[:max_places]):
        picks = [pats[0]] + [pats[1 + (i * (per_place - 1) + j) % max(len(pats) - 1, 1)] for j in range(per_place - 1)] if pats else []
        for pillar, pat in dict.fromkeys(picks):
            pat = pat.format(month=month)
            q = (pat.format(place=place) if "{place}" in pat else f"{place} {pat}").lower()
            for yt in (False, True):
                try:
                    sugg = search_suggestions(q, youtube=yt)
                except Exception:  # noqa: BLE001 - best effort, keep going
                    continue
                if sugg:
                    out.append({"source": "youtube_search" if yt else "google_search", "pillar": pillar,
                                "query": q, "suggestions": sugg[:8]})
    return out


def youtube_top_videos(queries: list[str] | None = None, days: int = 14, per_query: int = 10) -> list[dict]:
    """Most-viewed recent India travel videos (YouTube Data API, ~100 quota units per query)."""
    from . import youtube

    if not youtube.configured():
        return []
    queries = queries or cfg("trend_research.youtube_queries", ["india travel", "india trip budget"])
    tok = youtube.access_token()
    after = (date.today() - timedelta(days=days)).isoformat() + "T00:00:00Z"
    out = []
    for q in queries:
        r = requests.get(f"{youtube.API}/search", headers={"Authorization": f"Bearer {tok}"}, timeout=TIMEOUT,
                         params={"part": "snippet", "q": q, "type": "video", "order": "viewCount",
                                 "publishedAfter": after, "regionCode": cfg("region.youtube_region", "IN"),
                                 "relevanceLanguage": cfg("region.language", "en"),
                                 "maxResults": per_query})
        r.raise_for_status()
        for it in r.json().get("items", []):
            sn = it.get("snippet", {})
            out.append({"source": "youtube_top", "query": q, "title": sn.get("title", ""),
                        "channel": sn.get("channelTitle", ""), "published": sn.get("publishedAt", "")[:10]})
    return out


def google_trends_daily(geo: str = "IN") -> list[dict]:
    import feedparser  # lazy: optional dependency

    feed = feedparser.parse(f"https://trends.google.com/trending/rss?geo={geo}")
    out = []
    for e in feed.entries[:30]:
        out.append(
            {
                "source": "google_trends",
                "title": e.get("title", ""),
                "traffic": e.get("ht_approx_traffic", ""),
            }
        )
    return out


def seasonal(brand: dict, today: date) -> dict:
    """This and next month's places: the learned calendar (config/seasons.json) first, seed second."""
    from . import seasons
    this_m, next_m = seasons.upcoming(today, 2)
    return {"this_month": {this_m: seasons.places_for(this_m)}, "next_month": {next_m: seasons.places_for(next_m)}}


def latest_analytics_summary() -> str:
    files = sorted(ANALYTICS_DIR.glob("summary_*.md"))
    return files[-1].read_text(encoding="utf-8") if files else ""


def collect(today: date | None = None) -> dict:
    today = today or date.today()
    brand = load_brand()
    signals: dict = {
        "collected_on": today.isoformat(),
        "seasonal": seasonal(brand, today),
        "reddit": [],
        "searches": [],
        "youtube_top": [],
        "google_trends": [],
        "errors": [],
        "own_analytics_summary": latest_analytics_summary(),
        "performance": {},
    }
    try:
        from . import performance, seasons
        signals["performance"] = {"pillar_weights": performance.pillar_weights(),
                                  "top_places": performance.top_places(8),
                                  "calendar_last_updated": (seasons.learned().updated if seasons.learned() else None),
                                  "calendar_refresh_due": seasons.due(today)}
    except Exception as e:  # noqa: BLE001
        signals["errors"].append(f"performance: {e}")
    import time
    for i, sub in enumerate(brand.get("trend_sources", {}).get("subreddits", [])):
        if i:
            time.sleep(3)  # Reddit rate-limits bursts (429)
        try:
            signals["reddit"].extend(reddit_top(sub))
        except Exception as e:  # noqa: BLE001 - best effort
            signals["errors"].append(f"reddit {sub}: {e}")
    try:
        signals["searches"] = seasonal_searches(signals["seasonal"], today=today)
        if not signals["searches"]:
            signals["errors"].append("search suggestions: no results (network blocked?)")
    except Exception as e:  # noqa: BLE001
        signals["errors"].append(f"search suggestions: {e}")
    try:
        signals["youtube_top"] = youtube_top_videos()
    except Exception as e:  # noqa: BLE001
        signals["errors"].append(f"youtube top videos: {e}")
    try:
        signals["google_trends"] = google_trends_daily(
            brand.get("trend_sources", {}).get("google_trends_geo", "IN")
        )
    except Exception as e:  # noqa: BLE001
        signals["errors"].append(f"google_trends: {e}")

    # Keep only travel-ish Google Trends items to save tokens
    kw = tuple(cfg("trend_research.google_trends_keywords", [
        "travel", "trip", "tour", "flight", "train", "irctc", "hotel", "visa", "holiday",
        "beach", "hill", "snow", "festival", "trek", "goa", "kerala", "kashmir", "ladakh",
        "rajasthan", "himachal", "uttarakhand", "sikkim", "meghalaya", "andaman"]))
    signals["google_trends"] = [
        g for g in signals["google_trends"] if any(k in g["title"].lower() for k in kw)
    ]

    # Seasonal discovery autocomplete (used by the monthly calendar refresh), stored so a run
    # without open internet (the Claude Code cloud routine) can still read it.
    try:
        from . import seasons
        signals["season_discovery"] = seasons.discovery_signals(today)
    except Exception as e:  # noqa: BLE001
        signals["season_discovery"] = []
        signals["errors"].append(f"season discovery: {e}")

    external = ("reddit", "searches", "youtube_top", "google_trends", "season_discovery")
    if any(signals.get(k) for k in external):
        signals["external_collected_on"] = today.isoformat()
    else:
        # Nothing reachable (blocked network). Keep the last real collection (normally made by the
        # "Collect trends" GitHub Action) if it is recent, instead of overwriting it with nothing.
        prev = _latest_external(today)
        if prev:
            for k in external:
                signals[k] = prev.get(k, [])
            signals["external_collected_on"] = prev["external_collected_on"]
            signals["errors"].append(f"network blocked here: reused signals collected on "
                                     f"{prev['external_collected_on']} (GitHub Actions)")

    out = TRENDS_DIR / f"{today.isoformat()}.json"
    out.write_text(json.dumps(signals, indent=2, ensure_ascii=False), encoding="utf-8")
    return signals


def _latest_external(today: date, max_age_days: int = 8) -> dict | None:
    """Newest trends file that holds real external signals, if not older than max_age_days."""
    for f in sorted(TRENDS_DIR.glob("20*.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        got = d.get("external_collected_on") or (f.stem if any(
            d.get(k) for k in ("reddit", "searches", "youtube_top", "google_trends")) else None)
        if not got:
            continue
        if today - date.fromisoformat(got) > timedelta(days=max_age_days):
            return None
        d["external_collected_on"] = got
        return d
    return None


def load_latest(max_age_days: int = 7) -> dict | None:
    files = sorted(TRENDS_DIR.glob("20*.json"))
    if not files:
        return None
    latest = files[-1]
    d = date.fromisoformat(latest.stem)
    if date.today() - d > timedelta(days=max_age_days):
        return None
    return json.loads(latest.read_text(encoding="utf-8"))


if __name__ == "__main__":
    s = collect()
    print(f"reddit: {len(s['reddit'])}, searches: {len(s['searches'])}, youtube top: {len(s['youtube_top'])}, "
          f"google trends: {len(s['google_trends'])}, errors: {s['errors']}")
