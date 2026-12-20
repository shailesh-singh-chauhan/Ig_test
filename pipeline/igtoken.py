"""Instagram access token: a one-time setup that yields a token that does not expire,
plus a weekly health check.

Why: a long-lived *user* token dies after ~60 days and publishing silently stops. A *Page*
token obtained from a long-lived user token has no expiry date, and the Instagram Graph API
accepts it for publishing and insights. So we set that up once and only check it afterwards.

Setup (personal computer, once):
  1. Graph API Explorer -> your app -> permissions instagram_basic, instagram_content_publish,
     instagram_manage_insights, pages_show_list, pages_read_engagement -> Generate Access Token.
  2. In .env: IG_APP_ID, IG_APP_SECRET (App settings -> Basic) and IG_SHORT_TOKEN (that token).
  3. python run.py ig-token-setup  -> prints IG_USER_ID and IG_ACCESS_TOKEN for GitHub secrets.
     Then delete IG_SHORT_TOKEN / IG_APP_SECRET from .env if you like; Actions never needs them.
"""
from __future__ import annotations

import time

import requests

from .settings import cfg, env

GRAPH = "https://graph.facebook.com"


def _ver() -> str:
    return env("GRAPH_API_VERSION", cfg("services.graph_api_version", "v21.0"))


def _get(path: str, **params) -> dict:
    r = requests.get(f"{GRAPH}/{_ver()}/{path}", params=params, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Graph API error {r.status_code}: {r.text[:400]}")
    return r.json()


def setup() -> None:
    app_id = env("IG_APP_ID", required=True)
    app_secret = env("IG_APP_SECRET", required=True)
    short = env("IG_SHORT_TOKEN", required=True)
    long_user = _get("oauth/access_token", grant_type="fb_exchange_token", client_id=app_id,
                     client_secret=app_secret, fb_exchange_token=short)["access_token"]
    pages = _get("me/accounts", fields="name,access_token,instagram_business_account{id,username}",
                 access_token=long_user).get("data", [])
    linked = [p for p in pages if p.get("instagram_business_account")]
    if not linked:
        raise SystemExit("No Facebook Page with a linked Instagram Creator/Business account was found.\n"
                         "Link them in Instagram -> Settings -> Accounts Centre, and grant pages_show_list.")
    for p in linked:
        ig = p["instagram_business_account"]
        info = describe(p["access_token"], app_token=f"{app_id}|{app_secret}")
        print(f"\nPage: {p['name']}  ->  Instagram @{ig.get('username', '?')}")
        print(f"  token expires: {info['expires']}")
        print("\nAdd these as GitHub secrets (and to .env on this computer):\n")
        print(f"IG_USER_ID={ig['id']}")
        print(f"IG_ACCESS_TOKEN={p['access_token']}\n")


def describe(token: str, app_token: str | None = None) -> dict:
    d = _get("debug_token", input_token=token, access_token=app_token or token).get("data", {})
    exp = int(d.get("expires_at") or 0)
    data_exp = int(d.get("data_access_expires_at") or 0)
    now = time.time()
    return {
        "valid": bool(d.get("is_valid")),
        "type": d.get("type", ""),
        "expires_at": exp,
        "expires": "never" if exp == 0 else time.strftime("%Y-%m-%d", time.gmtime(exp)),
        "days_left": None if exp == 0 else round((exp - now) / 86400, 1),
        "data_access_days_left": None if data_exp == 0 else round((data_exp - now) / 86400, 1),
        "scopes": d.get("scopes", []),
        "error": (d.get("error") or {}).get("message", ""),
    }


def check(warn_days: int = 10) -> list[str]:
    """Problems with the configured token (empty list = healthy)."""
    token = env("IG_ACCESS_TOKEN", required=True)
    try:
        info = describe(token)
    except Exception as e:  # noqa: BLE001
        return [f"Instagram token check failed: {e}"]
    problems = []
    if not info["valid"]:
        problems.append(f"Instagram token is INVALID ({info['error'] or 'expired or revoked'}). "
                        "Run `python run.py ig-token-setup` on a personal computer and update the IG_ACCESS_TOKEN secret.")
    elif info["days_left"] is not None and info["days_left"] < warn_days:
        problems.append(f"Instagram token expires in {info['days_left']} days ({info['expires']}). "
                        "Run `python run.py ig-token-setup` to switch to a Page token that does not expire.")
    if info["data_access_days_left"] is not None and info["data_access_days_left"] < warn_days:
        problems.append(f"Instagram data access expires in {info['data_access_days_left']} days: "
                        "open the Graph API Explorer once and re-grant the app's permissions.")
    # The Page permissions matter too: without them Meta refuses the Page token with
    # "must be granted before impersonating a user's page" and publishing stops.
    needed = {"instagram_content_publish", "instagram_basic", "pages_show_list", "pages_read_engagement"}
    missing = needed - set(info["scopes"])
    if info["valid"] and info["scopes"] and missing:
        problems.append(f"Instagram token is missing permissions: {', '.join(sorted(missing))}. In Graph API "
                        "Explorer re-grant them, then run `python run.py ig-token-setup` and update IG_ACCESS_TOKEN.")
    print(f"Instagram token: valid={info['valid']} type={info['type']} expires={info['expires']}")
    return problems
