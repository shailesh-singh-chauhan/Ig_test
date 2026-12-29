"""Approval queues backed by CSV files.

  content/queue.csv          carousels
  content/shorts/queue.csv   Shorts / Reels
  content/videos/long_queue.csv   long YouTube videos

Statuses: pending -> approved -> published
                  -> rejected
Edit the CSV by hand (or on GitHub from your phone): just change the status column.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from pathlib import Path

from .settings import LONG_QUEUE, QUEUE_CSV, SHORTS_QUEUE, load_brand

FIELDS = ["id", "created", "scheduled_for", "status", "pillar", "hook", "slides",
          "ig_media_id", "ig_permalink", "published_at", "notes", "yt_video_id", "yt_privacy"]

TEST_PREFIXES = ("demo-", "zz-")


def is_test_id(pid: str) -> bool:
    """Demo and local test items are never queued or published."""
    return pid.startswith(TEST_PREFIXES)


DAY_IDX = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}


class Queue:
    def __init__(self, path: Path, posting_path: tuple[str, ...]):
        self.path = path
        self.posting_path = posting_path

    def _posting(self) -> dict:
        b = load_brand()
        for k in self.posting_path:
            b = b[k]
        return b

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        with open(self.path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def _write(self, rows: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for r in rows:
                w.writerow({k: (r.get(k) or "") for k in FIELDS})

    def all_rows(self) -> list[dict]:
        return self._read()

    def has(self, pid: str) -> bool:
        return any(r["id"] == pid for r in self._read())

    def add(self, pid: str, pillar: str, hook: str, n_slides: int, scheduled_for: date, notes: str = "") -> None:
        rows = self._read()
        if is_test_id(pid) or any(r["id"] == pid for r in rows):
            return
        rows.append({
            "id": pid, "created": date.today().isoformat(), "scheduled_for": scheduled_for.isoformat(),
            "status": "pending", "pillar": pillar, "hook": hook, "slides": str(n_slides), "notes": notes,
        })
        self._write(rows)

    def set_status(self, pid: str, status: str, **extra: str) -> bool:
        rows = self._read()
        for r in rows:
            if r["id"] == pid:
                r["status"] = status
                r.update(extra)
                self._write(rows)
                return True
        return False

    def next_slots(self, n: int, start: date | None = None) -> list[date]:
        """Next n posting dates from the posting days, skipping dates already taken."""
        wanted = {DAY_IDX[d] for d in self._posting()["days"]}
        taken = {r["scheduled_for"] for r in self._read() if r["status"] in ("pending", "approved")}
        d = start or date.today()
        out: list[date] = []
        while len(out) < n and d <= date.today() + timedelta(days=90):
            if d.weekday() in wanted and d.isoformat() not in taken:
                out.append(d)
            d += timedelta(days=1)
        return out

    def due_for_publish(self, today: date | None = None) -> dict | None:
        today = today or date.today()
        cands = [r for r in self._read() if r["status"] == "approved" and r["scheduled_for"] <= today.isoformat()
                 and not is_test_id(r["id"])]
        cands.sort(key=lambda r: r["scheduled_for"])
        return cands[0] if cands else None

    def mark_published(self, pid: str, **ids: str) -> None:
        self.set_status(pid, "published", published_at=datetime.now().isoformat(timespec="minutes"), **ids)


CAROUSELS = Queue(QUEUE_CSV, ("posting",))
SHORTS = Queue(SHORTS_QUEUE, ("shorts", "posting"))      # Shorts/Reels: story shorts and legacy short.json
LONG = Queue(LONG_QUEUE, ("long_video", "posting"))       # long YouTube videos


# --- carousel queue shortcuts (used by run.py and analytics.py) ---
def all_rows() -> list[dict]:
    return CAROUSELS.all_rows()


def add(pid, pillar, hook, n_slides, scheduled_for, notes=""):
    CAROUSELS.add(pid, pillar, hook, n_slides, scheduled_for, notes)


def set_status(pid: str, status: str, **extra: str) -> bool:
    return CAROUSELS.set_status(pid, status, **extra)


def next_slots(n: int, start: date | None = None) -> list[date]:
    return CAROUSELS.next_slots(n, start)


def due_for_publish(today: date | None = None) -> dict | None:
    return CAROUSELS.due_for_publish(today)


def mark_published(pid: str, ig_media_id: str) -> None:
    CAROUSELS.mark_published(pid, ig_media_id=ig_media_id)
