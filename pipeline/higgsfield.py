"""Optional Higgsfield API fallback for missing travel media.

This is the server-side API (separate billing from the Higgsfield web subscription/MCP).
It is disabled unless HIGGSFIELD_ENABLED=true and both API credentials are present.
Every request is estimated before submission and rejected above HIGGSFIELD_MAX_USD_PER_ASSET.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import requests

from .settings import ROOT, env

API = "https://api.higgsfield.ai"
GENERATED = ROOT / "media" / "generated"
VIDEO_CACHE = ROOT / "media" / "cache" / "higgsfield"
IMAGE_ENDPOINT = "meta/muse-image-2.0/text-to-image"
VIDEO_ENDPOINT = "kling-video/v4.5-preview/image-to-video"


class HiggsfieldUnavailable(RuntimeError):
    pass


def enabled() -> bool:
    return str(env("HIGGSFIELD_ENABLED") or "").strip().lower() in {"1", "true", "yes", "on"}


def configured() -> bool:
    return bool(enabled() and env("HF_API_KEY_ID") and env("HF_API_KEY_SECRET"))


def _headers(idempotency_key: str | None = None) -> dict:
    kid, secret = env("HF_API_KEY_ID"), env("HF_API_KEY_SECRET")
    if not kid or not secret:
        raise HiggsfieldUnavailable("HF_API_KEY_ID / HF_API_KEY_SECRET are not configured")
    h = {"Authorization": f"Key {kid}:{secret}", "Content-Type": "application/json"}
    if idempotency_key:
        h["Idempotency-Key"] = idempotency_key
    return h


def _usage_path() -> Path:
    # GitHub keeps one workspace across the workflow's separate Python steps.
    run_id = str(env("GITHUB_RUN_ID") or "local").replace("/", "_")
    return VIDEO_CACHE / ("usage_" + run_id + ".json")


def _usage() -> dict:
    path = _usage_path()
    if not path.exists():
        return {"generations": 0, "spend_usd": 0.0}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"generations": int(data.get("generations", 0)),
                "spend_usd": float(data.get("spend_usd", 0.0))}
    except Exception:
        raise HiggsfieldUnavailable("Could not read Higgsfield spend ledger; refusing to generate")


def _save_usage(data: dict) -> None:
    path = _usage_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\\n", encoding="utf-8")


def _estimate(endpoint: str, payload: dict) -> float:
    r = requests.post(f"{API}/estimate/{endpoint}", json=payload, headers=_headers(), timeout=30)
    r.raise_for_status()
    data = r.json()
    value = data.get("usd")
    if value is None:
        raise HiggsfieldUnavailable("Higgsfield estimate response did not include USD cost; refusing to spend")
    cost = float(value)
    cap = float(env("HIGGSFIELD_MAX_USD_PER_ASSET") or "1.25")
    run_cap = float(env("HIGGSFIELD_MAX_USD_PER_RUN") or "3.00")
    max_jobs = int(env("HIGGSFIELD_MAX_GENERATIONS_PER_RUN") or "4")
    if cost > cap:
        raise HiggsfieldUnavailable("Estimated cost {:.3f} exceeds per-asset cap {:.2f}".format(cost, cap))
    usage = _usage()
    if usage["generations"] >= max_jobs:
        raise HiggsfieldUnavailable("Per-run generation limit reached ({})".format(max_jobs))
    if usage["spend_usd"] + cost > run_cap:
        raise HiggsfieldUnavailable("Estimated run spend {:.2f} exceeds run cap {:.2f}".format(usage["spend_usd"] + cost, run_cap))
    return cost


def _submit(endpoint: str, payload: dict) -> dict:
    cost = _estimate(endpoint, payload)
    idem = str(uuid.uuid5(uuid.NAMESPACE_URL, endpoint + json.dumps(payload, sort_keys=True)))
    r = requests.post(f"{API}/{endpoint}", json=payload,
                      headers=_headers(idem), timeout=45)
    r.raise_for_status()
    data = r.json()
    if not data.get("request_id") or not data.get("status_url"):
        raise HiggsfieldUnavailable("Higgsfield did not return a request handle")
    usage = _usage()
    usage["generations"] += 1
    usage["spend_usd"] += cost
    _save_usage(usage)
    print("  Higgsfield request accepted; estimated {:.3f} (workflow total {:.3f})".format(cost, usage["spend_usd"]))
    return data


def _wait(handle: dict, timeout: int = 300) -> dict:
    status_url = handle["status_url"]
    parsed = urlparse(status_url)
    if parsed.scheme != "https" or parsed.netloc != "api.higgsfield.ai":
        raise HiggsfieldUnavailable("Unexpected Higgsfield status URL")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = requests.get(status_url, headers=_headers(), timeout=30)
        r.raise_for_status()
        data = r.json()
        status = str(data.get("status", "")).lower()
        if status == "completed":
            return data
        if status in {"failed", "nsfw", "canceled", "cancelled"}:
            raise HiggsfieldUnavailable(f"Higgsfield generation {status}: {str(data.get('error') or data.get('message') or '')[:240]}")
        time.sleep(5)
    raise HiggsfieldUnavailable(f"Higgsfield request timed out: {handle.get('request_id')}")


def _download(url: str, dest: Path) -> Path:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise HiggsfieldUnavailable("Generated media URL must use HTTPS")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = 0
        with tmp.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                if not chunk:
                    continue
                total += len(chunk)
                if total > 120 * 1024 * 1024:
                    raise HiggsfieldUnavailable("Generated media exceeded 120 MB limit")
                f.write(chunk)
    tmp.replace(dest)
    return dest


def _key(prompt: str, aspect: str, kind: str) -> str:
    return hashlib.sha256(f"{kind}|{aspect}|{prompt}".encode("utf-8")).hexdigest()[:16]


def generate_image(prompt: str, aspect: str = "4:5") -> tuple[Path, str]:
    """Generate a clearly labelled editorial illustration; return local file and source URL."""
    if not configured():
        raise HiggsfieldUnavailable("Higgsfield fallback is disabled or not configured")
    ratios = {"4:5": "4:5", "9:16": "9:16", "16:9": "16:9", "1:1": "1:1"}
    ratio = ratios.get(aspect, "4:5")
    full_prompt = (
        f"{prompt.strip()}. Create a clearly stylised editorial travel illustration, "
        "not a documentary photograph and not a factual depiction of a specific landmark. "
        "No text, labels, watermarks or logos. Premium travel magazine art direction."
    )
    dest = GENERATED / f"hf_ai_{_key(full_prompt, ratio, 'image')}.jpg"
    url_file = VIDEO_CACHE / (dest.stem + ".url")
    if dest.exists() and dest.stat().st_size and url_file.exists():
        return dest, url_file.read_text(encoding="utf-8").strip()
    payload = {"prompt": full_prompt, "resolution": "2k", "aspect_ratio": ratio}
    handle = _submit(IMAGE_ENDPOINT, payload)
    result = _wait(handle)
    images = result.get("images") or []
    url = (images[0] or {}).get("url") if images else (result.get("image") or {}).get("url")
    if not url:
        raise HiggsfieldUnavailable("Higgsfield completed without an image URL")
    _download(url, dest)
    url_file.parent.mkdir(parents=True, exist_ok=True)
    url_file.write_text(url, encoding="utf-8")
    # Normalise to JPEG for the existing render pipeline.
    try:
        from PIL import Image
        tmp = dest.with_suffix(".normalised.jpg")
        Image.open(dest).convert("RGB").save(tmp, "JPEG", quality=90)
        tmp.replace(dest)
    except Exception:
        pass
    return dest, url


def generate_video_from_image(prompt: str, image_url: str, duration: int = 5) -> Path:
    """Animate a Higgsfield-generated image into a vertical video."""
    if not configured():
        raise HiggsfieldUnavailable("Higgsfield fallback is disabled or not configured")
    duration = max(3, min(int(duration), 10))
    payload = {
        "image_url": image_url,
        "prompt": prompt.strip() or "Subtle natural camera movement, gentle environmental motion, preserve the scene.",
        "duration": duration,
        "resolution": "1080p",
    }
    handle = _submit(VIDEO_ENDPOINT, payload)
    result = _wait(handle)
    video = result.get("video") or {}
    url = video.get("url") or result.get("video_url")
    if not url:
        raise HiggsfieldUnavailable("Higgsfield completed without a video URL")
    dest = VIDEO_CACHE / f"hf_ai_{_key(prompt, '9:16', 'video')}.mp4"
    return _download(url, dest)


def video_prompt(query: str) -> str:
    return (
        f"Animate this editorial travel illustration of {query}: gentle natural movement, "
        "slow cinematic push-in, subtle environmental motion, preserve the original composition."
    )


def cached_video_path(query: str) -> Path:
    return VIDEO_CACHE / f"hf_ai_{_key(video_prompt(query), '9:16', 'video')}.mp4"
