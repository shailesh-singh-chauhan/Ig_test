"""Optional WhatsApp Cloud API notifications for newly rendered review items.

Uses an approved WhatsApp template only. Does not upload or publish Instagram content.
"""
from __future__ import annotations

import os
import re
from datetime import date

import requests

from . import schedule
from .review_manifest import load
from .settings import env, env_bool

GRAPH = "https://graph.facebook.com"


def configured() -> bool:
    return (env_bool("WHATSAPP_NOTIFICATIONS_ENABLED", False)
            and env_bool("WHATSAPP_RECIPIENT_OPTED_IN", False) and all((
        env("WHATSAPP_PHONE_NUMBER_ID"),
        env("WHATSAPP_ACCESS_TOKEN"),
        env("WHATSAPP_RECIPIENT"),
        env("WHATSAPP_TEMPLATE_NAME", "chalain_review_ready"),
        env("WHATSAPP_TEMPLATE_LANGUAGE", "en_US"),
    )))


def _review_url(kind: str, item_id: str) -> str:
    repo = os.getenv("GITHUB_REPOSITORY", "shailesh-singh-chauhan/Ig_test")
    if kind == "carousel":
        return f"https://github.com/{repo}/tree/main/content/posts/{item_id}"
    return f"https://github.com/{repo}/blob/main/content/drafts/instagram/{item_id}.md"


def _sheet_url() -> str:
    sid = env("SHEET_ID")
    return f"https://docs.google.com/spreadsheets/d/{sid}" if sid else (
        "https://github.com/shailesh-singh-chauhan/Ig_test/tree/main/content/drafts/instagram"
    )


def _slot(item: dict) -> str:
    try:
        d = date.fromisoformat(item["scheduled_for"])
        fmt = "carousel" if item["kind"] == "carousel" else "short"
        rec = schedule.recommendation(fmt, d)
        return f"{d.strftime('%d %b')} at {rec['time_ist']} ({rec['confidence']} confidence)"
    except (ValueError, KeyError, TypeError):
        return item.get("scheduled_for", "date not set")


def send_review_ready(items: list[dict] | None = None) -> bool:
    """Send a single aggregated review-ready template message for this render run."""
    items = items if items is not None else load()
    if not items:
        print("[whatsapp] no new carousel or Reel assets to notify")
        return False
    if not configured():
        print("[whatsapp] not configured; no WhatsApp message sent")
        return False

    labels = {"carousel": "Carousel", "reel": "Reel / Short"}
    count_carousel = sum(1 for x in items if x["kind"] == "carousel")
    count_reel = sum(1 for x in items if x["kind"] == "reel")
    summary = []
    slots = []
    for item in items[:8]:
        title = re.sub(r"\s+", " ", item.get("title", "")).strip()
        summary.append(f"{labels[item['kind']]}: {title} — {_review_url(item['kind'], item['id'])}")
        slots.append(f"{title[:48]}: {_slot(item)}")
    if len(items) > 8:
        summary.append(f"+ {len(items) - 8} more item(s); see the approval queue.")
    count_text = []
    if count_reel:
        count_text.append(f"{count_reel} Reel/Short(s)")
    if count_carousel:
        count_text.append(f"{count_carousel} carousel(s)")
    p1 = " and ".join(count_text) + " ready for review"
    p2 = "\n".join(summary)[:950]
    p3 = "\n".join(slots)[:950]
    p4 = _sheet_url()

    version = env("WHATSAPP_GRAPH_API_VERSION", "v27.0")
    phone_id = env("WHATSAPP_PHONE_NUMBER_ID")
    token = env("WHATSAPP_ACCESS_TOKEN")
    recipient = re.sub(r"\D", "", env("WHATSAPP_RECIPIENT"))
    template_name = env("WHATSAPP_TEMPLATE_NAME", "chalain_review_ready")
    language = env("WHATSAPP_TEMPLATE_LANGUAGE", "en_US")
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language},
            "components": [{
                "type": "body",
                "parameters": [
                    {"type": "text", "text": p1},
                    {"type": "text", "text": p2},
                    {"type": "text", "text": p3},
                    {"type": "text", "text": p4},
                ],
            }],
        },
    }
    try:
        response = requests.post(
            f"{GRAPH}/{version}/{phone_id}/messages",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
        if response.status_code >= 400:
            try:
                detail = response.json().get("error", {})
                # Do not echo request headers, tokens or recipient details into workflow logs.
                message = str(detail.get("message") or response.text[:240])
                code = detail.get("code", response.status_code)
            except ValueError:
                message, code = response.text[:240], response.status_code
            print(f"[whatsapp] send failed ({code}): {message}")
            return False
        try:
            data = response.json()
        except ValueError:
            print("[whatsapp] Meta accepted an HTTP response but returned non-JSON content")
            return False
        msg_id = (data.get("messages") or [{}])[0].get("id", "")
        print(f"[whatsapp] review-ready notification accepted by Meta ({msg_id or 'message id unavailable'})")
        return True
    except requests.RequestException as exc:
        print(f"[whatsapp] network error: {exc.__class__.__name__}")
        return False

def send_test_message() -> bool:
    """Send one clearly labelled test notification using the configured approved template."""
    if not configured():
        print("[whatsapp] test blocked: configuration or explicit opt-in is missing")
        return False

    version = env("WHATSAPP_GRAPH_API_VERSION", "v27.0")
    phone_id = env("WHATSAPP_PHONE_NUMBER_ID")
    token = env("WHATSAPP_ACCESS_TOKEN")
    recipient = re.sub(r"\\D", "", env("WHATSAPP_RECIPIENT"))
    template_name = env("WHATSAPP_TEMPLATE_NAME", "chalain_review_ready")
    language = env("WHATSAPP_TEMPLATE_LANGUAGE", "en_US")
    template = {
        "name": template_name,
        "language": {"code": language},
    }
    # Meta's sample hello_world template has no variables or components.
    # Custom Chalain Ghoomne review templates use the four placeholders documented above.
    if template_name != "hello_world":
        template["components"] = [{
            "type": "body",
            "parameters": [
                {"type": "text", "text": "TEST: WhatsApp review alerts are connected"},
                {"type": "text", "text": "This is a test message from Chalain Ghoomne. No Reel or carousel was published."},
                {"type": "text", "text": "Connectivity test only; no posting time is planned."},
                {"type": "text", "text": _sheet_url()},
            ],
        }]
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "template",
        "template": template,
    }
    try:
        response = requests.post(
            f"{GRAPH}/{version}/{phone_id}/messages",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
        if response.status_code >= 400:
            try:
                detail = response.json().get("error", {})
                message = str(detail.get("message") or response.text[:240])
                code = detail.get("code", response.status_code)
            except ValueError:
                message, code = response.text[:240], response.status_code
            print(f"[whatsapp] test send failed ({code}): {message}")
            return False
        try:
            data = response.json()
        except ValueError:
            print("[whatsapp] test send failed: Meta returned a non-JSON response")
            return False
        msg_id = (data.get("messages") or [{}])[0].get("id", "")
        print(f"[whatsapp] test notification accepted by Meta ({msg_id or 'message id unavailable'})")
        return True
    except requests.RequestException as exc:
        print(f"[whatsapp] test network error: {exc.__class__.__name__}")
        return False

