from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any


class TaskStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class TaskDefinition:
    id: str
    agent: str
    description: str
    depends_on: tuple[str, ...] = ()
    requires_external_provider: bool = False
    may_incur_cost: bool = False


@dataclass
class TaskRecord:
    definition: TaskDefinition
    status: TaskStatus = TaskStatus.PENDING
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.definition.id,
            "agent": self.definition.agent,
            "description": self.definition.description,
            "depends_on": list(self.definition.depends_on),
            "status": self.status.value,
            "output": self.output,
            "error": self.error,
        }


@dataclass
class WorkflowRun:
    run_id: str
    topic: str
    language: str
    platforms: list[str]
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    tasks: list[TaskRecord] = field(default_factory=list)
    status: str = "planned"

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "topic": self.topic,
            "language": self.language,
            "platforms": self.platforms,
            "created_at": self.created_at,
            "status": self.status,
            "tasks": [task.to_dict() for task in self.tasks],
        }
