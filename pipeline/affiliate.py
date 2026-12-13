"""Affiliate links for YouTube descriptions and an Instagram "links in bio" line.

Configured in config/brand.yaml under `affiliate:`. A link is added only when its keywords
appear in the video's text (a hotel link on a stays video, a train link on a rail video),
plus any link marked `always: true`. Links with an empty url are skipped, so nothing changes
until you paste your own tracking links. A disclosure line is always added with the links
(required by ASCI in India and by YouTube/FTC rules).
"""
from __future__ import annotations

import re

from .settings import load_brand


def _cfg() -> dict:
    return load_brand().get("affiliate") or {}


def pick(text: str, limit: int | None = None) -> list[dict]:
    cfg = _cfg()
    limit = limit or int(cfg.get("max_links", 4))
    low = text.lower()
    chosen = []
    for link in cfg.get("links", []):
        if not (link.get("url") or "").strip():
            continue
        kws = [k.lower() for k in link.get("keywords", [])]
        if link.get("always") or any(re.search(rf"\b{re.escape(k)}", low) for k in kws):
            chosen.append(link)
    return chosen[:limit]


def youtube_block(text: str) -> str:
    """Block of links + disclosure for a YouTube description ('' if nothing matches)."""
    links = pick(text)
    if not links:
        return ""
    cfg = _cfg()
    lines = [cfg.get("heading", "Useful links")]
    lines += [f"{l['label']}: {l['url'].strip()}" for l in links]
    lines.append(cfg.get("disclosure", "Some links are affiliate links: I may earn a small commission at no extra cost to you."))
    return "\n".join(lines)


def instagram_line() -> str:
    """Instagram captions can't hold clickable links, so point to the bio link page."""
    return (_cfg().get("instagram_line") or "").strip()


def add_to_description(desc: str, text: str) -> str:
    block = youtube_block(text)
    if not block or block.splitlines()[1] in desc:
        return desc
    # put links high in the description (above credits/hashtags), right after the first paragraph
    head, sep, tail = desc.partition("\n\n")
    return f"{head}\n\n{block}{sep}{tail}" if sep else f"{desc}\n\n{block}"
