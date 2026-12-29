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

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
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
    "studio-plan", "studio-run-local", "studio-write-story", "studio-render-preview", "studio-produce", "studio-doctor",
}
GIT_PATHS = ["content", "media/library", "config/seasons.json", "config/geocache.json"]


DASHBOARD = "<!doctype html>\n<html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n<title>Chalain Ghoomne AI Studio</title>\n<style>\n:root{font-family:system-ui,sans-serif;color:#18212b;background:#f4f6f8}body{max-width:850px;margin:32px auto;padding:0 16px}\nmain{background:white;border:1px solid #dce2e8;border-radius:16px;padding:24px;box-shadow:0 8px 30px #1322380d}\nh1{margin:0 0 6px;font-size:26px}p{color:#52606d}label{display:block;font-weight:600;margin:14px 0 6px}\ninput,select{width:100%;box-sizing:border-box;padding:11px;border:1px solid #cbd5df;border-radius:8px;font:inherit}\nbutton{margin:14px 8px 0 0;padding:10px 15px;border:0;border-radius:8px;background:#173f5f;color:white;font-weight:650;cursor:pointer}\nbutton.secondary{background:#e7edf2;color:#173f5f}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#101923;color:#e4edf5;padding:14px;border-radius:10px;min-height:70px}\nsmall{color:#637282}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media(max-width:600px){.grid{grid-template-columns:1fr}}\n</style><main>\n<h1>Chalain Ghoomne AI Studio</h1><p>Local-first production control. No Higgsfield credentials required. Jobs run on the machine hosting this service.</p>\n<label>Studio token (X-Studio-Token)</label><input id=\"token\" type=\"password\" autocomplete=\"off\" placeholder=\"Enter STUDIO_TOKEN\">\n<label>Travel topic</label><input id=\"topic\" value=\"Rajasthan by train\" placeholder=\"e.g. Rajasthan by train\">\n<div class=\"grid\"><div><label>Script format</label><select id=\"format\"><option value=\"short\">Short / Reel</option><option value=\"long\">YouTube long-form</option></select></div>\n<div><label>Local model</label><input id=\"model\" value=\"qwen2.5:7b\"></div></div>\n<button onclick=\"submitJob('studio-plan')\">Create plan</button>\n<button onclick=\"writeStory()\">Write video script</button>\n<button class=\"secondary\" onclick=\"runLocal()\">Run 12-agent workflow</button>\n<button onclick=\"produce()\">Produce video</button>\n<label>Story ID for rendering preview</label><input id=\"storyId\" placeholder=\"YYYYMMDD-topic\">\n<button onclick=\"renderPreview()\">Render silent offline preview</button>\n<p><small>Rendering may take several minutes. Silent previews are not queued or published.</small></p>\n<h3>Job output</h3><pre id=\"output\">Ready.</pre>\n</main>\n<script>\nconst $=id=>document.getElementById(id);\nasync function submitJob(command,args=[]){\n const token=$('token').value, out=$('output');\n if(!token){out.textContent='Enter your STUDIO_TOKEN first.';return;}\n out.textContent='Submitting '+command+'…';\n try{\n  const r=await fetch('/jobs',{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Token':token},body:JSON.stringify({command,args})});\n  const job=await r.json();if(!r.ok)throw new Error(job.error||r.statusText);\n  out.textContent='Job '+job.id+' queued…';\n  const poll=async()=>{const x=await fetch('/jobs/'+job.id,{headers:{'X-Studio-Token':token}});const j=await x.json();out.textContent=j.status+'\\n'+(j.output||'');if(j.status==='queued'||j.status==='running')setTimeout(poll,1500);};\n  poll();\n }catch(e){out.textContent='Error: '+e.message;}\n}\nfunction submitJobTopic(command,extra=[]){const topic=$('topic').value.trim();if(!topic){$('output').textContent='Enter a topic.';return;}submitJob(command,['--topic',topic,...extra]);}\nfunction writeStory(){submitJobTopic('studio-write-story',['--format',$('format').value,'--model',$('model').value]);}\nfunction runLocal(){submitJobTopic('studio-run-local',['--model',$('model').value]);}\nfunction produce(){submitJobTopic('studio-produce',['--format',$('format').value,'--model',$('model').value]);}\nfunction renderPreview(){const id=$('storyId').value.trim();if(!id){$('output').textContent='Enter a story ID.';return;}submitJob('studio-render-preview',['--id',id]);}\n</script></html>"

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
            elif job["command"].startswith("studio-"):
                subcommand = job["command"].removeprefix("studio-")
                code, out = _run([sys.executable, "-m", "studio.cli", subcommand, *job["args"]])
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
        if path in ("/", "/dashboard"):
            return self._send(200, DASHBOARD.encode("utf-8"), "text/html; charset=utf-8")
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
