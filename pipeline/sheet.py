"""Google Sheet as the approval screen (works well on a phone).

One tab, "Queue", lists every carousel, Short and long video waiting, approved or published,
with a preview link. You change the Status cell (dropdown: pending / approved / rejected) and may
type a note or a new date. GitHub Actions runs `sheet-sync`:

  1. reads your changes from the Sheet into the queue CSVs (the CSVs in git stay the record),
  2. rewrites the Sheet from the CSVs, so new items, published links and dates show up.

Published rows can't be changed from the Sheet. Uses your first personal Google login
(DRIVE_REFRESH_TOKEN or DRIVE_REFRESH_TOKEN_1), else the channel's; the Sheet is created there.
"""
from __future__ import annotations

import os
import re
from datetime import date, datetime
from urllib.parse import quote

import requests

from . import approval, youtube
from .settings import CONFIG_DIR, cfg, env

API = "https://sheets.googleapis.com/v4/spreadsheets"
TAB = "Queue"
HEADERS = ["Type", "ID", "Post date", "Status", "Title", "Preview", "Your notes", "YouTube", "Instagram", "Updated", "Recommended time (IST)", "Draft pack"]
EDITABLE_STATUSES = ("pending", "approved", "rejected")
QUEUES = (("Carousel", approval.CAROUSELS), ("Short/Reel", approval.SHORTS), ("Long video", approval.LONG))


def configured() -> bool:
    return (youtube.configured() or youtube.personal_configured()) and bool(_sheet_id_or_empty())


def _sheet_id_or_empty() -> str:
    return env("SHEET_ID") or str(cfg("sheet_id", "") or "").strip()


def _repo() -> str:
    """owner/repo, from GitHub Actions or MEDIA_BASE_URL (raw.githubusercontent.com/<owner>/<repo>/...)."""
    if os.getenv("GITHUB_REPOSITORY"):
        return os.environ["GITHUB_REPOSITORY"]
    m = re.search(r"githubusercontent\.com/([^/]+/[^/]+)/", env("MEDIA_BASE_URL"))
    return m.group(1) if m else ""


def preview_link(kind: str, pid: str) -> str:
    repo = _repo()
    if not repo:
        return ""
    base = f"https://github.com/{repo}"
    if kind == "Carousel":
        return f"{base}/tree/main/content/posts/{pid}"
    release = "video-media" if kind == "Long video" else "shorts-media"
    return f"{base}/releases/download/{release}/{pid}.mp4"


def _req(method: str, url: str, **kw) -> dict:
    r = requests.request(method, url, headers={"Authorization": f"Bearer {youtube.personal_access_token()}"},
                         timeout=60, **kw)
    if r.status_code >= 400:
        hint = ""
        if r.status_code in (401, 403):
            hint = ("\nIf this mentions scopes or permission: run `python run.py youtube-auth` again "
                    "(the Sheet needs the newer login) and update YT_REFRESH_TOKEN.")
        raise RuntimeError(f"Google Sheets {method} failed {r.status_code}: {r.text[:300]}{hint}")
    return r.json() if r.content else {}


def _sheet_id() -> str:
    sid = _sheet_id_or_empty()
    if not sid:
        raise SystemExit("No approval Sheet yet: run `python run.py sheet-setup` (or the 'Set up approval Sheet' workflow).")
    return sid


def create_sheet(title: str = "Chalain Ghoomne – Content") -> str:
    """Create the Sheet in the signed-in Google account and save its id in config/brand.yaml."""
    res = _req("POST", API, json={"properties": {"title": title}, "sheets": [{"properties": {"title": TAB}}]})
    sid = res["spreadsheetId"]
    path = CONFIG_DIR / "brand.yaml"
    text = path.read_text(encoding="utf-8")
    new = re.sub(r'^sheet_id:.*$', f'sheet_id: "{sid}"', text, count=1, flags=re.M)
    if new == text:
        new = text.rstrip() + f'\nsheet_id: "{sid}"\n'
    path.write_text(new, encoding="utf-8")
    return sid


def _tab_id() -> int | None:
    meta = _req("GET", f"{API}/{_sheet_id()}", params={"fields": "sheets.properties"})
    for s in meta.get("sheets", []):
        if s["properties"]["title"] == TAB:
            return s["properties"]["sheetId"]
    return None


def setup() -> str:
    """Create the Queue tab with headers, a status dropdown and a frozen header row. Safe to repeat."""
    if not _sheet_id_or_empty():
        create_sheet()
    sid = _sheet_id()
    tab = _tab_id()
    if tab is None:
        res = _req("POST", f"{API}/{sid}:batchUpdate",
                   json={"requests": [{"addSheet": {"properties": {"title": TAB}}}]})
        tab = res["replies"][0]["addSheet"]["properties"]["sheetId"]
    status_col = HEADERS.index("Status")
    reqs = [
        {"updateSheetProperties": {"properties": {"sheetId": tab, "gridProperties": {"frozenRowCount": 1}},
                                   "fields": "gridProperties.frozenRowCount"}},
        {"setDataValidation": {
            "range": {"sheetId": tab, "startRowIndex": 1, "startColumnIndex": status_col,
                      "endColumnIndex": status_col + 1},
            "rule": {"condition": {"type": "ONE_OF_LIST",
                                   "values": [{"userEnteredValue": v} for v in (*EDITABLE_STATUSES, "published")]},
                     "showCustomUi": True, "strict": True}}},
        {"repeatCell": {"range": {"sheetId": tab, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                        "fields": "userEnteredFormat.textFormat.bold"}},
    ]
    _req("POST", f"{API}/{sid}:batchUpdate", json={"requests": reqs})
    write_rows(build_rows())
    return f"https://docs.google.com/spreadsheets/d/{sid}"


def read_sheet() -> list[dict]:
    res = _req("GET", f"{API}/{_sheet_id()}/values/{TAB}!A1:L2000")
    values = res.get("values", [])
    if not values:
        return []
    head = values[0]
    return [dict(zip(head, row + [""] * (len(head) - len(row)))) for row in values[1:]]


def parse_date(s: str) -> str | None:
    """'2026-12-25', '25/12/2026' or '25-12-2026' (Indian sheets show day first) -> '2026-12-25'."""
    s = s.strip()
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        pass
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return None
    return None


def apply_changes(sheet_rows: list[dict]) -> list[str]:
    """Copy status / notes / post date edits from the Sheet into the CSV queues. Returns a change log."""
    by_id = {r.get("ID", "").strip(): r for r in sheet_rows if r.get("ID", "").strip()}
    log = []
    for kind, q in QUEUES:
        rows = q.all_rows()
        changed = False
        for r in rows:
            s = by_id.get(r["id"])
            if not s or r["status"] == "published":
                continue
            new_status = s.get("Status", "").strip().lower()
            if new_status in EDITABLE_STATUSES and new_status != r["status"]:
                log.append(f"{kind} {r['id']}: {r['status']} -> {new_status}")
                r["status"] = new_status
                changed = True
            note = s.get("Your notes", "").strip()
            if note != (r.get("notes") or "").strip():
                r["notes"] = note
                changed = True
            when = parse_date(s.get("Post date", "") or "")
            if when and when != r["scheduled_for"]:
                log.append(f"{kind} {r['id']}: date {r['scheduled_for']} -> {when}")
                r["scheduled_for"] = when
                changed = True
        if changed:
            q._write(rows)
    return log


def _draft_pack_link(kind: str, pid: str) -> str:
    if kind != "Short/Reel" or pid.startswith("external-"):
        return ""
    repo = _repo()
    return f"https://github.com/{repo}/blob/main/content/drafts/instagram/{pid}.md" if repo else ""


def _recommended_time(kind: str, scheduled_for: str) -> str:
    from . import schedule
    from datetime import date
    fmt = {"Carousel": "carousel", "Short/Reel": "short", "Long video": "long"}.get(kind)
    if not fmt:
        return ""
    try:
        rec = schedule.recommendation(fmt, date.fromisoformat(scheduled_for))
        return f"{rec['time_ist']} · {rec['confidence']} confidence"
    except (ValueError, KeyError, TypeError):
        return ""


def build_rows() -> list[list[str]]:
    out = []
    for kind, q in QUEUES:
        for r in q.all_rows():
            if approval.is_test_id(r["id"]):
                continue
            yt = f"https://youtu.be/{r['yt_video_id']}" if r.get("yt_video_id") else ""
            ig = r.get("ig_permalink") or ("posted" if r.get("ig_media_id") else "")
            preview = preview_link(kind, r["id"])
            if r.get("ig_permalink"):
                preview = r["ig_permalink"]
            elif yt and r["id"].startswith("external-"):
                preview = yt
            notes = r.get("notes", "")
            if r.get("yt_privacy") and r["yt_privacy"] != "public":
                visibility = f"YouTube visibility: {r['yt_privacy']}."
                notes = f"{notes} | {visibility}" if notes else visibility
            out.append([kind, r["id"], r["scheduled_for"], r["status"], r.get("hook", ""),
                        preview, notes, yt, ig, r.get("published_at", ""),
                        "" if r["status"] == "published" else _recommended_time(kind, r["scheduled_for"]),
                        _draft_pack_link(kind, r["id"])])
    # what needs you first: pending, then approved, then the rest; each by date
    order = {"pending": 0, "approved": 1, "rejected": 2, "published": 3}
    out.sort(key=lambda row: (order.get(row[3], 9), row[2] if row[3] != "published" else "~" + row[2]))
    return out


def archive_current_queue() -> str:
    """Copy the current Queue tab into a dated archive tab before destructive reconciliation."""
    sid = _sheet_id()
    values = _req("GET", f"{API}/{sid}/values/{TAB}!A1:L2000").get("values", [])
    if not values:
        raise RuntimeError("Queue tab is empty; refusing to perform destructive reconciliation without a backup.")

    meta = _req("GET", f"{API}/{sid}", params={"fields": "sheets.properties"})
    existing = {x["properties"]["title"] for x in meta.get("sheets", [])}
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    title = f"Archive {stamp}"
    suffix = 2
    while title in existing:
        title = f"Archive {stamp}-{suffix}"
        suffix += 1

    created = _req("POST", f"{API}/{sid}:batchUpdate",
                   json={"requests": [{"addSheet": {"properties": {"title": title}}}]})
    if not created.get("replies"):
        raise RuntimeError("Google Sheets did not confirm creation of the archive tab; Queue was not changed.")
    a1 = quote(f"'{title}'!A1", safe="")
    _req("PUT", f"{API}/{sid}/values/{a1}", params={"valueInputOption": "RAW"},
         json={"values": values})
    return title


def write_rows(rows: list[list[str]]) -> None:
    sid = _sheet_id()
    _req("POST", f"{API}/{sid}/values/{TAB}!A1:L2000:clear", json={})
    _req("PUT", f"{API}/{sid}/values/{TAB}!A1", params={"valueInputOption": "RAW"},
         json={"values": [HEADERS] + rows})


def sync() -> list[str]:
    log = apply_changes(read_sheet())
    write_rows(build_rows())
    return log
