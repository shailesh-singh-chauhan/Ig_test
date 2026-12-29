from __future__ import annotations

import argparse

from .orchestrator import Orchestrator


def main() -> int:
    parser = argparse.ArgumentParser(prog="studio", description="Chalain Ghoomne AI Studio")
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="create a production workflow manifest")
    plan.add_argument("--topic", required=True)
    plan.add_argument("--language", default="Hindi + English")
    plan.add_argument("--platform", action="append", dest="platforms")
    local = sub.add_parser("run-local", help="execute the zero-cost local-model workflow using Ollama")
    local.add_argument("--topic", required=True)
    local.add_argument("--language", default="Hindi + English")
    local.add_argument("--platform", action="append", dest="platforms")
    local.add_argument("--model", default=None, help="local Ollama model (default: STUDIO_LOCAL_MODEL or qwen2.5:7b)")
    local.add_argument("--endpoint", default=None, help="Ollama chat endpoint (default: localhost:11434)")
    args = parser.parse_args()
    orchestrator = Orchestrator()
    if args.command == "plan":
        workflow = orchestrator.plan(args.topic, args.platforms, args.language)
        path = orchestrator.save(workflow)
        print(f"Created workflow {workflow.run_id}")
        print(f"Tasks: {len(workflow.tasks)}")
        print(f"Manifest: {path}")
        print("Mode: planning only; no APIs, paid generation or publishing were invoked.")
        return 0
    if args.command == "run-local":
        from .builtin_agents import build_local_registry
        workflow = orchestrator.plan(args.topic, args.platforms, args.language)
        registry = build_local_registry(model=args.model, endpoint=args.endpoint)
        result = orchestrator.execute(workflow, registry)
        path = orchestrator.save(result)
        print(f"Workflow: {result.run_id}")
        print(f"Status: {result.status}")
        print(f"Manifest: {path}")
        for task in result.tasks:
            print(f"{task.definition.id}: {task.status.value}" + (f" — {task.error}" if task.error else ""))
        print("Provider: local Ollama only. Paid generation and public publishing remain disabled.")
        return 0 if result.status == "succeeded" else 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
