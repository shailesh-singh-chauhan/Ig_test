from __future__ import annotations
import json
import os
import re
from pathlib import Path
from uuid import uuid4
from .agents import AgentRegistry
from .models import TaskRecord, WorkflowRun
from .policy import validate_request
from .runner import WorkflowRunner
from .workflow import BASE_WORKFLOW, validate_workflow

DEFAULT_PLATFORMS = ["Instagram Reels", "YouTube Shorts", "YouTube long-form", "Facebook Reels"]
DEFAULT_LANGUAGE = "Hindi + English"
RUNS_DIR = Path("studio/runs")

def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:48] or "content"

class Orchestrator:
    """Creates, executes and durably records provider-neutral production workflows."""
    def __init__(self, runs_dir: Path = RUNS_DIR):
        self.runs_dir = runs_dir
        validate_workflow()

    def plan(self, topic: str, platforms: list[str] | None = None,
             language: str = DEFAULT_LANGUAGE) -> WorkflowRun:
        targets = platforms or DEFAULT_PLATFORMS.copy()
        validate_request(topic, targets, language)
        run_id = f"{slugify(topic)}-{uuid4().hex[:8]}"
        return WorkflowRun(run_id=run_id, topic=topic.strip(), language=language,
                           platforms=targets,
                           tasks=[TaskRecord(definition=d) for d in BASE_WORKFLOW])

    def save(self, run: WorkflowRun) -> Path:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        path = self.runs_dir / f"{run.run_id}.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(run.to_dict(), ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
        os.replace(temporary, path)
        return path

    def execute(self, run: WorkflowRun, registry: AgentRegistry, *,
                max_attempts: int = 2, external_providers_enabled: bool = False,
                paid_generation_enabled: bool = False,
                approved_budget_usd: float | None = None) -> WorkflowRun:
        runner = WorkflowRunner(
            registry, max_attempts=max_attempts,
            external_providers_enabled=external_providers_enabled,
            paid_generation_enabled=paid_generation_enabled,
            approved_budget_usd=approved_budget_usd,
        )
        return runner.run(run, save=self.save)
