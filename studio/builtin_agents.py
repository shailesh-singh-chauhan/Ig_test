"""Built-in local agent registry. All handlers use Ollama; no paid fallback exists."""
from __future__ import annotations

from .agents import AgentRegistry
from .providers import OllamaAgent

ROLES = (
    "strategy", "research", "fact_checker", "scriptwriter", "visual_director",
    "media_producer", "motion_designer", "editor", "thumbnail_designer",
    "quality_reviewer", "publisher_coordinator", "analyst",
)


def build_local_registry(*, model: str | None = None, endpoint: str | None = None) -> AgentRegistry:
    registry = AgentRegistry()
    for role in ROLES:
        registry.register(role, OllamaAgent(role, model=model, endpoint=endpoint))
    return registry
