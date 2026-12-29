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
    args = parser.parse_args()
    if args.command == "plan":
        run = Orchestrator().plan(args.topic, args.platforms, args.language)
        path = Orchestrator().save(run)
        print(f"Created workflow {run.run_id}")
        print(f"Tasks: {len(run.tasks)}")
        print(f"Manifest: {path}")
        print("Mode: planning only; no external APIs, paid generation or publishing were invoked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
