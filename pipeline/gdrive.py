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


_FOLDER_LOGIN: dict[str, str | None] = {}   # folder id -> the login that can open it


def _get(url: str, login: str | None, **kw) -> requests.Response:
    return requests.get(url, headers={"Authorization": f"Bearer {youtube.token_for(login)}"}, timeout=kw.pop("timeout", 30), **kw)


def login_for_folder(folder_id: str) -> str | None:
    """Find which of your Google logins can open this folder (tries each one, remembers the answer)."""
    if folder_id in _FOLDER_LOGIN:
        return _FOLDER_LOGIN[folder_id]
    errors = []
    for login in youtube.drive_logins():
        r = _get(f"{API}/files/{folder_id}", login, params={"fields": "name", "supportsAllDrives": "true"})
        if r.status_code < 400:
            _FOLDER_LOGIN[folder_id] = login
            _FOLDER_NAMES[folder_id] = r.json().get("name", "")
            return login
        errors.append(str(r.status_code))
    raise RuntimeError(f"None of your Google logins can open Drive folder {folder_id} (errors {', '.join(errors) or 'no logins'}). "
                       "Is it in one of the signed-in accounts, or shared with one?")


_FOLDER_NAMES: dict[str, str] = {}


def folder_name(folder_id: str) -> str:
    login_for_folder(folder_id)
    return _FOLDER_NAMES.get(folder_id, "")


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
    """Files in a folder. Each dict gets "login" (which account can read it) for download()."""
    folder_id = folder_id or env("DRIVE_FOLDER_ID", required=True)
    login = login_for_folder(folder_id)
    out, page = [], None
    while True:
        params = {
            "q": f"'{folder_id}' in parents and trashed=false",
            "fields": "nextPageToken, files(id,name,mimeType,size,createdTime)",
            "pageSize": 200, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
        }
        if page:
            params["pageToken"] = page
        r = _get(f"{API}/files", login, params=params)
        if r.status_code >= 400:
            raise RuntimeError(f"Drive list failed {r.status_code}: {r.text[:300]}")
        j = r.json()
        out += [{**f, "login": login} for f in j.get("files", []) if f["mimeType"].startswith(kinds)]
        page = j.get("nextPageToken")
        if not page:
            return out


def download(file_id: str, dest: Path, login: str | None | bool = False) -> Path:
    """Download a file. login=False: try each of your logins until one can read it."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    logins = youtube.drive_logins() if login is False else [login]
    last = ""
    for lg in logins:
        with _get(f"{API}/files/{file_id}", lg, params={"alt": "media", "supportsAllDrives": "true"},
                  stream=True, timeout=600) as r:
            if r.status_code >= 400:
                last = f"{r.status_code}: {r.text[:300]}"
                continue
            with open(dest, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
            return dest
    raise RuntimeError(f"Drive download failed {last}")


def sync_music(dest: Path) -> list[str]:
    """Download new tracks from the music folder(s) into dest (not committed: licences)."""
    dest.mkdir(parents=True, exist_ok=True)
    got = []
    for fid in folders_by_role()["music"]:
        for f in list_folder(fid, kinds=("audio/",)):
            name = re.sub(r"[^\w.\- ]", "_", f["name"])
            if not (dest / name).exists():
                download(f["id"], dest / name, f.get("login"))
                got.append(name)
    return got
