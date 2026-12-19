"""Google Drive: read the media inbox folders you drop phone photos/videos into.
Read-only (scope drive.readonly): the pipeline can never change or delete anything in your Drive.
Uses DRIVE_REFRESH_TOKEN (a login of your personal Google account) when set, else the YouTube login.
Only the folders listed in brand.yaml `drive.folders` (and DRIVE_FOLDER_ID / DRIVE_AI_CLIPS_FOLDER_ID if
set) are ever listed or downloaded. Each folder's role comes from its name:
  name contains "music"             -> background music
  name contains "AI" / "Kling"      -> AI clips (marked ai_generated, AI disclosure added)
  anything else                     -> your own photos and videos"""
from __future__ import annotations

from pathlib import Path

import requests

from . import youtube
import re

from .settings import cfg, env

API = "https://www.googleapis.com/drive/v3"


def folder_ids() -> list[str]:
    ids = [str(f).strip() for f in (cfg("drive.folders", []) or []) if str(f).strip()]
    for k in ("DRIVE_FOLDER_ID", "DRIVE_AI_CLIPS_FOLDER_ID"):
        if env(k) and env(k) not in ids:
            ids.append(env(k))
    return ids


def configured() -> bool:
    return (youtube.configured() or youtube.personal_configured()) and bool(folder_ids())


def role_for_name(name: str) -> str:
    n = name.lower()
    if "music" in n or "songs" in n or "audio" in n:
        return "music"
    if re.search(r"(^|[^a-z])ai([^a-z]|$)", n) or "kling" in n:
        return "ai"
    return "media"


def folder_name(folder_id: str) -> str:
    r = requests.get(f"{API}/files/{folder_id}", params={"fields": "name", "supportsAllDrives": "true"},
                     headers={"Authorization": f"Bearer {youtube.personal_access_token()}"}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Drive can't open folder {folder_id} ({r.status_code}): is it in the account you "
                           f"signed in with, or shared with it? {r.text[:200]}")
    return r.json().get("name", "")


def folders_by_role() -> dict[str, list[str]]:
    """{'media': [...], 'ai': [...], 'music': [...]} from folder names; env ids keep their meaning."""
    out: dict[str, list[str]] = {"media": [], "ai": [], "music": []}
    for fid in folder_ids():
        if fid == env("DRIVE_AI_CLIPS_FOLDER_ID"):
            role = "ai"
        elif fid == env("DRIVE_FOLDER_ID"):
            role = "media"
        else:
            role = role_for_name(folder_name(fid))
        out[role].append(fid)
    return out


def list_folder(folder_id: str | None = None, kinds: tuple = ("image/", "video/")) -> list[dict]:
    folder_id = folder_id or env("DRIVE_FOLDER_ID", required=True)
    tok = youtube.personal_access_token()
    out, page = [], None
    while True:
        params = {
            "q": f"'{folder_id}' in parents and trashed=false",
            "fields": "nextPageToken, files(id,name,mimeType,size,createdTime)",
            "pageSize": 200,
        }
        if page:
            params["pageToken"] = page
        r = requests.get(f"{API}/files", params=params, headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        if r.status_code >= 400:
            raise RuntimeError(f"Drive list failed {r.status_code}: {r.text[:300]}")
        j = r.json()
        out += [f for f in j.get("files", []) if f["mimeType"].startswith(kinds)]
        page = j.get("nextPageToken")
        if not page:
            return out


def download(file_id: str, dest: Path) -> Path:
    tok = youtube.personal_access_token()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(f"{API}/files/{file_id}", params={"alt": "media"},
                      headers={"Authorization": f"Bearer {tok}"}, stream=True, timeout=600) as r:
        if r.status_code >= 400:
            raise RuntimeError(f"Drive download failed {r.status_code}: {r.text[:300]}")
        with open(dest, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    return dest


def sync_music(dest: Path) -> list[str]:
    """Download new tracks from the music folder(s) into dest (not committed: licences)."""
    dest.mkdir(parents=True, exist_ok=True)
    got = []
    for fid in folders_by_role()["music"]:
        for f in list_folder(fid, kinds=("audio/",)):
            name = re.sub(r"[^\w.\- ]", "_", f["name"])
            if not (dest / name).exists():
                download(f["id"], dest / name)
                got.append(name)
    return got
