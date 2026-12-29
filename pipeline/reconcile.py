"""Reverse-reconcile the approval queues and Google Sheet with real channel uploads.

This is intentionally fail-closed: if either platform inventory cannot be read completely,
nothing is removed. Before the Queue tab is replaced, its current contents are copied to a
dated archive tab in the same Google spreadsheet.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import approval, sheet, youtube
from .publish import IG
from .settings import CONTENT_DIR, env

YT_API = "https://www.googleapis.com/youtube/v3"
IST = ZoneInfo("Asia/Kolkata")
MAX_PAGES = 100


def _http_get(url: str, *, token: str, params: dict) -> dict:
    response = requests.get(
        url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=45
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Platform inventory request failed ({response.status_code}): {response.text[:400]}")
    return response.json()


def _instagram_inventory() -> list[dict]:
    ig = IG()
    out: list[dict] = []
    after = None
    for page in range(MAX_PAGES):
        params = {
            "fields": "id,caption,media_type,media_product_type,timestamp,permalink",
            "limit": 100,
        }
        if after:
            params["after"] = after
        payload = ig._get(f"{ig.user_id}/media", **params)
        out.extend(
            item for item in payload.get("data", [])
            if item.get("id") and item.get("media_product_type") != "STORY"
        )
        after = (payload.get("paging") or {}).get("cursors", {}).get("after")
        if not after or not (payload.get("paging") or {}).get("next"):
            return out
    raise RuntimeError(f"Instagram inventory exceeded the {MAX_PAGES}-page safety limit; refusing partial cleanup.")


def _duration_seconds(value: str) -> float:
    match = re.fullmatch(r"PT(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?", value or "")
    if not match:
        return 0.0
    hours, minutes, seconds = (float(x or 0) for x in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _youtube_inventory() -> list[dict]:
    token = youtube.access_token()
    channels = _http_get(
        f"{YT_API}/channels", token=token, params={"part": "contentDetails", "mine": "true"}
    ).get("items", [])
    if not channels:
        raise RuntimeError("YouTube OAuth returned no channel; refusing to treat the channel as empty.")
    uploads = channels[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if not uploads:
        raise RuntimeError("YouTube uploads playlist was not returned; refusing partial cleanup.")

    playlist_items: list[dict] = []
    page_token = None
    for page in range(MAX_PAGES):
        params = {"part": "snippet,contentDetails,status", "playlistId": uploads, "maxResults": 50}
        if page_token:
            params["pageToken"] = page_token
        payload = _http_get(f"{YT_API}/playlistItems", token=token, params=params)
        playlist_items.extend(payload.get("items", []))
        page_token = payload.get("nextPageToken")
        if not page_token:
            break
    else:
        raise RuntimeError(f"YouTube uploads exceeded the {MAX_PAGES}-page safety limit; refusing partial cleanup.")

    ids = [
        item.get("contentDetails", {}).get("videoId")
        for item in playlist_items
        if item.get("contentDetails", {}).get("videoId")
    ]
    video_details: dict[str, dict] = {}
    for offset in range(0, len(ids), 50):
        payload = _http_get(
            f"{YT_API}/videos", token=token,
            params={"part": "snippet,contentDetails,status", "id": ",".join(ids[offset:offset + 50])}
        )
        video_details.update({item["id"]: item for item in payload.get("items", []) if item.get("id")})

    out = []
    for entry in playlist_items:
        video_id = entry.get("contentDetails", {}).get("videoId")
        detail = video_details.get(video_id)
        if not video_id or not detail:  # deleted/unavailable video
            continue
        snippet = detail.get("snippet", {})
        status = detail.get("status", {})
        duration = _duration_seconds(detail.get("contentDetails", {}).get("duration", ""))
        out.append({
            "id": video_id,
            "title": snippet.get("title") or (entry.get("snippet") or {}).get("title") or video_id,
            "published_at": snippet.get("publishedAt") or (entry.get("snippet") or {}).get("publishedAt", ""),
            "privacy": status.get("privacyStatus", "unknown"),
            "duration_seconds": duration,
            "kind": "Short/Reel" if duration <= 180 else "Long video",
            "url": f"https://youtu.be/{video_id}",
        })
    return out


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = re.sub(r"#[\w]+", " ", text)
    text = re.sub(r"\b(shorts?|reels?)\b", " ", text)
    return re.sub(r"[^\w]+", "", text, flags=re.UNICODE)


def _title_score(left: str, right: str) -> float:
    a, b = _normalise(left), _normalise(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 18 and shorter in longer and len(shorter) / len(longer) >= 0.86:
        return 0.96
    ratio = SequenceMatcher(None, a, b).ratio()
    return ratio if ratio >= 0.94 and min(len(a), len(b)) >= 18 else 0.0


def _local_date(value: str) -> str:
    if not value:
        return datetime.now(IST).date().isoformat()
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=IST)
    return parsed.astimezone(IST).date().isoformat()


def _queues() -> dict[str, object]:
    return {
        "Carousel": approval.CAROUSELS,
        "Short/Reel": approval.SHORTS,
        "Long video": approval.LONG,
    }


def _find_match(state: dict[str, list[dict]], kinds: list[str], field: str,
                external_id: str, title: str) -> tuple[str, dict, str] | None:
    # Prefer stable platform IDs; they are authoritative and never rely on title similarity.
    for kind in kinds:
        for row in state[kind]:
            if row.get(field) == external_id:
                return kind, row, "id"

    # Fall back only to near-exact titles/caption hooks; ambiguous matches are not guessed.
    scored: list[tuple[float, str, dict]] = []
    for kind in kinds:
        for row in state[kind]:
            if row.get(field) and row.get(field) != external_id:
                continue
            score = _title_score(row.get("hook", ""), title)
            if score:
                scored.append((score, kind, row))
    if not scored:
        return None
    scored.sort(key=lambda x: x[0], reverse=True)
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.025:
        return None
    return scored[0][1], scored[0][2], "title"


def _new_external_row(kind: str, platform: str, item: dict, existing: list[dict]) -> dict:
    external_id = item["id"]
    prefix = "external-ig-" if platform == "instagram" else "external-yt-"
    row_id = prefix + external_id
    if any(row.get("id") == row_id for rows in existing for row in rows):
        row_id += "-2"
    published_at = item.get("timestamp") or item.get("published_at") or ""
    post_date = _local_date(published_at)
    title = (item.get("caption") or "").strip().splitlines()[0].strip() if platform == "instagram" else item.get("title", "")
    title = title or item.get("title") or ("Instagram post" if platform == "instagram" else "YouTube video")
    return {
        "id": row_id,
        "created": post_date,
        "scheduled_for": post_date,
        "status": "published",
        "pillar": "external",
        "hook": title[:500],
        "slides": "",
        "ig_media_id": "",
        "ig_permalink": "",
        "published_at": published_at or post_date,
        "notes": f"Imported from {platform}; no matching repository queue item was found.",
        "yt_video_id": "",
        "yt_privacy": "",
    }


def _apply_match(row: dict, platform: str, item: dict) -> None:
    published_at = item.get("timestamp") or item.get("published_at") or ""
    row["status"] = "published"
    row["scheduled_for"] = _local_date(published_at)
    row["published_at"] = published_at or row["scheduled_for"]
    if platform == "instagram":
        row["ig_media_id"] = item["id"]
        row["ig_permalink"] = item.get("permalink", "")
    else:
        row["yt_video_id"] = item["id"]
        row["yt_privacy"] = item.get("privacy", "unknown")


def reconcile() -> dict:
    """Keep only verified Instagram/YouTube uploads in the sheet and source queues."""
    if not sheet.configured():
        raise RuntimeError("Approval Sheet / Google OAuth is not configured; no cleanup was performed.")
    if not env("IG_USER_ID") or not env("IG_ACCESS_TOKEN"):
        raise RuntimeError("IG_USER_ID / IG_ACCESS_TOKEN is missing; no cleanup was performed.")
    if not youtube.configured():
        raise RuntimeError("YouTube OAuth is not configured; no cleanup was performed.")

    # Fetch both complete inventories before touching the Sheet or CSV queues.
    instagram = _instagram_inventory()
    youtube_items = _youtube_inventory()
    if not isinstance(instagram, list) or not isinstance(youtube_items, list):
        raise RuntimeError("A platform returned an invalid inventory; no cleanup was performed.")

    queue_map = _queues()
    state = {kind: queue.all_rows() for kind, queue in queue_map.items()}
    before = {kind: len(rows) for kind, rows in state.items()}
    original_ids = {kind: {row["id"] for row in rows} for kind, rows in state.items()}
    verified_ig_ids = {item["id"] for item in instagram}
    verified_yt_ids = {item["id"] for item in youtube_items}
    # Clear stale IDs before title matching so an old deleted/unavailable upload
    # cannot block a replacement match or keep a ghost row alive.
    for rows in state.values():
        for row in rows:
            if row.get("ig_media_id") not in verified_ig_ids:
                row["ig_media_id"] = ""
                row["ig_permalink"] = ""
            if row.get("yt_video_id") not in verified_yt_ids:
                row["yt_video_id"] = ""
                row["yt_privacy"] = ""
    matched_by_id = 0
    matched_by_title = 0
    imported = 0
    inventory_report = []

    for item in instagram:
        product = (item.get("media_product_type") or "").upper()
        media_type = (item.get("media_type") or "").upper()
        preferred = ["Short/Reel", "Carousel"] if product == "REELS" or media_type == "VIDEO" else ["Carousel", "Short/Reel"]
        caption = (item.get("caption") or "").strip()
        title = caption.splitlines()[0].strip() if caption else "Instagram post"
        match = _find_match(state, preferred, "ig_media_id", item["id"], title)
        if match:
            kind, row, how = match
            matched_by_id += how == "id"
            matched_by_title += how == "title"
        else:
            kind = preferred[0]
            row = _new_external_row(kind, "instagram", item, list(state.values()))
            state[kind].append(row)
            imported += 1
        _apply_match(row, "instagram", item)
        inventory_report.append({
            "platform": "Instagram", "kind": kind, "title": title, "id": item["id"],
            "url": item.get("permalink", ""), "published_at": item.get("timestamp", ""),
        })

    for item in youtube_items:
        preferred = [item["kind"], "Long video" if item["kind"] == "Short/Reel" else "Short/Reel"]
        match = _find_match(state, preferred, "yt_video_id", item["id"], item["title"])
        if match:
            kind, row, how = match
            matched_by_id += how == "id"
            matched_by_title += how == "title"
        else:
            kind = item["kind"]
            row = _new_external_row(kind, "youtube", item, list(state.values()))
            state[kind].append(row)
            imported += 1
        _apply_match(row, "youtube", item)
        inventory_report.append({
            "platform": "YouTube", "kind": kind, "title": item["title"], "id": item["id"],
            "url": item["url"], "privacy": item.get("privacy", "unknown"),
            "published_at": item.get("published_at", ""),
        })

    kept = {
        kind: [
            row for row in rows
            if row.get("ig_media_id") in verified_ig_ids or row.get("yt_video_id") in verified_yt_ids
        ]
        for kind, rows in state.items()
    }
    removed = {
        kind: before[kind] - sum(1 for row in kept[kind] if row["id"] in original_ids[kind])
        for kind in before
    }

    # Archive the old Queue tab first. If backup creation fails, do not rewrite anything.
    archive_tab = sheet.archive_current_queue()

    for kind, queue in queue_map.items():
        queue._write(kept[kind])

    # The Queue tab is now rebuilt exclusively from confirmed uploads.
    sheet.write_rows(sheet.build_rows())

    summary = {
        "reconciled_at": datetime.now(IST).isoformat(timespec="seconds"),
        "archive_tab": archive_tab,
        "instagram_items": len(instagram),
        "youtube_videos": len(youtube_items),
        "matched_by_platform_id": matched_by_id,
        "matched_by_title": matched_by_title,
        "imported_from_social_platforms": imported,
        "removed_from_source_queues": removed,
        "retained_in_queue_and_sheet": {kind: len(rows) for kind, rows in kept.items()},
        "inventory": inventory_report,
    }
    report_dir = CONTENT_DIR / "reconciliation"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "latest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Archive saved in Google Sheet tab: {archive_tab}")
    print(f"Instagram items: {len(instagram)}")
    print(f"YouTube uploads: {len(youtube_items)}")
    print(f"Matched by platform ID: {matched_by_id}; matched by title: {matched_by_title}")
    print(f"Imported external items: {imported}")
    for kind in queue_map:
        print(f"{kind}: {len(kept[kind])} retained of {before[kind]} previous queue rows")
    print("The Queue tab and source CSV queues now contain only verified social uploads.")
    return summary
