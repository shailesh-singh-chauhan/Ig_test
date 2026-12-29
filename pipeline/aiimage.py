"""AI illustrations, only for things you can't photograph (maps, packing lists, concepts).

Uses Google Gemini first, then optional Higgsfield API if Gemini is unavailable. The brand style
from brand.yaml (media.ai_image.style) is appended to every prompt so the result is clearly an
illustration, never a fake photo of a real place. Anything that uses one gets an
"AI illustration" badge on the image and a disclosure line in the caption.
"""
from __future__ import annotations

import base64
import hashlib
import io
from pathlib import Path

import requests

from .settings import ROOT, env, load_brand

GENERATED = ROOT / "media" / "generated"
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class AINotConfigured(RuntimeError):
    pass


def configured() -> bool:
    return bool(env("GEMINI_API_KEY"))


def _cfg() -> dict:
    return load_brand().get("media", {}).get("ai_image", {})


def cache_path(prompt: str, aspect: str) -> Path:
    h = hashlib.sha1(f"{aspect}|{prompt}|{_cfg().get('style', '')}".encode()).hexdigest()[:12]
    return GENERATED / f"ai_{h}.jpg"


def generate(prompt: str, aspect: str = "4:5") -> Path:
    """Return a JPEG for this prompt (cached by prompt + aspect + style). aspect: '4:5' or '9:16'."""
    dest = cache_path(prompt, aspect)
    if dest.exists():
        return dest
    key = env("GEMINI_API_KEY")
    if not key:
        raise AINotConfigured("GEMINI_API_KEY is not set")
    cfg = _cfg()
    model = env("AI_IMAGE_MODEL") or cfg.get("model", "gemini-2.5-flash-image")
    full = f"{prompt.strip()}\n\nStyle: {cfg.get('style', 'flat illustration, not a photograph').strip()}"
    body = {
        "contents": [{"parts": [{"text": full}]}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}},
    }
    r = requests.post(API.format(model=model), json=body, headers={"x-goog-api-key": key}, timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(f"Gemini image failed {r.status_code}: {r.text[:300]}")
    for cand in r.json().get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            data = (part.get("inlineData") or part.get("inline_data") or {}).get("data")
            if data:
                from PIL import Image
                GENERATED.mkdir(parents=True, exist_ok=True)
                Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB").save(dest, "JPEG", quality=88)
                return dest
    raise RuntimeError("Gemini returned no image (prompt may have been refused)")


def try_generate(prompt: str | None, aspect: str) -> Path | None:
    """generate() that never fails the render: returns None if unset or on error."""
    if not prompt:
        return None
    try:
        return generate(prompt, aspect)
    except Exception as e:  # noqa: BLE001
        print(f"  Gemini image unavailable: {e}")
    # Higgsfield is an optional paid fallback; it estimates cost before every request.
    try:
        from . import higgsfield
        if higgsfield.configured():
            path, _url = higgsfield.generate_image(prompt, aspect)
            print(f"  Higgsfield illustration ready: {path.name}")
            return path
    except Exception as e:  # noqa: BLE001
        print(f"  Higgsfield image fallback skipped: {e}")
    return None
