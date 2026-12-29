"""Generate schema-valid Story objects with a local Ollama model and hand them to the
existing storyteller/editor pipeline. No cloud API keys or paid image/video generation.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from pipeline.models import Story
from pipeline.settings import ROOT, load_brand
from pipeline.storyteller import story_dir, validate

DEFAULT_ENDPOINT = "http://127.0.0.1:11434/api/chat"


class LocalStoryError(RuntimeError):
    pass


def _slug(value: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", value.lower())).strip("-")[:40] or "travel-story"


def _prompt(topic: str, fmt: str, feedback: list[str] | None = None) -> str:
    brand = load_brand()
    minimum_beats, maximum_beats = (4, 10) if fmt == "short" else (8, 80)
    min_words, max_words = (60, 150) if fmt == "short" else (800, 1900)
    guide = f"""
Create a Pydantic Story JSON object for the existing Chalain Ghoomne render pipeline.
Topic: {topic}
Format: {fmt}
Brand: {brand.get('name')} ({brand.get('handle')})
Audience: {brand.get('audience')}
Voice: {brand.get('video_voice') or brand.get('voice')}
Narration must follow this voice. Stock visual queries and route stop names must be English.
The title, logline, narration, descriptions, captions, tags and hashtags must be useful and natural.
The first beat role must be hook and last beat role must be cta.
Short: {minimum_beats}-{maximum_beats} beats, {min_words}-{max_words} spoken words total, hook <=15 words.
Long: {minimum_beats}+ beats, {min_words}-{max_words} spoken words, promise in first 3 beats and at least 3 distinct chapter titles.
Every beat must have at least one visual. Prefer concrete licensed-stock queries; do not claim that stock footage depicts the exact location unless supported. Use route maps only when the narration names a genuine sequence of stops.
Do not invent current prices, schedules, opening hours, road conditions, permits or statistics. If the brief does not provide verified facts, use cautious general language and list what needs verification in fact_check_notes.
Never create realistic AI images of real places or people. Use ai_image_prompt only for abstract concepts/maps that cannot be filmed.
No fake source URLs. No claims of first-hand travel.
Do not use these clichés: hidden gem, paradise, breathtaking, bucket list, wanderlust, vibes.
Return only JSON conforming exactly to the supplied schema.
"""
    if feedback:
        guide += "\nYour previous draft failed these validation checks. Fix all of them:\n- " + "\n- ".join(feedback)
    return guide


def write_story(topic: str, fmt: str = "short", *, model: str | None = None,
                endpoint: str | None = None, attempts: int = 3) -> tuple[str, Story]:
    if fmt not in ("short", "long"):
        raise ValueError("format must be 'short' or 'long'")
    model = model or os.getenv("STUDIO_LOCAL_MODEL", "qwen2.5:7b")
    endpoint = endpoint or os.getenv("OLLAMA_CHAT_URL", DEFAULT_ENDPOINT)
    schema = Story.model_json_schema()
    problems: list[str] = []
    last_error = ""
    for attempt in range(1, attempts + 1):
        payload = {
            "model": model,
            "stream": False,
            "format": schema,
            "messages": [
                {"role": "system", "content": "You are a meticulous travel-video scriptwriter. Output only valid JSON. Never invent travel facts."},
                {"role": "user", "content": _prompt(topic, fmt, problems)}
            ],
            "options": {"temperature": 0.25}
        }
        req = Request(endpoint, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(req, timeout=300) as response:
                result = json.loads(response.read().decode("utf-8"))
            raw = json.loads(result["message"]["content"])
            story = Story.model_validate(raw)
            story.format = fmt
            story.slug = _slug(topic) + ("-long" if fmt == "long" else "")
            problems = validate(story)
            if not problems:
                sid = f"{date.today():%Y%m%d}-{story.slug}"
                target = story_dir(sid)
                if target.exists():
                    sid = f"{sid}-{uuid4().hex[:6]}"
                    target = story_dir(sid)
                target.mkdir(parents=True, exist_ok=False)
                path = target / "story.json"
                temporary = path.with_suffix(".json.tmp")
                temporary.write_text(story.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")
                os.replace(temporary, path)
                return sid, story
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            problems = [last_error]
    raise LocalStoryError("Could not create a valid Story after local retries: " + "; ".join(problems or [last_error]))


def render_preview(sid: str) -> int:
    """Render an offline silent preview with the existing editor; never enqueue or publish."""
    import subprocess
    import sys
    command = [sys.executable, str(ROOT / "run.py"), "story-render", sid, "--allow-silent", "--offline"]
    return subprocess.run(command, cwd=ROOT, check=False).returncode
