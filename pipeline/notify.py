"""Alerts to your phone: Telegram if configured, plus the GitHub Actions run summary.

GitHub already emails you when a scheduled workflow fails. Telegram adds instant pings for
"new videos waiting for approval", "published", "nothing approved for tomorrow" and failures.

Telegram setup (2 minutes, free):
  1. In Telegram, message @BotFather -> /newbot -> copy the bot token.
  2. Send any message to your new bot, then open
     https://api.telegram.org/bot<TOKEN>/getUpdates and copy "chat":{"id": ...}.
  3. GitHub secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
"""
from __future__ import annotations

import os

import requests

from .settings import env


def run_url() -> str:
    server, repo, run = (os.getenv(k, "") for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
    return f"{server}/{repo}/actions/runs/{run}" if server and repo and run else ""


def repo_url(path: str = "") -> str:
    server, repo = os.getenv("GITHUB_SERVER_URL", ""), os.getenv("GITHUB_REPOSITORY", "")
    if not (server and repo):
        return ""
    return f"{server}/{repo}/{path}".rstrip("/")


def send(text: str) -> bool:
    """Send a message. Never raises: an alert failing must not break publishing."""
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        try:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(text + "\n\n")
        except OSError:
            pass
    token, chat = env("TELEGRAM_BOT_TOKEN"), env("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print(f"[notify] {text}")
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": "true"},
                          timeout=20)
        ok = r.status_code < 400
        if not ok:
            print(f"[notify] Telegram error {r.status_code}: {r.text[:200]}")
        return ok
    except Exception as e:  # noqa: BLE001
        print(f"[notify] Telegram failed: {e}")
        return False
