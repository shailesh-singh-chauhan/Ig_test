from __future__ import annotations

import json
import re
from pathlib import Path
from uuid import uuid4

from .models import TaskRecord, WorkflowRun
from .policy import validate_request
from .workflow import BASE_WORKFLOW, validate_workflow

DEFAULT_PLATFORMS = ["Instagram Reels", "YouTube Shorts", "YouTube long-form", "Facebook Reels"]
DEFAULT_LANGUAGE = "Hindi + English"
RUNS_DIR = Path("studio/runs")


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:48] or "content"


class Orchestrator:
    """Builds and records production runs; provider execution is added via adapters."""

    def __init__(self, runs_dir: Path = RUNS_DIR):
        self.runs_dir = runs_dir
        validate_workflow()

    def plan(self, topic: str, platforms: list[str] | None = None,
             language: str = DEFAULT_LANGUAGE) -> WorkflowRun:
        targets = platforms or DEFAULT_PLATFORMS.copy()
        validate_request(topic, targets, language)
        run_id = f"{slugify(topic)}-{uuid4().hex[:8]}"
        run = WorkflowRun(
            run_id=run_id,
            topic=topic.strip(),
            language=language,
            platforms=targets,
            tasks=[TaskRecord(definition=definition) for definition in BASE_WORKFLOW],
        )
        return run

    def save(self, run: WorkflowRun) -> Path:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        path = self.runs_dir / f"{run.run_id}.json"
        path.write_text(json.dumps(run.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path
