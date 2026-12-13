"""Central config: paths, env vars, brand.yaml."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
CONTENT_DIR = ROOT / "content"
POSTS_DIR = CONTENT_DIR / "posts"
PLANS_DIR = CONTENT_DIR / "plans"
TRENDS_DIR = CONTENT_DIR / "trends"
ANALYTICS_DIR = CONTENT_DIR / "analytics"
TEMPLATES_DIR = ROOT / "templates"
QUEUE_CSV = CONTENT_DIR / "queue.csv"
SHORTS_DIR = CONTENT_DIR / "shorts"
SHORTS_QUEUE = SHORTS_DIR / "queue.csv"
VIDEOS_DIR = CONTENT_DIR / "videos"
LONG_QUEUE = VIDEOS_DIR / "long_queue.csv"

for d in (POSTS_DIR, PLANS_DIR, TRENDS_DIR, ANALYTICS_DIR, SHORTS_DIR, VIDEOS_DIR):
    d.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")


def env(name: str, default: str | None = None, required: bool = False) -> str:
    val = os.getenv(name, default)
    if required and not val:
        raise SystemExit(f"Missing required environment variable: {name} (see .env.example)")
    return val or ""


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, "true" if default else "false").strip().lower() in ("1", "true", "yes")


def load_brand() -> dict:
    with open(CONFIG_DIR / "brand.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def cfg(path: str, default=None):
    """Nested setting from brand.yaml, e.g. cfg("region.youtube_region", "IN"). Missing -> default.
    Dict defaults are merged with what the file has, so a partial override keeps the rest."""
    node = load_brand()
    for k in path.split("."):
        if not isinstance(node, dict) or k not in node or node[k] is None:
            return default
        node = node[k]
    if isinstance(default, dict) and isinstance(node, dict):
        return _merge(default, node)
    return node


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(out.get(k), dict) and isinstance(v, dict) else v
    return out


CLAUDE_MODEL = env("CLAUDE_MODEL", "claude-opus-5-5")
