"""Google Drive: read the media inbox folder you drop phone photos/videos into.
Uses the same OAuth client and refresh token as YouTube (scope drive.readonly)."""
from __future__ import annotations

from pathlib import Path

import requests

from . import youtube
from .settings import env

API = "https://www.googleapis.com/drive/v3"


def configured() -> bool:
    return youtube.configured() and bool(env("DRIVE_FOLDER_ID"))


def list_folder(folder_id: str | None = None) -> list[dict]:
    folder_id = folder_id or env("DRIVE_FOLDER_ID", required=True)
    tok = youtube.access_token()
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
    tok = youtube.access_token()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(f"{API}/files/{file_id}", params={"alt": "media"},
                      headers={"Authorization": f"Bearer {tok}"}, stream=True, timeout=600) as r:
        if r.status_code >= 400:
            raise RuntimeError(f"Drive download failed {r.status_code}: {r.text[:300]}")
        with open(dest, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    return dest
