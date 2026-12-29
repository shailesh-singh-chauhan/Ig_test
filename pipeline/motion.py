"""Owner-gated Higgsfield motion jobs for story videos.

Supported paid operations:
- Kling 4.5 Preview image-to-video (including simulated camera moves on a still).
- Genjutsu motion transfer (one source MP4 plus 1-8 reference images).

Flow: plan -> explicitly upload -> quote -> owner approval -> manual execution -> review -> apply.
No publishing or automatic motion generation is performed by the normal render workflow.
"""
from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import higgsfield as hf, library
from .settings import ROOT, env, env_bool

API = "https://api.higgsfield.ai"
IMAGE_TO_VIDEO = "kling-video/v4.5-preview/image-to-video"
MOTION_TRANSFER = "higgsfield/genjutsu/motion-transfer/v1.0"
PLAN_NAME = "motion_plan.json"


class MotionError(RuntimeError):
    pass


def _folder(story_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", story_id or ""):
        raise MotionError("Invalid story ID.")
    path = (ROOT / "content" / "videos" / story_id).resolve()
    if ROOT.resolve() not in path.parents or not (path / "story.json").is_file():
        raise MotionError("Story folder or story.json was not found.")
    return path


def _plan_path(story_id: str) -> Path:
    return _folder(story_id) / PLAN_NAME


def _load(story_id: str) -> dict:
    path = _plan_path(story_id)
    if not path.is_file():
        raise MotionError("No motion plan. Run motion-plan first.")
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise MotionError("Could not parse motion_plan.json: " + str(exc)) from exc
    if plan.get("schema_version") != 1 or plan.get("story_id") != story_id:
        raise MotionError("Motion plan schema or story ID does not match.")
    return plan


def _save(story_id: str, plan: dict) -> None:
    _plan_path(story_id).write_text(
        json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _get_job(plan: dict, job_id: str) -> dict:
    job = next((j for j in plan.get("jobs", []) if j.get("id") == job_id), None)
    if not job:
        raise MotionError("Job not found in this story's motion plan: " + job_id)
    return job


def _api_ready() -> None:
    if not env_bool("HIGGSFIELD_MOTION_API_ENABLED", False):
        raise MotionError(
            "Motion API access is disabled. Set HIGGSFIELD_MOTION_API_ENABLED=true "
            "when you intend to upload media or request a quote. This does not enable the "
            "separate legacy HIGGSFIELD_ENABLED illustration fallback."
        )
    if not env("HF_API_KEY_ID") or not env("HF_API_KEY_SECRET"):
        raise MotionError(
            "Higgsfield API credentials are missing: HF_API_KEY_ID / HF_API_KEY_SECRET."
        )


def _https(value: str | None) -> bool:
    if not value:
        return False
    p = urlparse(str(value))
    return p.scheme == "https" and bool(p.netloc)


def _local(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if ROOT.resolve() not in path.parents or not path.is_file():
        raise MotionError("Local media must be an existing file inside the repository: " + value)
    return path


def _upload_file(value: str, media_kind: str) -> str:
    path = _local(value)
    content_types = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        ".webp": "image/webp", ".mp4": "video/mp4",
    }
    content_type = content_types.get(path.suffix.lower())
    if media_kind == "image" and content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise MotionError("Image input must be JPG, PNG or WEBP.")
    if media_kind == "video" and content_type != "video/mp4":
        raise MotionError("Genjutsu driving video must be MP4.")
    limit = 64 * 1024 * 1024 if media_kind == "image" else 200 * 1024 * 1024
    if path.stat().st_size > limit:
        raise MotionError("Input file exceeds the supported upload size.")
    response = requests.post(
        API + "/files/generate-upload-url",
        json={"content_type": content_type},
        headers=hf._headers(),
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    upload_url = data.get("upload_url")
    public_url = data.get("public_url")
    headers = data.get("upload_headers") or {"Content-Type": content_type}
    if not _https(upload_url) or not _https(public_url):
        raise MotionError("Higgsfield did not return valid HTTPS upload URLs.")
    # The presigned storage URL is used without sending Higgsfield API credentials.
    with path.open("rb") as handle:
        uploaded = requests.put(upload_url, data=handle, headers=headers, timeout=180)
    uploaded.raise_for_status()
    return public_url


def _to_url(value: str, media_kind: str) -> str:
    if _https(value):
        return value
    if value.startswith("http://"):
        raise MotionError("Media URLs must use HTTPS.")
    return _upload_file(value, media_kind)


def create_plan(story_id: str, max_jobs: int = 2) -> Path:
    """Create no-spend candidates from owned stills already selected in the Story EDL."""
    folder = _folder(story_id)
    edl_path = folder / "edl.json"
    if not edl_path.is_file():
        raise MotionError("No EDL found. Run story-plan before motion-plan.")
    target = folder / PLAN_NAME
    if target.exists():
        raise MotionError("motion_plan.json already exists. Edit it or remove it before rebuilding.")
    if not 1 <= int(max_jobs) <= 4:
        raise MotionError("--max-jobs must be between 1 and 4.")
    story = json.loads((folder / "story.json").read_text(encoding="utf-8"))
    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    jobs, seen, skipped = [], set(), []
    for shot in edl.get("shots", []):
        if shot.get("type") != "still":
            continue
        key = str(shot.get("key") or "")
        if not key.startswith("own:"):
            continue
        media_id = key.split(":", 1)[1]
        if media_id in seen:
            continue
        seen.add(media_id)
        source_path = str(shot.get("path") or "")
        source = _local(source_path) if (ROOT / source_path).is_file() else None
        if source is None:
            skipped.append(media_id + ": source still is not present in the checkout")
            continue
        beat_index = int(shot.get("beat", 0) or 0)
        beats = story.get("beats", [])
        beat = beats[beat_index] if 0 <= beat_index < len(beats) else {}
        context = " ".join(x for x in (str(beat.get("onscreen") or ""), str(beat.get("narration") or "")[:300]) if x)
        item = library.get(media_id) or {}
        has_people = bool(item.get("has_people"))
        prompt = (
            "Create a restrained 5-second cinematic travel shot from this exact supplied still. "
            "Story context: " + context + ". Use a smooth slow forward camera push with subtle "
            "natural parallax and only gentle environmental movement. Preserve the real landforms, "
            "buildings, roads, signs, faces, clothing and visible object positions. Do not invent, "
            "remove or alter structures, people, roads or text; do not change the destination. "
            "This is a simulated camera move from a still, not authentic drone footage. "
            "No cuts, captions, logos or added audio."
        )
        jobs.append({
            "id": "i2v-" + media_id,
            "operation": "image_to_video",
            "source_media_id": media_id,
            "source_image_path": source_path,
            "source_has_people": has_people,
            "requires_likeness_permission": has_people,
            "upload_likeness_rights_confirmed": False,
            "likeness_rights_confirmed": False,
            "prompt": prompt,
            "duration": 5,
            "resolution": "480p",
            "image_url": None,
            "estimated_usd": None,
            "quoted_at": None,
            "approved": False,
            "approved_max_usd": None,
            "status": "draft",
            "request_handle": None,
            "generated_media_id": None,
        })
        if len(jobs) >= int(max_jobs):
            break
    plan = {
        "schema_version": 1,
        "story_id": story_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "draft",
        "owner_approval_required": True,
        "jobs": jobs,
        "skipped": skipped,
        "notes": [
            "motion-plan does not upload media, estimate charges or generate video.",
            "Use motion-add-genjutsu to add one driving MP4 and 1-8 reference images.",
            "All generated results are AI-generated and need human review before use.",
        ],
    }
    _save(story_id, plan)
    return target


def add_genjutsu_job(
    story_id: str,
    source_video: str,
    reference_images: list[str],
    prompt: str,
    resolution: str = "480p",
    target_media_id: str | None = None,
    non_person_reference: bool = False,
) -> dict:
    plan = _load(story_id)
    if not 1 <= len(reference_images) <= 8:
        raise MotionError("Genjutsu requires 1-8 reference images.")
    if resolution not in {"480p", "720p", "1080p"}:
        raise MotionError("Resolution must be 480p, 720p or 1080p.")
    number = 1 + sum(j.get("operation") == "motion_transfer" for j in plan["jobs"])
    job = {
        "id": "genjutsu-" + str(number).zfill(2),
        "operation": "motion_transfer",
        "source_video_url" if _https(source_video) else "source_video_path": source_video,
        "reference_images": [
            {"url": value} if _https(value) else {"path": value}
            for value in reference_images
        ],
        "source_media_id": target_media_id,
        "source_has_people": not non_person_reference,
        "requires_likeness_permission": not non_person_reference,
        "upload_likeness_rights_confirmed": False,
        "likeness_rights_confirmed": False,
        "prompt": prompt.strip() or (
            "Transfer the natural movement from the driving clip to the supplied reference "
            "subject. Preserve the reference subject's identity and appearance. Do not invent dialogue."
        ),
        "resolution": resolution,
        "video_url": None,
        "image_urls": [],
        "estimated_usd": None,
        "quoted_at": None,
        "approved": False,
        "approved_max_usd": None,
        "status": "draft",
        "request_handle": None,
        "generated_media_id": None,
    }
    plan["jobs"].append(job)
    _save(story_id, plan)
    return job


def prepare(story_id: str, confirm_upload: bool = False, confirm_likeness_rights: bool = False) -> list[str]:
    """Send plan media to Higgsfield temporary storage; never starts a generation."""
    if not confirm_upload:
        raise MotionError("Media upload requires --confirm-upload.")
    _api_ready()
    plan = _load(story_id)
    messages = []
    for job in plan.get("jobs", []):
        if job.get("status") == "completed":
            continue
        if job.get("requires_likeness_permission") and not confirm_likeness_rights:
            raise MotionError(
                job["id"] + ": person/likeness detected or assumed. Review the media and use "
                "--confirm-likeness-rights only when you have permission."
            )
        if job["operation"] == "image_to_video":
            if not job.get("image_url"):
                job["image_url"] = _to_url(job["source_image_path"], "image")
                _save(story_id, plan)
                messages.append(job["id"] + ": source image uploaded")
        elif job["operation"] == "motion_transfer":
            if not job.get("video_url"):
                source = job.get("source_video_url") or job.get("source_video_path") or ""
                if not source:
                    raise MotionError(job["id"] + ": driving video is missing.")
                job["video_url"] = _to_url(source, "video")
                _save(story_id, plan)
                messages.append(job["id"] + ": driving video uploaded")
            urls = []
            for ref in job.get("reference_images", []):
                if ref.get("url"):
                    urls.append(ref["url"])
                elif ref.get("path"):
                    uploaded_url = _to_url(ref["path"], "image")
                    ref["url"] = uploaded_url
                    ref.pop("path", None)
                    urls.append(uploaded_url)
                    _save(story_id, plan)
                else:
                    raise MotionError(job["id"] + ": reference image path or URL missing.")
            if not 1 <= len(urls) <= 8:
                raise MotionError(job["id"] + ": Genjutsu requires 1-8 reference images.")
            job["image_urls"] = urls
            _save(story_id, plan)
            messages.append(job["id"] + ": reference images ready")
        else:
            raise MotionError("Unsupported operation: " + str(job.get("operation")))
        job["upload_likeness_rights_confirmed"] = bool(
            job.get("requires_likeness_permission") and confirm_likeness_rights
        )
        job["status"] = "prepared"
        _save(story_id, plan)
    return messages


def _payload(job: dict) -> tuple[str, dict]:
    if job.get("operation") == "image_to_video":
        image_url = job.get("image_url")
        if not _https(image_url):
            raise MotionError(job["id"] + ": run motion-prepare first.")
        duration = int(job.get("duration", 5))
        resolution = job.get("resolution", "480p")
        if not 3 <= duration <= 45 or resolution not in {"480p", "1080p"}:
            raise MotionError("Kling I2V duration must be 3-45 sec and resolution 480p or 1080p.")
        return IMAGE_TO_VIDEO, {
            "image_url": image_url,
            "prompt": str(job.get("prompt") or "Subtle natural camera movement; preserve the scene."),
            "duration": duration,
            "resolution": resolution,
        }
    if job.get("operation") == "motion_transfer":
        video_url = job.get("video_url")
        images = job.get("image_urls") or []
        resolution = job.get("resolution", "480p")
        if not _https(video_url) or not 1 <= len(images) <= 8 or not all(_https(u) for u in images):
            raise MotionError(job["id"] + ": run motion-prepare first; Genjutsu media inputs are incomplete.")
        if resolution not in {"480p", "720p", "1080p"}:
            raise MotionError("Genjutsu resolution must be 480p, 720p or 1080p.")
        return MOTION_TRANSFER, {
            "video_url": video_url,
            "image_urls": images,
            "prompt": str(job.get("prompt") or ""),
            "resolution": resolution,
        }
    raise MotionError("Unsupported Higgsfield operation: " + str(job.get("operation")))


def quote(story_id: str, job_id: str | None = None) -> list[tuple[str, float]]:
    """Get the account-specific USD estimate; this does not generate media."""
    _api_ready()
    plan = _load(story_id)
    quoted = []
    for job in plan.get("jobs", []):
        if job_id and job["id"] != job_id:
            continue
        if job.get("status") == "completed":
            continue
        endpoint, payload = _payload(job)
        response = requests.post(
            API + "/estimate/" + endpoint, json=payload, headers=hf._headers(), timeout=30
        )
        response.raise_for_status()
        data = response.json()
        if data.get("usd") is None:
            raise MotionError(job["id"] + ": the API did not return a USD estimate.")
        cost = float(data["usd"])
        job["estimated_usd"] = cost
        job["quoted_at"] = time.time()
        job["approved"] = False
        job["approved_max_usd"] = None
        job["status"] = "quoted"
        quoted.append((job["id"], cost))
        _save(story_id, plan)
    if job_id and not quoted and not any(j["id"] == job_id for j in plan.get("jobs", [])):
        raise MotionError("Job not found: " + job_id)
    return quoted


def approve(
    story_id: str,
    job_id: str,
    max_usd: float,
    confirm_likeness_rights: bool = False,
) -> None:
    """Save a fresh quote ceiling and the owner's explicit rights confirmation."""
    if max_usd <= 0:
        raise MotionError("--max-usd must be greater than zero.")
    plan = _load(story_id)
    job = _get_job(plan, job_id)
    cost, quoted_at = job.get("estimated_usd"), job.get("quoted_at")
    if cost is None or quoted_at is None:
        raise MotionError("Run motion-quote before motion-approve.")
    if time.time() - float(quoted_at) > 6 * 60 * 60:
        raise MotionError("Quote is older than six hours; quote again before approval.")
    if float(max_usd) < float(cost):
        raise MotionError("Approval ceiling is below the quoted cost.")
    if job.get("requires_likeness_permission"):
        if not confirm_likeness_rights or not job.get("upload_likeness_rights_confirmed"):
            raise MotionError(
                "For identifiable people, both upload and generation approval require "
                "--confirm-likeness-rights."
            )
    job["approved"] = True
    job["approved_max_usd"] = round(float(max_usd), 4)
    job["likeness_rights_confirmed"] = bool(confirm_likeness_rights)
    job["approved_at"] = datetime.now(timezone.utc).isoformat()
    job["status"] = "approved"
    plan["status"] = "owner-approved"
    _save(story_id, plan)


def _usage_record(idempotency_key: str, cost: float) -> None:
    """Add an accepted request once, even if the workflow resumes after a retry."""
    path = hf._usage_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise MotionError("Cannot read the Higgsfield spend ledger; refusing generation.") from exc
    else:
        data = {"generations": 0, "spend_usd": 0.0}
    keys = data.setdefault("motion_request_keys", [])
    if idempotency_key not in keys:
        data["generations"] = int(data.get("generations", 0)) + 1
        data["spend_usd"] = round(float(data.get("spend_usd", 0.0)) + cost, 6)
        keys.append(idempotency_key)
        hf._save_usage(data)


def _register_output(story_id: str, job: dict, output: Path) -> str:
    media_id = library.file_id(output)
    stored = library.CACHE / (media_id + ".mp4")
    if output.resolve() != stored.resolve():
        shutil.copy2(output, stored)
    catalog = library.load_catalog()
    item = next((i for i in catalog if i.get("id") == media_id), None)
    if item is None:
        item = library.ingest_video(
            stored, media_id,
            {
                "source": "release",
                "filename": "AI motion " + story_id + " " + job["id"] + ".mp4",
                "asset": stored.name,
                "ai_generated": True,
            },
        )
        catalog.append(item)
    item.update({
        "status": "ready",
        "description": "AI-generated motion enhancement from source media " + str(job.get("source_media_id") or "provided input"),
        "quality": 4,
        "tags": sorted(set((item.get("tags") or []) + ["ai-generated", "motion-enhanced"])),
        "ai_generated": True,
        "has_people": bool(job.get("source_has_people")),
        "motion_job_id": job["id"],
    })
    library.save_catalog(catalog)
    queued = library.TO_UPLOAD.read_text(encoding="utf-8").splitlines() if library.TO_UPLOAD.exists() else []
    relative = library.rel(stored)
    if relative not in queued:
        library.TO_UPLOAD.parent.mkdir(parents=True, exist_ok=True)
        with library.TO_UPLOAD.open("a", encoding="utf-8") as handle:
            handle.write(relative + "\n")
    return media_id


def run(story_id: str, job_id: str | None = None) -> list[dict]:
    """Run only owner-approved jobs, with a second feature kill switch."""
    _api_ready()
    if not env_bool("HIGGSFIELD_MOTION_EXECUTION_ENABLED", False):
        raise MotionError(
            "Motion execution is disabled. Set HIGGSFIELD_MOTION_EXECUTION_ENABLED=true "
            "only for an owner-approved manual run."
        )
    plan = _load(story_id)
    selected = [j for j in plan.get("jobs", []) if not job_id or j["id"] == job_id]
    if job_id and not selected:
        raise MotionError("Job not found: " + job_id)
    results = []
    for job in selected:
        if job.get("status") == "completed":
            print("skip " + job["id"] + ": already completed")
            continue
        if not job.get("approved") or job.get("approved_max_usd") is None:
            print("skip " + job["id"] + ": not owner-approved")
            continue
        if job.get("requires_likeness_permission") and not job.get("likeness_rights_confirmed"):
            raise MotionError(job["id"] + ": likeness permission confirmation is missing.")
        endpoint, payload = _payload(job)
        handle = job.get("request_handle")
        if not handle:
            # Re-estimate immediately before the paid API call and enforce both caps.
            cost = hf._estimate(endpoint, payload)
            ceiling = float(job["approved_max_usd"])
            if cost > ceiling:
                raise MotionError(
                    job["id"] + ": fresh estimate " + format(cost, ".4f") +
                    " USD exceeds owner ceiling " + format(ceiling, ".4f") + " USD; quote/approve again."
                )
            idem = job.get("idempotency_key") or str(uuid.uuid5(
                uuid.NAMESPACE_URL, story_id + "|" + job["id"] + "|" + endpoint
            ))
            job["idempotency_key"] = idem
            job["status"] = "submitting"
            _save(story_id, plan)
            response = requests.post(
                API + "/" + endpoint,
                json=payload,
                headers=hf._headers(idem),
                timeout=60,
            )
            response.raise_for_status()
            handle = response.json()
            if not handle.get("request_id") or not handle.get("status_url"):
                raise MotionError("Higgsfield did not return a valid request handle.")
            _usage_record(idem, cost)
            job["request_handle"] = handle
            job["submitted_estimated_usd"] = cost
            job["status"] = "submitted"
            job["submitted_at"] = datetime.now(timezone.utc).isoformat()
            _save(story_id, plan)
        result = hf._wait(handle, timeout=900)
        video = result.get("video") or {}
        video_url = video.get("url") or result.get("video_url")
        if not _https(video_url):
            raise MotionError(job["id"] + ": completed response has no HTTPS video URL.")
        output = hf.VIDEO_CACHE / ("motion_" + story_id + "_" + job["id"] + ".mp4")
        hf._download(video_url, output)
        media_id = _register_output(story_id, job, output)
        job["output_url"] = video_url
        job["generated_media_id"] = media_id
        job["output_path"] = library.rel(library.CACHE / (media_id + ".mp4"))
        job["status"] = "completed"
        job["completed_at"] = datetime.now(timezone.utc).isoformat()
        _save(story_id, plan)
        results.append({"job_id": job["id"], "media_id": media_id, "path": job["output_path"]})
        print("completed " + job["id"] + " -> " + media_id + "; AI media queued for review")
    return results


def apply(story_id: str, job_id: str) -> int:
    """After owner review, replace matching Story visuals with the generated clip."""
    plan = _load(story_id)
    job = _get_job(plan, job_id)
    generated_id = job.get("generated_media_id")
    target_id = job.get("source_media_id")
    if not generated_id:
        raise MotionError("No completed generated clip exists for this job.")
    if not target_id:
        raise MotionError("This job has no target_media_id; generated media remains in the library.")
    path = _folder(story_id) / "story.json"
    story = json.loads(path.read_text(encoding="utf-8"))
    changes = 0
    for beat in story.get("beats", []):
        for visual in beat.get("visuals", []):
            if visual.get("media_id") == target_id:
                visual["media_id"] = generated_id
                visual["prefer"] = "video"
                changes += 1
    if not changes:
        raise MotionError("No Story visual uses target media " + target_id + ".")
    backup = path.with_name("story.before_motion_" + job_id + ".json")
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_text(json.dumps(story, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    job["applied_to_story"] = True
    job["applied_visual_count"] = changes
    _save(story_id, plan)
    return changes


def status(story_id: str) -> list[dict]:
    plan = _load(story_id)
    rows = []
    for job in plan.get("jobs", []):
        row = {
            "job": job.get("id"),
            "operation": job.get("operation"),
            "status": job.get("status"),
            "estimate_usd": job.get("estimated_usd"),
            "approved": bool(job.get("approved")),
            "approval_ceiling_usd": job.get("approved_max_usd"),
            "generated_media_id": job.get("generated_media_id"),
            "applied": bool(job.get("applied_to_story")),
        }
        rows.append(row)
        cost = "not quoted" if row["estimate_usd"] is None else format(row["estimate_usd"], ".4f") + " USD"
        ceiling = "not approved" if not row["approved"] else "approved up to " + format(row["approval_ceiling_usd"], ".2f") + " USD"
        print("{}: {} | {} | {} | media={}".format(
            row["job"], row["status"], cost, ceiling, row["generated_media_id"] or "-"
        ))
    if not rows:
        print("No motion jobs in this plan.")
    return rows
