"""What has worked on *our* channel, as numbers the trend scanner and planner can use.

Reads the newest content/analytics/insights_<date>.json (written by the Sunday workflow) and turns
it into:
  * item scores: saves and shares count most, then reach / views (ranked within each format,
    so a carousel isn't compared with a YouTube video);
  * pillar weights: how well each content pillar performs (0.5 = average) -> which search patterns
    the trend scanner probes more;
  * top places: places that appear in our best-performing posts and videos -> researched first.
With no published content yet, everything is neutral and the seed settings are used.
"""
from __future__ import annotations

import json
import re

from .settings import ANALYTICS_DIR, CONFIG_DIR, CONTENT_DIR, load_brand


def latest_insights() -> dict | None:
    files = sorted(ANALYTICS_DIR.glob("insights_*.json"))
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def _num(d: dict | None, k: str) -> float:
    try:
        return float((d or {}).get(k) or 0)
    except (TypeError, ValueError):
        return 0.0


def _score(item: dict, kind: str) -> float:
    if kind == "posts":
        m = item.get("metrics", {})
        return 3 * _num(m, "saved") + 3 * _num(m, "shares") + 0.02 * _num(m, "reach")
    ig = item.get("instagram") or {}
    yt = item.get("youtube") or {}
    if kind == "shorts":
        return 0.05 * _num(yt, "views") + 3 * _num(ig, "saved") + 3 * _num(ig, "shares") + 0.02 * _num(ig, "reach")
    return 0.2 * _num(yt, "views") + _num(yt, "likes") + 2 * _num(yt, "comments")


def scored_items() -> list[dict]:
    """[{id, kind, pillar, score, pct}] with pct = percentile within its format (0-1)."""
    ins = latest_insights()
    if not ins:
        return []
    out = []
    for kind in ("posts", "shorts", "long_videos"):
        rows = [{"id": it["id"], "kind": kind, "pillar": it.get("pillar") or "", "score": _score(it, kind)}
                for it in ins.get(kind, []) or []]
        rows.sort(key=lambda r: r["score"])
        n = len(rows)
        for i, r in enumerate(rows):
            r["pct"] = (i + 0.5) / n if n else 0.5
        out += rows
    return out


def pillar_weights() -> dict[str, float]:
    """Mean percentile per pillar (0.5 = average, missing pillars = 0.5)."""
    pillars = [p["key"] for p in load_brand().get("pillars", [])]
    acc: dict[str, list[float]] = {p: [] for p in pillars}
    for r in scored_items():
        if r["pillar"] in acc:
            acc[r["pillar"]].append(r["pct"])
    return {p: round(sum(v) / len(v), 3) if v else 0.5 for p, v in acc.items()}


def _known_places() -> list[str]:
    from . import seasons
    names: set[str] = set()
    gc = CONFIG_DIR / "geocache.json"
    if gc.exists():
        names |= set(json.loads(gc.read_text(encoding="utf-8")).keys())
    for m in seasons.MONTHS:
        for p in seasons.places_for(m):
            names.add(p.split("(")[0].split(",")[0].strip().lower())
    return sorted((n for n in names if len(n) >= 3), key=len, reverse=True)


def _item_text(item_id: str, kind: str) -> str:
    path = (CONTENT_DIR / "posts" / item_id / "post.json") if kind == "posts" else (CONTENT_DIR / "videos" / item_id / "story.json")
    if not path.exists() and kind == "shorts":
        path = CONTENT_DIR / "shorts" / item_id / "short.json"
    return path.read_text(encoding="utf-8").lower() if path.exists() else ""


def top_places(n: int = 8, min_pct: float = 0.6) -> list[dict]:
    """Places mentioned in our above-average content, ranked by how well that content did."""
    items = [r for r in scored_items() if r["pct"] >= min_pct]
    if not items:
        return []
    known = _known_places()
    score: dict[str, float] = {}
    for r in items:
        text = _item_text(r["id"], r["kind"])
        try:  # route stops are the most reliable place names
            stops = [s.lower() for b in json.loads(text).get("beats", []) for v in b.get("visuals", [])
                     for s in (v.get("route") or [])]
        except Exception:  # noqa: BLE001
            stops = []
        found = set(stops)
        for name in known:
            if re.search(rf"\b{re.escape(name)}\b", text):
                found.add(name)
        for name in found:
            score[name] = score.get(name, 0) + r["pct"]
    ranked = sorted(score.items(), key=lambda kv: -kv[1])[:n]
    return [{"place": k, "score": round(v, 2)} for k, v in ranked]
