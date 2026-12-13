"""Thin wrapper around the Anthropic SDK with the brand system prompt."""
from __future__ import annotations

import anthropic

from .settings import CLAUDE_MODEL, load_brand

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    return _client


def brand_system_prompt() -> str:
    from .writer import system_prompt
    return system_prompt()


def model() -> str:
    return CLAUDE_MODEL
