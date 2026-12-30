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
Every beat should have 1-4 useful visuals; do not pad the list. Each visual must have exactly one source field. Each Visual must use exactly ONE source field: media_id OR query OR ai_image_prompt OR route. Prefer query. A stock query must be 2-5 natural English words (example: 'Rajasthan stepwell aerial', never hyphenated slugs such as 'rajasthan-stepwell'). Use concrete English stock queries tied to the narration. Reusing a query is acceptable when the same location or subject is genuinely being discussed. Use specific visible subjects (stepwell, lake, fort, market, desert train), not vague words like 'travel' or 'booking'. If the topic names a region/state, keep every named place inside that region; do not substitute another city or state. Never invent a place name. Use route maps only when narration names a genuine sequence of stops.
Do not invent current prices, schedules, opening hours, road conditions, permits or statistics. If the brief does not provide verified facts, use cautious general language and list what needs verification in fact_check_notes.
Never create realistic AI images of real places or people. Use ai_image_prompt only for abstract concepts or clearly labelled route/locator maps, never a realistic cityscape, market, landmark or destination. Prefer real licensed photos from stock queries. Write natural, grammatical Hindi narration; do not transliterate English place names into incorrect Hindi words.
No fake source URLs. No claims of first-hand travel.
Do not use these clichés: hidden gem, paradise, breathtaking, bucket list, wanderlust, vibes.
Return only JSON conforming exactly to the supplied schema.
"""
    if feedback:
        guide += "\nYour previous draft failed these validation checks. Fix all of them:\n- " + "\n- ".join(feedback)
    return guide


def _normalize_visual_sources(story: Story) -> None:
    """Resolve multi-source model output deterministically before strict validation."""
    for beat in story.beats:
        for visual in beat.visuals:
            if visual.media_id:
                visual.query = visual.ai_image_prompt = visual.route = None
            elif visual.route:
                visual.query = visual.ai_image_prompt = None
            elif visual.query:
                visual.ai_image_prompt = visual.route = None
            elif visual.ai_image_prompt and not any(
                word in visual.ai_image_prompt.lower()
                for word in ("abstract", "concept", "map", "diagram", "infographic")
            ):
                visual.ai_image_prompt = None


def _visual_problems(story: Story) -> list[str]:
    problems = []
    for beat_no, beat in enumerate(story.beats, 1):
        if not 1 <= len(beat.visuals) <= 4:
            problems.append(f"beat {beat_no} needs 1-4 useful visuals")
        for visual_no, visual in enumerate(beat.visuals, 1):
            sources = [bool(visual.media_id), bool(visual.query), bool(visual.ai_image_prompt), bool(visual.route)]
            if sum(sources) != 1:
                problems.append(f"beat {beat_no} visual {visual_no} must use exactly one source field")
            if visual.query and not 2 <= len(visual.query.split()) <= 5:
                problems.append(f"beat {beat_no} visual {visual_no} query must be 2-5 words")
    return problems



def _normalize_short_hook(story: Story) -> None:
    """Keep a generated Short's opening hook within the renderer's 15-word limit.

    Preserve the complete narration: move the remainder into the next beat instead
    of deleting or silently truncating the model's writing.
    """
    if story.format != "short" or len(story.beats) < 2:
        return
    first = story.beats[0].narration.strip()
    words = first.split()
    if len(words) <= 15:
        return

    # Prefer a natural sentence boundary within the limit; otherwise split at 12
    # words to leave a concise hook and move the rest into beat two.
    sentence_end = None
    for i, token in enumerate(words[:15], 1):
        if token.endswith((".", "!", "?", "।")):
            sentence_end = i
            break
    cut = sentence_end if sentence_end is not None else 12
    hook = " ".join(words[:cut]).strip()
    remainder = " ".join(words[cut:]).strip()
    if remainder:
        story.beats[1].narration = (remainder + " " + story.beats[1].narration.strip()).strip()
    story.beats[0].narration = hook



def write_story(topic: str, fmt: str = "short", *, model: str | None = None,
                endpoint: str | None = None, attempts: int = 2) -> tuple[str, Story]:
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
            with urlopen(req, timeout=max(60, int(os.getenv("STUDIO_MODEL_TIMEOUT_SECONDS", "600")))) as response:
                result = json.loads(response.read().decode("utf-8"))
            raw = json.loads(result["message"]["content"])
            story = Story.model_validate(raw)
            story.format = fmt
            _normalize_visual_sources(story)
            _normalize_short_hook(story)
            story.slug = _slug(topic) + ("-long" if fmt == "long" else "")
            problems = validate(story) + _visual_problems(story)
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
