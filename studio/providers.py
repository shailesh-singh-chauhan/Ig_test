"""Zero-cost local model adapter using Ollama's localhost HTTP API.

No API key or cloud account is required. Ollama must be installed and running locally.
The adapter never falls back to a paid provider.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .agents import AgentContext, AgentResult

DEFAULT_URL = "http://127.0.0.1:11434/api/chat"


class LocalModelUnavailable(RuntimeError):
    """Ollama is not running or the requested local model is unavailable."""


class OllamaAgent:
    def __init__(self, role: str, *, model: str | None = None, endpoint: str | None = None,
                 timeout: int = 180) -> None:
        self.role = role
        self.model = model or os.getenv("STUDIO_LOCAL_MODEL", "qwen2.5:7b")
        self.endpoint = endpoint or os.getenv("OLLAMA_CHAT_URL", DEFAULT_URL)
        self.timeout = timeout

    def estimate_cost_usd(self, context: AgentContext) -> float:
        return 0.0

    def run(self, context: AgentContext) -> AgentResult:
        system = (
            "You are the " + self.role + " specialist in Chalain Ghoomne AI Studio. "
            "Return one valid JSON object only. Do not wrap it in markdown. "
            "Never invent facts, prices, schedules, opening hours, permits or source URLs. "
            "Mark unknown information as unresolved and distinguish hypotheses from verified facts. "
            "The channel publishes useful travel content in Hindi and English for Indian travellers."
        )
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps({
                    "topic": context.run.topic,
                    "language": context.run.language,
                    "platforms": context.run.platforms,
                    "task": context.task.id,
                    "task_description": context.task.description,
                    "dependency_outputs": context.dependency_outputs,
                    "required_output": {
                        "summary": "string",
                        "content": "object",
                        "claims": "array; include only claims supported by supplied evidence",
                        "sources": "array; each source must be a real URL supplied in the input, otherwise leave empty",
                        "unresolved": "array",
                        "next_actions": "array"
                    }
                }, ensure_ascii=False)}
            ],
            "options": {"temperature": 0.35}
        }
        request = Request(self.endpoint, data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise LocalModelUnavailable(
                f"Local Ollama model unavailable at {self.endpoint}. Start Ollama and pull {self.model}. "
                f"No cloud or paid fallback was attempted. Details: {exc}"
            ) from exc
        try:
            output = json.loads(data["message"]["content"])
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Ollama returned an invalid JSON response") from exc
        if not isinstance(output, dict):
            raise RuntimeError("Ollama response must be a JSON object")
        output["provider"] = "ollama-local"
        output["model"] = self.model
        output["cost_usd"] = 0.0
        return AgentResult(output=output, cost_usd=0.0)
