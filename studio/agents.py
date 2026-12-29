"""Provider-neutral contracts and registry for specialist agents."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Protocol
from .models import TaskDefinition, WorkflowRun

@dataclass(frozen=True)
class AgentContext:
    run: WorkflowRun
    task: TaskDefinition
    dependency_outputs: dict[str, dict[str, Any]]
    attempt: int
    idempotency_key: str

@dataclass
class AgentResult:
    output: dict[str, Any] = field(default_factory=dict)
    success: bool = True
    error: str | None = None
    cost_usd: float = 0.0
    def validate(self) -> None:
        if not isinstance(self.output, dict):
            raise TypeError("Agent output must be a JSON-compatible object")
        if self.cost_usd < 0:
            raise ValueError("Agent cost cannot be negative")
        if not self.success and not self.error:
            self.error = "Agent reported an unsuccessful result"

class RetryableAgentError(RuntimeError):
    """An error known to be safe to retry (e.g. a rejected transient request)."""

class AgentHandler(Protocol):
    def run(self, context: AgentContext) -> AgentResult: ...

class AgentRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, AgentHandler] = {}
    def register(self, name: str, handler: AgentHandler) -> None:
        if not name or name in self._handlers:
            raise ValueError(f"Agent already registered or invalid name: {name}")
        if not callable(getattr(handler, "run", None)):
            raise TypeError("Agent handler must implement run(context)")
        self._handlers[name] = handler
    def get(self, name: str) -> AgentHandler | None:
        return self._handlers.get(name)
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._handlers))
