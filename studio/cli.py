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
    local.add_argument("--model", default=None)
    local.add_argument("--endpoint", default=None)
    story = sub.add_parser("write-story", help="write a schema-valid video script into the existing pipeline")
    story.add_argument("--topic", required=True)
    story.add_argument("--format", choices=("short", "long"), default="short")
    story.add_argument("--model", default=None)
    story.add_argument("--endpoint", default=None)
    preview = sub.add_parser("render-preview", help="render a silent offline MP4 preview; never publishes")
    preview.add_argument("--id", required=True)
    produce = sub.add_parser("produce", help="write a script and attempt a real local render; never auto-publishes")
    produce.add_argument("--topic", required=True)
    produce.add_argument("--format", choices=("short", "long"), default="short")
    produce.add_argument("--model", default=None)
    doctor = sub.add_parser("doctor", help="check local model, renderer and narration readiness")
    doctor.add_argument("--model", default=None)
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
    if args.command == "write-story":
        from .story_bridge import write_story
        sid, result = write_story(args.topic, args.format, model=args.model, endpoint=args.endpoint)
        print(f"Story created: {sid}")
        print(f"File: content/videos/{sid}/story.json")
        print(f"Format: {result.format}; beats: {len(result.beats)}")
        print(f"Thumbnail headline: {result.thumbnail_text or '(not supplied)'}")
        print("Review factual claims before rendering or publishing.")
        return 0
    if args.command == "render-preview":
        from .story_bridge import render_preview
        return render_preview(args.id)
    if args.command == "produce":
        import subprocess, sys
        from .story_bridge import write_story
        sid, result = write_story(args.topic, args.format, model=args.model)
        print(f"Story created: content/videos/{sid}/story.json")
        print("Starting existing media, narration, editing and thumbnail pipeline…")
        completed = subprocess.run([sys.executable, "run.py", "story-render", sid], check=False)
        print(f"Story ID: {sid}")
        print(f"Output folder: content/videos/{sid}/")
        if completed.returncode:
            print("Render did not complete. The script is preserved; check local TTS, stock/media sources and FFmpeg dependencies.")
        print("Nothing was published. Any eligible render enters the existing pending-review queue only.")
        return completed.returncode
    if args.command == "doctor":
        import json, os, shutil
        from urllib.request import urlopen
        from pipeline import local_tts
        model = args.model or os.getenv("STUDIO_LOCAL_MODEL", "qwen2.5:7b")
        endpoint = os.getenv("OLLAMA_TAGS_URL", "http://127.0.0.1:11434/api/tags")
        print("Chalain Ghoomne AI Studio — local readiness")
        try:
            with urlopen(endpoint, timeout=3) as response:
                tags = json.loads(response.read().decode("utf-8")).get("models", [])
            found = any(m.get("name", "").split(":")[0] == model.split(":")[0] for m in tags)
            print(f"Ollama service: reachable; requested model {model}: {'available' if found else 'not pulled'}")
        except Exception as exc:
            print(f"Ollama service: unavailable ({exc})")
        print(f"Local TTS: {'available' if local_tts.available() else 'not configured (silent preview still works)'}")
        print(f"FFmpeg executable: {shutil.which('ffmpeg') or 'not on PATH (imageio-ffmpeg may still be available)'}")
        print("Higgsfield: optional; no API key required for local script generation or silent previews")
        print("Publishing: unchanged; owner approval required")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
