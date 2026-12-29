"""Transient manifest of assets rendered in the current GitHub Actions run.

Stored under .run_artifacts (gitignored), so a later run cannot re-notify old queue items.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .settings import ROOT

DIR = ROOT / ".run_artifacts"
FILE = DIR / "review_ready.json"


def reset() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    FILE.write_text("[]\n", encoding="utf-8")


def add(kind: str, item_id: str, title: str, scheduled_for: str) -> None:
    if kind not in {"carousel", "reel"}:
        return
    DIR.mkdir(parents=True, exist_ok=True)
    try:
        rows = json.loads(FILE.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            rows = []
    except (OSError, ValueError):
        rows = []
    key = (kind, item_id)
    if any((r.get("kind"), r.get("id")) == key for r in rows if isinstance(r, dict)):
        return
    rows.append({
        "kind": kind,
        "id": item_id,
        "title": title.strip()[:180],
        "scheduled_for": scheduled_for,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load() -> list[dict]:
    try:
        rows = json.loads(FILE.read_text(encoding="utf-8"))
        return [r for r in rows if isinstance(r, dict) and r.get("kind") in {"carousel", "reel"}
                and r.get("id") and r.get("scheduled_for")]
    except (OSError, ValueError):
        return []
