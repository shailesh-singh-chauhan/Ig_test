"""Studio: a small HTTP service so n8n can run the pipeline (run.py) inside Docker.

  GET  /health                      -> {"ok": true}
  POST /jobs   {"command": "story-render", "args": ["all"]}   -> {"id": "...", "status": "queued"}
  GET  /jobs/<id>                   -> {"status": "queued|running|done|failed", "exit_code", "output"}
  GET  /jobs                        -> the last 50 jobs (newest first)
  GET  /files/<path>                -> a file under content/ or media/library/ (videos, slides, captions)

Jobs run one at a time (rendering is heavy on a laptop CPU), in the order they arrive.
Every request must carry the header  X-Studio-Token: <STUDIO_TOKEN from .env>.
Only the commands in ALLOWED can run; "git-sync" pulls, commits new content and pushes.
Standard library only: nothing extra to install.
"""
from __future__ import annotations

import json
import mimetypes
import os
import queue
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = os.getenv("STUDIO_TOKEN", "")
PORT = int(os.getenv("STUDIO_PORT", "8765"))
MAX_OUTPUT = 20_000          # characters of output kept per job
SERVE_DIRS = ("content", "media/library")

# run.py commands n8n may call (no shell, arguments are passed as a list)
ALLOWED = {
    # planning + writing (API mode)
    "trends", "context", "plan", "generate", "week", "stories", "writer-check",
    "seasons-due", "seasons-refresh",
    # media
    "media-ingest", "media-pending", "media-list",
    # rendering + queues
    "enqueue", "render", "validate", "story-validate", "story-plan", "story-render", "story-demo",
    "demo", "short-render", "short-demo",
    "review", "approve", "reject", "short-review", "short-approve", "long-review", "long-approve",
    # publishing + insights
    "publish", "short-publish", "long-publish", "analytics", "ig-token-check", "status", "notify",
    # studio's own
    "git-sync",
}
GIT_PATHS = ["content", "media/library", "config/seasons.json", "config/geocache.json"]

JOBS: dict[str, dict] = {}
ORDER: list[str] = []
WORK: "queue.Queue[str]" = queue.Queue()
LOCK = threading.Lock()


def _run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr)


def git_sync() -> tuple[int, str]:
    """Pull, commit new content, push. Safe to call when nothing changed."""
    log = []
    for cmd in (["git", "pull", "--rebase", "--autostash"],
                ["git", "add", "--", *[p for p in GIT_PATHS if (ROOT / p).exists()]]):
        code, out = _run(cmd)
        log.append(f"$ {' '.join(cmd)}\n{out}")
        if code:
            return code, "\n".join(log)
    if _run(["git", "diff", "--cached", "--quiet"])[0] == 0:
        log.append("nothing new to commit")
        return 0, "\n".join(log)
    for cmd in (["git", "commit", "-m", f"studio: content {time.strftime('%Y-%m-%d %H:%M')}"],
                ["git", "push"]):
        code, out = _run(cmd)
        log.append(f"$ {' '.join(cmd)}\n{out}")
        if code:
            return code, "\n".join(log)
    return 0, "\n".join(log)


def worker() -> None:
    while True:
        jid = WORK.get()
        job = JOBS[jid]
        job.update(status="running", started=time.time())
        try:
            if job["command"] == "git-sync":
                code, out = git_sync()
            else:
                code, out = _run([sys.executable, "run.py", job["command"], *job["args"]])
        except Exception as e:  # noqa: BLE001 - report, never kill the worker
            code, out = 1, f"studio error: {e}"
        job.update(status="done" if code == 0 else "failed", exit_code=code,
                   output=out[-MAX_OUTPUT:], finished=time.time())
        print(f"[studio] {job['command']} {' '.join(job['args'])} -> {job['status']}", flush=True)


def submit(command: str, args: list[str]) -> dict:
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "command": command, "args": args, "status": "queued", "created": time.time(),
           "exit_code": None, "output": ""}
    with LOCK:
        JOBS[jid] = job
        ORDER.insert(0, jid)
        for old in ORDER[200:]:
            JOBS.pop(old, None)
        del ORDER[200:]
    WORK.put(jid)
    return job


class Handler(BaseHTTPRequestHandler):
    server_version = "studio/1"

    def _send(self, code: int, body: dict | bytes, ctype: str = "application/json") -> None:
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authed(self) -> bool:
        if TOKEN and self.headers.get("X-Studio-Token") != TOKEN:
            self._send(401, {"error": "missing or wrong X-Studio-Token"})
            return False
        return True

    def log_message(self, fmt, *args):  # quieter logs
        if "/health" not in (args[0] if args else ""):
            sys.stderr.write("[studio] " + fmt % args + "\n")

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self._send(200, {"ok": True, "jobs_waiting": WORK.qsize()})
        if not self._authed():
            return
        if path == "/jobs":
            return self._send(200, {"jobs": [JOBS[j] for j in ORDER[:50] if j in JOBS]})
        if path.startswith("/jobs/"):
            job = JOBS.get(path.rsplit("/", 1)[1])
            return self._send(200, job) if job else self._send(404, {"error": "no such job"})
        if path.startswith("/files/"):
            rel = path[len("/files/"):]
            target = (ROOT / rel).resolve()
            allowed = any(target.is_relative_to((ROOT / d).resolve()) for d in SERVE_DIRS)
            if not allowed or not target.is_file():
                return self._send(404, {"error": "not found"})
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            return self._send(200, target.read_bytes(), ctype)
        self._send(404, {"error": "unknown path"})

    def do_POST(self):  # noqa: N802
        if not self._authed():
            return
        if self.path.split("?", 1)[0] != "/jobs":
            return self._send(404, {"error": "unknown path"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "body must be JSON"})
        command = str(body.get("command", ""))
        args = body.get("args") or []
        if command not in ALLOWED:
            return self._send(400, {"error": f"command not allowed: {command}", "allowed": sorted(ALLOWED)})
        if not isinstance(args, list) or not all(isinstance(a, (str, int, float)) for a in args):
            return self._send(400, {"error": "args must be a list of strings"})
        self._send(202, submit(command, [str(a) for a in args]))


def main() -> None:
    if not TOKEN:
        print("[studio] WARNING: STUDIO_TOKEN is empty, so anyone who can reach this port can run jobs", flush=True)
    threading.Thread(target=worker, daemon=True).start()
    print(f"[studio] listening on :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
