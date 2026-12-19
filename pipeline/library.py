"""Your own photos and videos.

  media/inbox/                 drop files here (or into the Google Drive folder DRIVE_FOLDER_ID)
  media/inbox/ai/              AI clips you made (e.g. in Kling), or the Drive folder DRIVE_AI_CLIPS_FOLDER_ID:
                               they are marked ai_generated and every video using one gets an AI disclosure
  media/library/catalog.json   one entry per item: what it shows, where, quality, best video segments
  media/library/photos/<id>.jpg  photos, resized to brand.media.photo_max_px, EXIF/GPS stripped
  media/library/thumbs/        small previews (videos get 4 keyframes) that Claude looks at
  originals of videos          stay in Drive, or go to the "media-library" GitHub release (from the inbox)

Flow: ingest (new -> status "new") -> Claude views thumbs and describes them (status "ready")
-> planner picks items by id for carousels and Shorts -> used_in records where each was used.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

from .media import ffmpeg_exe, media_duration, run_ffmpeg
from .settings import ROOT, env, load_brand

MEDIA_DIR = ROOT / "media"
INBOX = MEDIA_DIR / "inbox"
LIB = MEDIA_DIR / "library"
PHOTOS = LIB / "photos"
THUMBS = LIB / "thumbs"
CATALOG = LIB / "catalog.json"
CACHE = MEDIA_DIR / "cache"
GENERATED = MEDIA_DIR / "generated"
TO_UPLOAD = MEDIA_DIR / ".to_upload"
RELEASE = "media-library"

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".3gp"}

INBOX_AI = INBOX / "ai"

for _d in (INBOX, INBOX_AI, PHOTOS, THUMBS, CACHE, GENERATED):
    _d.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------ catalog
def load_catalog() -> list[dict]:
    if not CATALOG.exists():
        return []
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def save_catalog(items: list[dict]) -> None:
    items = sorted(items, key=lambda i: i["id"])
    CATALOG.write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def get(mid: str) -> dict | None:
    return next((i for i in load_catalog() if i["id"] == mid), None)


def rel(p: Path) -> str:
    return p.resolve().relative_to(ROOT.resolve()).as_posix()


def file_id(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "m_" + h.hexdigest()[:10]


# ------------------------------------------------------------------ photos
def _open_image(path: Path):
    from PIL import Image, ImageOps
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except ImportError:
        pass
    img = Image.open(path)
    taken = None
    try:
        raw = img.getexif().get_ifd(0x8769).get(36867)  # DateTimeOriginal
        if raw:
            taken = raw[:10].replace(":", "-")
    except Exception:  # noqa: BLE001
        pass
    return ImageOps.exif_transpose(img).convert("RGB"), taken


def ingest_photo(src: Path, mid: str, source: dict) -> dict:
    img, taken = _open_image(src)
    max_px = int(load_brand().get("media", {}).get("photo_max_px", 2160))
    full = img.copy()
    full.thumbnail((max_px, max_px))
    full.save(PHOTOS / f"{mid}.jpg", "JPEG", quality=86, optimize=True)  # no exif= -> EXIF/GPS dropped
    th = img.copy()
    th.thumbnail((640, 640))
    th.save(THUMBS / f"{mid}.jpg", "JPEG", quality=72)
    w, h = full.size
    return {"id": mid, "kind": "photo", **source, "width": w, "height": h,
            "orientation": "portrait" if h > w else "landscape" if w > h else "square",
            "taken": taken, "added": date.today().isoformat(),
            "file": rel(PHOTOS / f"{mid}.jpg"), "thumbs": [rel(THUMBS / f"{mid}.jpg")],
            "status": "new", "used_in": []}


# ------------------------------------------------------------------ videos
def video_dims(path: Path) -> tuple[int, int]:
    """Display width/height after the phone's rotation flag (ffmpeg autorotates when decoding)."""
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", r.stderr)
    if not m:
        raise RuntimeError(f"no video stream in {path.name}")
    w, h = int(m.group(1)), int(m.group(2))
    rot = re.search(r"rotation of (-?\d+(?:\.\d+)?)|rotate\s*:\s*(-?\d+)", r.stderr)
    if rot and abs(round(float(rot.group(1) or rot.group(2)))) % 180 == 90:
        w, h = h, w
    return w, h


def ingest_video(src: Path, mid: str, source: dict) -> dict:
    dur = media_duration(src)
    w, h = video_dims(src)
    thumbs, times = [], []
    for k, frac in enumerate((0.1, 0.35, 0.6, 0.85)):
        t = round(dur * frac, 2)
        out = THUMBS / f"{mid}_{k}.jpg"
        run_ffmpeg(["-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1",
                    "-vf", "scale='if(gt(iw,ih),640,-2)':'if(gt(iw,ih),-2,640)'", "-q:v", "4", str(out)])
        thumbs.append(rel(out))
        times.append(t)
    return {"id": mid, "kind": "video", **source, "width": w, "height": h,
            "orientation": "portrait" if h > w else "landscape" if w > h else "square",
            "duration": round(dur, 2), "added": date.today().isoformat(),
            "thumbs": thumbs, "thumb_times": times, "status": "new", "used_in": []}


# ------------------------------------------------------------------ ingest
def ingest(local_only: bool = False) -> list[str]:
    """Pull new files from media/inbox and the Drive folder into the library. Returns new ids."""
    items = load_catalog()
    known = {i["id"] for i in items}
    known_drive = {i.get("drive_file_id") for i in items if i.get("drive_file_id")}
    new: list[str] = []

    def add(item: dict) -> None:
        items.append(item)
        known.add(item["id"])
        new.append(item["id"])
        print(f"  + {item['id']} {item['kind']} {item.get('filename', '')}")

    # 1. repo inbox (media/inbox = own media, media/inbox/ai = AI clips)
    for folder, ai in ((INBOX, False), (INBOX_AI, True)):
        for p in sorted(folder.iterdir()):
            ext = p.suffix.lower()
            if not p.is_file() or ext not in PHOTO_EXT | VIDEO_EXT:
                continue
            mid = file_id(p)
            if mid in known:
                p.unlink()
                continue
            flag = {"ai_generated": True} if ai else {}
            if ext in PHOTO_EXT:
                add(ingest_photo(p, mid, {"source": "inbox", "filename": p.name, **flag}))
                p.unlink()
            else:
                dest = CACHE / f"{mid}{ext}"
                shutil.move(str(p), dest)
                add(ingest_video(dest, mid, {"source": "release", "filename": p.name, "asset": dest.name, **flag}))
                with open(TO_UPLOAD, "a", encoding="utf-8") as fh:
                    fh.write(rel(dest) + "\n")

    # 2. Google Drive folder
    if not local_only:
        from . import gdrive
        if gdrive.configured():
            roles = gdrive.folders_by_role()
            folders = [(fid, False) for fid in roles["media"]] + [(fid, True) for fid in roles["ai"]]
            files = [(f, ai) for fid, ai in folders for f in gdrive.list_folder(fid)]
            for f, ai in files:
                if f["id"] in known_drive:
                    continue
                ext = Path(f["name"]).suffix.lower() or (".jpg" if f["mimeType"].startswith("image/") else ".mp4")
                tmp = gdrive.download(f["id"], CACHE / f"drive_{f['id']}{ext}", f.get("login"))
                mid = file_id(tmp)
                if mid in known:
                    tmp.unlink()
                    continue
                src = {"source": "drive", "drive_file_id": f["id"], "filename": f["name"]}
                if ai:
                    src["ai_generated"] = True
                if f["mimeType"].startswith("image/"):
                    add(ingest_photo(tmp, mid, src))
                    tmp.unlink()
                else:
                    dest = CACHE / f"{mid}{ext}"
                    tmp.replace(dest)
                    add(ingest_video(dest, mid, {**src, "asset": dest.name}))
        else:
            print("  (Drive not configured: drive.folders in brand.yaml / Google login missing; inbox only)")
    save_catalog(items)
    return new


def fetch_original(item: dict) -> Path:
    """Local path of an item's full-quality file (videos are fetched on demand)."""
    if item["kind"] == "photo":
        return ROOT / item["file"]
    dest = CACHE / item["asset"]
    if dest.exists():
        return dest
    if item["source"] == "drive":
        from . import gdrive
        return gdrive.download(item["drive_file_id"], dest)
    subprocess.run(["gh", "release", "download", RELEASE, "-p", item["asset"], "-D", str(CACHE), "--clobber"],
                   check=True)
    return dest


# ------------------------------------------------------------------ describe / use
DESCRIBE_KEYS = {"description", "location", "tags", "quality", "best_segments", "has_people", "notes"}


def describe(mid: str, data: dict) -> dict:
    bad = set(data) - DESCRIBE_KEYS
    if bad:
        raise SystemExit(f"unknown keys {sorted(bad)}; allowed: {sorted(DESCRIBE_KEYS)}")
    items = load_catalog()
    for it in items:
        if it["id"] == mid:
            q = data.get("quality", it.get("quality"))
            if q is not None and not 1 <= int(q) <= 5:
                raise SystemExit("quality must be 1-5")
            for seg in data.get("best_segments", []):
                if it["kind"] != "video" or not 0 <= seg["start"] < seg["end"] <= it["duration"] + 0.01:
                    raise SystemExit(f"bad segment {seg} (video length {it.get('duration')})")
            it.update(data)
            it["status"] = "ready"
            save_catalog(items)
            return it
    raise SystemExit(f"no media item {mid}")


def mark_used(ids: list[str], where: str) -> None:
    ids = [i for i in ids if i]
    if not ids:
        return
    items = load_catalog()
    for it in items:
        if it["id"] in ids and where not in it["used_in"]:
            it["used_in"].append(where)
    save_catalog(items)


def pending() -> list[dict]:
    return [i for i in load_catalog() if i["status"] == "new"]


def summary() -> list[dict]:
    """Compact view of ready items for the planner."""
    out = []
    for i in load_catalog():
        if i["status"] != "ready":
            continue
        out.append({k: i.get(k) for k in ("id", "kind", "orientation", "duration", "location", "quality",
                                           "tags", "description", "best_segments", "has_people", "taken",
                                           "ai_generated")
                    if i.get(k) not in (None, [], "")} | {"times_used": len(i["used_in"])})
    return out
