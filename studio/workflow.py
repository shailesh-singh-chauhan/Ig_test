from __future__ import annotations
from .models import TaskDefinition

# AI/provider-backed stages are explicitly marked as external and potentially billable.
# Local editing, packaging and analytics bookkeeping can remain local adapters.
BASE_WORKFLOW: tuple[TaskDefinition, ...] = (
    TaskDefinition("brief", "strategy", "Turn the topic into a content brief.", requires_external_provider=True, may_incur_cost=True),
    TaskDefinition("research", "research", "Research destinations, logistics and source-backed facts.", ("brief",), True, True),
    TaskDefinition("fact_check", "fact_checker", "Verify claims and flag uncertainty.", ("research",), True, True),
    TaskDefinition("scripts", "scriptwriter", "Write Hindi and English scripts and platform hooks.", ("fact_check",), True, True),
    TaskDefinition("visual_plan", "visual_director", "Create a shot list and asset requirements.", ("scripts",), True, True),
    TaskDefinition("media_assets", "media_producer", "Source or generate approved visual assets.", ("visual_plan",), True, True),
    TaskDefinition("motion", "motion_designer", "Identify shots that benefit from animation and prepare motion jobs.", ("media_assets",), True, True),
    TaskDefinition("edit", "editor", "Assemble platform-specific edits, narration and captions.", ("scripts", "media_assets", "motion")),
    TaskDefinition("thumbnails", "thumbnail_designer", "Create covers and thumbnails for each target platform.", ("edit",), True, True),
    TaskDefinition("quality_review", "quality_reviewer", "Check factual, editorial, rights and technical quality.", ("edit", "thumbnails"), True, True),
    TaskDefinition("delivery_pack", "publisher_coordinator", "Prepare exports, captions and upload-ready metadata.", ("quality_review",)),
    TaskDefinition("analytics_plan", "analyst", "Define performance measures for the published content.", ("delivery_pack",), True, True),
)

def validate_workflow(tasks: tuple[TaskDefinition, ...] = BASE_WORKFLOW) -> None:
    ids = [task.id for task in tasks]
    if len(ids) != len(set(ids)):
        raise ValueError("Workflow task IDs must be unique")
    known = set(ids)
    for task in tasks:
        missing = set(task.depends_on) - known
        if missing:
            raise ValueError(f"Task {task.id} has unknown dependencies: {sorted(missing)}")
        if task.id in task.depends_on:
            raise ValueError(f"Task {task.id} cannot depend on itself")
    visited: set[str] = set()
    active: set[str] = set()
    by_id = {task.id: task for task in tasks}
    def visit(task_id: str) -> None:
        if task_id in active:
            raise ValueError(f"Workflow dependency cycle detected at {task_id}")
        if task_id in visited:
            return
        active.add(task_id)
        for dep in by_id[task_id].depends_on:
            visit(dep)
        active.remove(task_id)
        visited.add(task_id)
    for task_id in ids:
        visit(task_id)
