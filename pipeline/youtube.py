"""YouTube Data API v3: OAuth refresh-token auth, resumable upload, basic stats.

One-time setup (personal computer, see README "YouTube setup"):
  Google Cloud project -> enable "YouTube Data API v3" -> OAuth consent screen (External,
  publish it to "In production" so the refresh token doesn't expire after 7 days) ->
  Credentials -> OAuth client ID -> "Desktop app". Put YT_CLIENT_ID / YT_CLIENT_SECRET in
  .env, run `python run.py youtube-auth`, store the printed YT_REFRESH_TOKEN as a secret.

Uploads from an API project that Google has not audited are locked to private. Until the
audit is approved, keep YT_PRIVACY=private (the video sits in YouTube Studio) - see README.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from .settings import env, load_brand

TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
API = "https://www.googleapis.com/youtube/v3"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",  # caption (subtitle) upload
    "https://www.googleapis.com/auth/drive.readonly",  # your media inbox folder in Google Drive
    "https://www.googleapis.com/auth/spreadsheets",    # the approval Sheet (SHEET_ID)
]


def configured() -> bool:
    """Google OAuth is set up (used for YouTube and for the Drive media inbox)."""
    return bool(env("YT_CLIENT_ID") and env("YT_CLIENT_SECRET") and env("YT_REFRESH_TOKEN"))


def personal_refresh_tokens() -> list[str]:
    """Logins of your personal Google account(s) for Drive and the Sheet, in order:
    DRIVE_REFRESH_TOKEN, then DRIVE_REFRESH_TOKEN_1 ... DRIVE_REFRESH_TOKEN_9."""
    names = ["DRIVE_REFRESH_TOKEN"] + [f"DRIVE_REFRESH_TOKEN_{i}" for i in range(1, 10)]
    out = []
    for n in names:
        t = env(n).strip()
        if t and t not in out:
            out.append(t)
    return out


def personal_configured() -> bool:
    """At least one personal Google login (Drive + Sheet), separate from the channel's."""
    return bool(env("YT_CLIENT_ID") and env("YT_CLIENT_SECRET") and personal_refresh_tokens())


_TOKENS: dict[str, tuple[str, float]] = {}


def token_for(refresh_token: str | None) -> str:
    """Access token for a refresh token (cached ~50 minutes). None -> the channel's login."""
    import time
    key = refresh_token or "__channel__"
    tok, exp = _TOKENS.get(key, ("", 0.0))
    if tok and time.time() < exp:
        return tok
    tok = access_token(refresh_token)
    _TOKENS[key] = (tok, time.time() + 3000)
    return tok


def drive_logins() -> list[str | None]:
    """Refresh tokens to try for Drive, personal ones first; None = the channel's login."""
    logins: list[str | None] = list(personal_refresh_tokens())
    if configured():
        logins.append(None)
    return logins


def personal_access_token() -> str:
    """Token for the Sheet: the first personal login if set, else the channel's."""
    toks = personal_refresh_tokens()
    return token_for(toks[0] if toks else None)


def access_token(refresh_token: str | None = None) -> str:
    r = requests.post(TOKEN_URL, data={
        "client_id": env("YT_CLIENT_ID", required=True),
        "client_secret": env("YT_CLIENT_SECRET", required=True),
        "refresh_token": refresh_token or env("YT_REFRESH_TOKEN", required=True),
        "grant_type": "refresh_token",
    }, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Google token refresh failed {r.status_code}: {r.text[:300]}\n"
                           "If this says invalid_grant, the refresh token expired or was revoked: run youtube-auth again.")
    return r.json()["access_token"]


def upload(video: Path, title: str, description: str, tags: list[str], privacy: str | None = None) -> str:
    """Resumable upload. Returns the video id. Vertical and under 3 min -> YouTube treats it as a Short."""
    cfg = load_brand()["shorts"]["youtube"]
    privacy = privacy or env("YT_PRIVACY", "private")
    meta = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags,
            "categoryId": str(cfg.get("category_id", "19")),
            "defaultLanguage": cfg.get("language", "en"),
            "defaultAudioLanguage": cfg.get("language", "en"),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": bool(cfg.get("made_for_kids", False)),
            "containsSyntheticMedia": bool(cfg.get("synthetic_media", True)),
        },
    }
    tok = access_token()
    size = video.stat().st_size
    init = requests.post(
        UPLOAD_URL,
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
        data=json.dumps(meta),
        timeout=60,
    )
    if init.status_code >= 400:
        raise RuntimeError(f"YouTube upload init failed {init.status_code}: {init.text[:500]}")
    with open(video, "rb") as fh:
        r = requests.put(init.headers["Location"], data=fh,
                         headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4",
                                  "Content-Length": str(size)}, timeout=900)
    if r.status_code >= 400:
        raise RuntimeError(f"YouTube upload failed {r.status_code}: {r.text[:500]}")
    return r.json()["id"]


def upload_captions(video_id: str, srt: Path, language: str = "en", name: str = "English") -> str:
    """Attach an .srt subtitle track (better accessibility and search than auto-captions)."""
    tok = access_token()
    boundary = "ig-captions-boundary"
    meta = json.dumps({"snippet": {"videoId": video_id, "language": language, "name": name, "isDraft": False}})
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + srt.read_bytes() + \
        f"\r\n--{boundary}--".encode()
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/captions",
                      params={"uploadType": "multipart", "part": "snippet"}, data=body, timeout=120,
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": f"multipart/related; boundary={boundary}"})
    if r.status_code >= 400:
        raise RuntimeError(f"caption upload failed {r.status_code}: {r.text[:300]}")
    return r.json()["id"]


def set_thumbnail(video_id: str, jpg: Path) -> None:
    """Custom thumbnail. Needs a phone-verified YouTube channel; fails harmlessly otherwise."""
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": video_id},
                      data=jpg.read_bytes(), timeout=120,
                      headers={"Authorization": f"Bearer {access_token()}", "Content-Type": "image/jpeg"})
    if r.status_code >= 400:
        raise RuntimeError(f"thumbnail failed {r.status_code}: {r.text[:300]}")


def stats(video_ids: list[str]) -> dict[str, dict]:
    if not video_ids:
        return {}
    tok = access_token()
    out: dict[str, dict] = {}
    for i in range(0, len(video_ids), 50):
        r = requests.get(f"{API}/videos", params={"part": "statistics,status", "id": ",".join(video_ids[i:i + 50])},
                         headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        r.raise_for_status()
        for it in r.json().get("items", []):
            s = it.get("statistics", {})
            out[it["id"]] = {"views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                             "comments": int(s.get("commentCount", 0)),
                             "privacy": it.get("status", {}).get("privacyStatus")}
    return out


def auth_flow(port: int = 8765) -> None:
    """Desktop OAuth flow with a loopback redirect. Run on a personal computer."""
    import webbrowser
    from http.server import BaseHTTPRequestHandler, HTTPServer

    cid, secret = env("YT_CLIENT_ID", required=True), env("YT_CLIENT_SECRET", required=True)
    redirect = f"http://127.0.0.1:{port}"
    url = AUTH_URL + "?" + urlencode({"client_id": cid, "redirect_uri": redirect, "response_type": "code",
                                      "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent"})
    got: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            got.update({k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and go back to the terminal.")

        def log_message(self, *a):
            pass

    print("Opening the Google consent page. If it does not open, paste this into a browser:\n" + url)
    webbrowser.open(url)
    HTTPServer(("127.0.0.1", port), Handler).handle_request()
    if "code" not in got:
        raise SystemExit(f"No authorization code received: {got}")
    r = requests.post(TOKEN_URL, data={"code": got["code"], "client_id": cid, "client_secret": secret,
                                       "redirect_uri": redirect, "grant_type": "authorization_code"}, timeout=30)
    r.raise_for_status()
    tok = r.json()
    if "refresh_token" not in tok:
        raise SystemExit("Google returned no refresh token. Remove the app's access at "
                         "myaccount.google.com/permissions and run this again.")
    print("\nAdd this as the GitHub secret YT_REFRESH_TOKEN (and to .env on this computer):\n")
    print(tok["refresh_token"])
