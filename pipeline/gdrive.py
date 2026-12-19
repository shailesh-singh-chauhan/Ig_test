"""Google Drive: read the media inbox folders you drop phone photos/videos into.
Read-only (scope drive.readonly): the pipeline can never change or delete anything in your Drive.
Uses DRIVE_REFRESH_TOKEN (a login of your personal Google account) when set, else the YouTube login.
Only the folders in DRIVE_FOLDER_ID / DRIVE_AI_CLIPS_FOLDER_ID are ever listed or downloaded."""
from __future__ import annotations

from pathlib import Path

import requests

from . import youtube
from .settings import env

API = "https://www.googleapis.com/drive/v3"


def configured() -> bool:
    return (youtube.configured() or youtube.personal_configured()) and bool(env("DRIVE_FOLDER_ID"))


def list_folder(folder_id: str | None = None) -> list[dict]:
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
        out += [f for f in j.get("files", []) if f["mimeType"].startswith(("image/", "video/"))]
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
