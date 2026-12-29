"""Shared API writer for plans, carousels, video scripts, seasonal calendar and analytics.

Providers:
  openai  OpenAI Responses API (OPENAI_API_KEY; default GPT model configured in brand.yaml).
          Uses Structured Outputs and the built-in web_search tool for research.
  claude  Anthropic Messages API (ANTHROPIC_API_KEY; Opus 5.5 is the configured model).
  gemini  Google Gemini REST API (GEMINI_API_KEY; useful as an explicit fallback).

Select with WRITER / WRITER_PROVIDER or writer.provider in brand.yaml. "auto" prefers
OpenAI, then Claude, then Gemini, based on which API key is present.
"""
from __future__ import annotations

import json
import re
import time
from typing import TypeVar

import requests
from pydantic import BaseModel, ValidationError

from .settings import cfg, env, load_brand

T = TypeVar("T", bound=BaseModel)
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
OPENAI_URL = "https://api.openai.com/v1/responses"
DEFAULT_OPENAI_MODEL = "gpt-6.3-astra"
DEFAULT_GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
_last_call = 0.0


class WriterError(RuntimeError):
    pass


# ------------------------------------------------------------------ selection
def provider() -> str:
    p = (env("WRITER") or cfg("writer.provider", "openai") or "openai").strip().lower()
    if p in ("chatgpt", "gpt", "openai-api"):
        p = "openai"
    if p in ("claude-api", "anthropic"):
        p = "claude"
    if p == "auto":
        if env("OPENAI_API_KEY"):
            return "openai"
        if env("ANTHROPIC_API_KEY"):
            return "claude"
        return "gemini"
    if p not in ("openai", "gemini", "claude"):
        raise WriterError(f"unknown WRITER '{p}' (use openai, claude or gemini)")
    return p


def openai_model() -> str:
    return env("OPENAI_MODEL") or cfg("writer.openai_model", DEFAULT_OPENAI_MODEL)


def available() -> bool:
    try:
        p = provider()
        return bool({"openai": env("OPENAI_API_KEY"),
                     "claude": env("ANTHROPIC_API_KEY"),
                     "gemini": env("GEMINI_API_KEY")}[p])
    except WriterError:
        return False


def describe() -> str:
    p = provider()
    if p == "openai":
        return f"openai ({openai_model()})"
    if p == "claude":
        return f"claude ({env('CLAUDE_MODEL', 'claude-opus-5-5')})"
    return f"gemini ({gemini_models()[0]})"


def system_prompt() -> str:
    b = load_brand()
    pillars = "\n".join(f"- {p['key']}: {p['description']}" for p in b["pillars"])
    return f"""You write Instagram and YouTube content for {b['name']} ({b['handle']}).

Niche: {b['niche']}

Audience: {b['audience'].strip()}

Voice: {b['voice'].strip()}

Content pillars:
{pillars}

Hard rules:
- Specific beats generic. Real place names, real numbers (INR, km, hours, months), real trade-offs.
- If you are not sure a number is current, give a range and flag it in fact_check_notes.
- Never promise anything is "safe", "guaranteed" or "always open". Roads and permits change.
- No emojis in slide text. Emojis allowed sparingly (0-3) in captions.
- No banned words: hidden gem, paradise, breathtaking, bucket list, wanderlust, vibes.
"""


# ------------------------------------------------------------------ public API
def structured(user: str, schema: type[T], *, search: bool = False, max_searches: int = 5,
               max_tokens: int = 16000) -> T:
    """One object of `schema`, written from `user`. search=True lets the writer verify
    time-sensitive facts on the web first."""
    p = provider()
    if p == "openai":
        return _openai_structured(user, schema, search, max_searches, max_tokens)
    if p == "claude":
        return _claude_structured(user, schema, search, max_searches, max_tokens)
    return _gemini_structured(user, schema, search, max_searches, max_tokens)


def text(user: str, max_tokens: int = 4000) -> str:
    p = provider()
    if p == "openai":
        body = {"model": openai_model(), "instructions": system_prompt(),
                "input": user, "max_output_tokens": max_tokens}
        return _openai_output_text(_openai_call(body))
    if p == "claude":
        from .claude_client import client, model
        resp = client().messages.create(model=model(), max_tokens=max_tokens, system=system_prompt(),
                                        messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in resp.content if b.type == "text")
    body = {"systemInstruction": {"parts": [{"text": system_prompt()}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.7}}
    return _gemini_text(_gemini_call(body))


# ------------------------------------------------------------------ OpenAI Responses API
def _openai_call(body: dict, retries: int = 3) -> dict:
    key = env("OPENAI_API_KEY", required=True)
    last_error = ""
    for attempt in range(retries):
        try:
            response = requests.post(
                OPENAI_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=body,
                timeout=(15, 300),
            )
        except requests.RequestException as exc:
            raise WriterError(f"OpenAI network error: {exc}") from exc
        if response.status_code == 200:
            return response.json()
        last_error = f"{response.status_code} {response.text[:500]}"
        if response.status_code not in (429, 500, 502, 503, 504):
            raise WriterError(f"OpenAI error {last_error}")
        if "insufficient_quota" in response.text or "billing_hard_limit" in response.text:
            raise WriterError(f"OpenAI quota/billing limit: {last_error}")
        retry_after = response.headers.get("retry-after")
        try:
            delay = float(retry_after) if retry_after else 10 * (attempt + 1)
        except ValueError:
            delay = 10 * (attempt + 1)
        if attempt < retries - 1:
            time.sleep(min(max(delay, 1), 60))
    raise WriterError(f"OpenAI failed after {retries} attempts ({last_error})")


def _openai_output_text(response: dict) -> str:
    if response.get("status") not in (None, "completed"):
        details = response.get("incomplete_details") or response.get("error") or {}
        raise WriterError(f"OpenAI response status={response.get('status')}: {details}")
    if isinstance(response.get("output_text"), str) and response["output_text"].strip():
        return response["output_text"].strip()
    parts = []
    for item in response.get("output") or []:
        for part in item.get("content") or []:
            if part.get("type") == "refusal":
                raise WriterError(f"OpenAI declined: {part.get('refusal', '')[:300]}")
            if part.get("type") == "output_text" and part.get("text"):
                parts.append(part["text"])
    result = "".join(parts).strip()
    if not result:
        raise WriterError("OpenAI returned no output text")
    return result


def _openai_schema(schema: dict) -> tuple[dict, bool]:
    """Prepare a Pydantic schema for OpenAI Structured Outputs; map/dict schemas use non-strict mode."""
    base = _inline(schema)

    def remove_defaults(node):
        if isinstance(node, dict):
            return {k: remove_defaults(v) for k, v in node.items()
                    if k not in ("default", "examples")}
        if isinstance(node, list):
            return [remove_defaults(x) for x in node]
        return node

    cleaned = remove_defaults(base)

    def make_strict(node):
        if isinstance(node, dict):
            out = {k: make_strict(v) for k, v in node.items()}
            if out.get("type") == "object" or "properties" in out:
                props = out.get("properties")
                extra = out.get("additionalProperties")
                if extra not in (None, False):
                    raise ValueError("dynamic object-key mapping requires non-strict JSON schema mode")
                if props is None:
                    props = {}
                    out["properties"] = props
                out["required"] = list(props.keys())
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [make_strict(x) for x in node]
        return node

    try:
        return make_strict(cleaned), True
    except ValueError:
        return cleaned, False


def _openai_research(user: str, max_searches: int) -> str:
    """Best-effort web research before structured writing."""
    body = {
        "model": openai_model(),
        "instructions": system_prompt(),
        "input": (
            "Research the time-sensitive facts this task depends on (festival dates this year, "
            "road/pass/park opening dates, train or flight changes, entry fees and permits). "
            f"Use web search for no more than {max_searches} focused searches. Return short notes "
            "with the fact, date checked and source URL/site. Mark anything not confirmed as unverified.\n\n"
            "TASK:\n" + user
        ),
        "tools": [{"type": "web_search"}],
        "max_output_tokens": 3000,
    }
    try:
        return _openai_output_text(_openai_call(body))
    except Exception as exc:  # noqa: BLE001 - research is best-effort; facts are flagged instead
        print(f"  writer: OpenAI web research skipped ({str(exc)[:100]})")
        return ""


def _openai_structured(user, schema, search, max_searches, max_tokens):
    notes = _openai_research(user, max_searches) if search else ""
    prompt = user + (f"\n\nRESEARCH NOTES (prefer these over memory; flag anything unverified "
                     f"in fact_check_notes):\n{notes}" if notes else "")
    schema_doc, strict = _openai_schema(schema.model_json_schema())
    body = {
        "model": openai_model(),
        "instructions": system_prompt(),
        "input": prompt,
        "max_output_tokens": max_tokens,
        "text": {"format": {
            "type": "json_schema",
            "name": re.sub(r"[^a-zA-Z0-9_-]", "_", schema.__name__.lower())[:64],
            "strict": strict,
            "schema": schema_doc,
        }},
    }
    raw = _openai_output_text(_openai_call(body))
    for attempt in range(2):
        try:
            return schema.model_validate_json(_strip_fences(raw))
        except ValidationError as exc:
            if attempt:
                raise WriterError(
                    f"OpenAI output did not match {schema.__name__}: {str(exc)[:400]}"
                ) from exc
            body["input"] = (
                prompt + "\n\nYOUR PREVIOUS DRAFT:\n" + raw
                + "\n\nThat JSON failed validation. Fix these issues and return the complete corrected JSON only:\n"
                + str(exc)[:1500]
            )
            raw = _openai_output_text(_openai_call(body))


# ------------------------------------------------------------------ Claude
def _claude_structured(user, schema, search, max_searches, max_tokens):
    from .claude_client import client, model
    kw = {}
    if search:
        kw["tools"] = [{"type": "web_search_20260209", "name": "web_search", "max_uses": max_searches,
                        "user_location": {"type": "approximate", "country": cfg("region.youtube_region", "IN")}}]
    resp = client().messages.parse(model=model(), max_tokens=max_tokens, system=system_prompt(),
                                   messages=[{"role": "user", "content": user}], output_format=schema, **kw)
    if resp.stop_reason == "refusal":
        raise WriterError(f"Claude declined: {resp.stop_details}")
    return resp.parsed_output


# ------------------------------------------------------------------ Gemini
def gemini_models() -> list[str]:
    one = env("GEMINI_MODEL")
    models = cfg("writer.gemini_models", DEFAULT_GEMINI_MODELS)
    return [one, *[m for m in models if m != one]] if one else list(models)


def _gemini_call(body: dict, retries: int = 4) -> dict:
    global _last_call
    key = env("GEMINI_API_KEY", required=True)
    gap = float(cfg("writer.min_seconds_between_calls", 7))   # free tier: ~10 requests/minute
    last_err = ""
    for model in gemini_models():
        for attempt in range(retries):
            wait = gap - (time.time() - _last_call)
            if wait > 0:
                time.sleep(wait)
            _last_call = time.time()
            r = requests.post(GEMINI_URL.format(model=model), headers={"x-goog-api-key": key},
                              json=body, timeout=(15, 300))
            if r.status_code == 200:
                return r.json()
            last_err = f"{model}: {r.status_code} {r.text[:300]}"
            if r.status_code == 429 or r.status_code >= 500:
                m = re.search(r'"retryDelay":\s*"(\d+)', r.text)
                delay = int(m.group(1)) + 1 if m else 15 * (attempt + 1)
                if "PerDay" in r.text or "per day" in r.text.lower():
                    break                                   # daily quota gone: try the next model
                time.sleep(min(delay, 90))
                continue
            if r.status_code in (404, 403) and "model" in r.text.lower():
                break                                       # model not available: next model
            raise WriterError(f"Gemini error {last_err}")
    raise WriterError(f"Gemini failed on all models ({last_err})")


def _gemini_text(resp: dict) -> str:
    cands = resp.get("candidates") or []
    if not cands:
        raise WriterError(f"Gemini returned no answer: {json.dumps(resp.get('promptFeedback', {}))[:300]}")
    c = cands[0]
    parts = (c.get("content") or {}).get("parts") or []
    out = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not out:
        raise WriterError(f"Gemini stopped without text (finishReason={c.get('finishReason')})")
    return out


def _inline(schema: dict) -> dict:
    """Resolve $ref/$defs and drop keys Gemini's schema support doesn't need."""
    defs = schema.get("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].split("/")[-1]])
            # "title" is JSON Schema metadata on schema objects, but it is also
            # a legitimate field name inside a model's properties map (e.g. Slide.title).
            # Strip only metadata; never remove user-defined property names.
            is_schema_object = any(k in node for k in ("type", "properties", "items", "anyOf", "oneOf", "allOf", "enum"))
            return {
                k: walk(v) for k, v in node.items()
                if k != "$defs" and not (k == "title" and is_schema_object)
            }
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node
    return walk(schema)


def _research(user: str, max_searches: int) -> str:
    """Grounded call: verify the time-sensitive facts this task needs. Best effort."""
    body = {"systemInstruction": {"parts": [{"text": system_prompt()}]},
            "contents": [{"role": "user", "parts": [{"text":
                "Before writing, research the facts this task depends on that may have changed recently "
                "(festival dates this year, road/pass/park opening dates, train or flight changes, entry fees, "
                f"permits). Use Google Search, at most {max_searches} searches. Reply with short bullet notes: "
                "fact, date checked, source site. Say 'unverified' where you couldn't confirm.\n\nTASK:\n" + user}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {"maxOutputTokens": 3000, "temperature": 0.2}}
    try:
        return _gemini_text(_gemini_call(body, retries=2))
    except Exception as e:  # noqa: BLE001 - writing can go ahead; facts get flagged instead
        print(f"  writer: web research skipped ({str(e)[:80]})")
        return ""


def _gemini_structured(user, schema, search, max_searches, max_tokens):
    notes = _research(user, max_searches) if search else ""
    prompt = user + (f"\n\nRESEARCH NOTES (verified on the web just now; prefer these over memory, "
                     f"and flag anything marked unverified in fact_check_notes):\n{notes}" if notes else "")
    js = _inline(schema.model_json_schema())
    gen = {"maxOutputTokens": max_tokens, "temperature": 0.7, "responseMimeType": "application/json"}
    body = {"systemInstruction": {"parts": [{"text": system_prompt()}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {**gen, "responseJsonSchema": js}}
    try:
        raw = _gemini_text(_gemini_call(body))
    except WriterError as e:
        msg = str(e).lower()
        if "api key" in msg or not ("schema" in msg or "json" in msg or "invalid argument" in msg):
            raise
        # schema feature not accepted by this model: describe the schema in the prompt instead
        body["generationConfig"] = gen
        body["contents"][0]["parts"][0]["text"] = prompt + "\n\nReturn ONLY JSON matching this JSON Schema:\n" + json.dumps(js)
        raw = _gemini_text(_gemini_call(body))
    for attempt in range(2):
        try:
            return schema.model_validate_json(_strip_fences(raw))
        except ValidationError as e:
            if attempt:
                raise WriterError(f"Gemini output did not match {schema.__name__}: {str(e)[:400]}") from e
            body["contents"] += [{"role": "model", "parts": [{"text": raw}]},
                                 {"role": "user", "parts": [{"text": f"That JSON is invalid: {str(e)[:1500]}\nReturn the corrected JSON only."}]}]
            raw = _gemini_text(_gemini_call(body))
    raise AssertionError("unreachable")


def _strip_fences(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    return s
