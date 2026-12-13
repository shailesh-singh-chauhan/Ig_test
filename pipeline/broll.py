"""Background video clips from Pexels (free API key, licence allows commercial use).
Returns None when there is no key or no result; the renderer then uses a
branded still card with a slow zoom instead."""
from __future__ import annotations

from pathlib import Path

import requests

from .settings import env


def find_clip(query: str, dest_dir: Path, used: set[int]) -> Path | None:
    key = env("PEXELS_API_KEY")
    if not key:
        return None
    try:
        r = requests.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 10},
            headers={"Authorization": key},
            timeout=20,
        )
        r.raise_for_status()
        for v in r.json().get("videos", []):
            if v["id"] in used or v.get("duration", 0) < 4:
                continue
            files = [f for f in v.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and f.get("height") and f.get("width")
                     and f["height"] > f["width"] and f["height"] >= 1280]
            if not files:
                continue
            best = min(files, key=lambda f: abs(f["height"] - 1920))
            dest = dest_dir / f"broll_{v['id']}.mp4"
            if not dest.exists():
                with requests.get(best["link"], stream=True, timeout=60) as dl:
                    dl.raise_for_status()
                    with open(dest, "wb") as fh:
                        for chunk in dl.iter_content(1 << 20):
                            fh.write(chunk)
                (dest_dir / "broll_credits.txt").open("a", encoding="utf-8").write(
                    f"{dest.name}: video by {v.get('user', {}).get('name', '?')} on Pexels {v.get('url', '')}\n")
            used.add(v["id"])
            return dest
    except Exception as e:  # noqa: BLE001 - fall back to a still card
        print(f"  pexels video skipped for '{query}': {e}")
    return None
