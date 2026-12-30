"""Search and download licensed photos and videos from every source whose licence allows
reuse in monetised videos, rank them, and keep a credits record.

  Pexels     photos + videos   PEXELS_API_KEY        Pexels licence (free, commercial use)
  Pixabay    photos + videos   PIXABAY_API_KEY       Pixabay Content licence (free, commercial use)
  Unsplash   photos            UNSPLASH_ACCESS_KEY   Unsplash licence (credit requested)
  Openverse  photos            (no key)              only CC0 / Public Domain / CC BY (credit required)
  Wikimedia  photos + videos   (no key)              only CC0 / Public Domain / CC BY (credit required)

Deliberately NOT included: YouTube, Instagram, Google Images, TikTok or any other creator's
uploads. Reusing those gets Content ID claims, copyright strikes and demonetisation.
ShareAlike (CC BY-SA) and NonCommercial / NoDerivatives licences are filtered out too.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import requests

from .settings import ROOT, env

CACHE = ROOT / "media" / "cache" / "stock"
UA = {"User-Agent": "ChalainGhoomneBot/1.0 (https://github.com/shailesh-singh-chauhan/Ig_test; licensed-media search)"}
OK_CC = re.compile(r"^(cc0|cc[- ]?zero|public domain|pdm|pd|cc[- ]by(?![- ]?(sa|nc|nd))[- ]?[\d.]*)$", re.I)
PRIORITY = {"pexels": 1.0, "pixabay": 0.9, "unsplash": 0.85, "wikimedia": 0.7, "openverse": 0.65}


@dataclass
class Asset:
    provider: str
    id: str
    kind: str                 # "video" | "photo"
    url: str                  # direct download URL
    page_url: str
    width: int
    height: int
    duration: float = 0.0
    author: str = ""
    licence: str = ""
    credit_required: bool = False
    query: str = ""
    rank: int = 0
    extra: dict = field(default_factory=dict)
    score: float = 0.0

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.id}"

    @property
    def orientation(self) -> str:
        return "portrait" if self.height > self.width else "landscape" if self.width > self.height else "square"

    def credit(self) -> str:
        who = self.author or "unknown"
        return f"{self.kind.title()} by {who} ({self.provider.title()}, {self.licence}) {self.page_url}"


def _get(url: str, **kw) -> dict:
    """GET JSON; waits and retries when a free API rate-limits us (429/503)."""
    import time
    headers = {**UA, **kw.pop("headers", {})}
    for attempt in range(4):
        r = requests.get(url, headers=headers, timeout=(10, 20), **kw)
        if r.status_code in (429, 503) and attempt < 3:
            time.sleep(min(float(r.headers.get("Retry-After") or 0) or 4 * (attempt + 1), 20))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()
    return r.json()


# ------------------------------------------------------------------ providers
def pexels(q: str, kind: str, orientation: str, n: int) -> list[Asset]:
    key = env("PEXELS_API_KEY")
    if not key:
        return []
    h = {"Authorization": key}
    if kind == "photo":
        j = _get("https://api.pexels.com/v1/search", headers=h,
                 params={"query": q, "orientation": orientation, "per_page": n})
        return [Asset("pexels", str(p["id"]), "photo", p["src"]["original"], p["url"], p["width"], p["height"],
                      author=p.get("photographer", ""), licence="Pexels License") for p in j.get("photos", [])]
    j = _get("https://api.pexels.com/videos/search", headers=h,
             params={"query": q, "orientation": orientation, "per_page": n, "size": "medium"})
    out = []
    for v in j.get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        if not files:
            continue
        f = min(files, key=lambda f: abs(max(f["width"], f["height"]) - 1920) + (0 if max(f["width"], f["height"]) >= 1080 else 5000))
        out.append(Asset("pexels", str(v["id"]), "video", f["link"], v.get("url", ""), f["width"], f["height"],
                         duration=float(v.get("duration", 0)), author=v.get("user", {}).get("name", ""),
                         licence="Pexels License"))
    return out


def pixabay(q: str, kind: str, orientation: str, n: int) -> list[Asset]:
    key = env("PIXABAY_API_KEY")
    if not key:
        return []
    if kind == "photo":
        j = _get("https://pixabay.com/api/", params={
            "key": key, "q": q[:100], "image_type": "photo", "per_page": max(3, n), "safesearch": "true",
            "orientation": "vertical" if orientation == "portrait" else "horizontal"})
        return [Asset("pixabay", str(h["id"]), "photo", h.get("largeImageURL") or h["webformatURL"], h["pageURL"],
                      h.get("imageWidth", 0), h.get("imageHeight", 0), author=h.get("user", ""),
                      licence="Pixabay Content License") for h in j.get("hits", [])]
    j = _get("https://pixabay.com/api/videos/", params={"key": key, "q": q[:100], "per_page": max(3, n),
                                                         "safesearch": "true"})
    out = []
    for h in j.get("hits", []):
        vids = h.get("videos", {})
        f = vids.get("large") if vids.get("large", {}).get("url") else vids.get("medium", {})
        if not f.get("url"):
            continue
        out.append(Asset("pixabay", str(h["id"]), "video", f["url"], h["pageURL"], f.get("width", 0), f.get("height", 0),
                         duration=float(h.get("duration", 0)), author=h.get("user", ""),
                         licence="Pixabay Content License"))
    return out


def unsplash(q: str, kind: str, orientation: str, n: int) -> list[Asset]:
    key = env("UNSPLASH_ACCESS_KEY")
    if not key or kind != "photo":
        return []
    j = _get("https://api.unsplash.com/search/photos", headers={"Authorization": f"Client-ID {key}"},
             params={"query": q, "per_page": n, "orientation": "portrait" if orientation == "portrait" else "landscape"})
    return [Asset("unsplash", p["id"], "photo", p["urls"]["raw"] + "&w=2400&q=85&fm=jpg", p["links"]["html"],
                  p["width"], p["height"], author=p.get("user", {}).get("name", ""), licence="Unsplash License",
                  credit_required=True, extra={"download_location": p["links"]["download_location"]})
            for p in j.get("results", [])]


def _query_variants(q: str) -> list[str]:
    """Conservative search broadening: retain the named place/subject, drop only shot modifiers."""
    words = re.findall(r"[A-Za-z0-9]+", q)
    if not words:
        return [q]
    modifiers = {"aerial", "drone", "panorama", "wide", "closeup", "close", "view", "shot",
                 "cinematic", "vertical", "portrait", "landscape", "sunset", "sunrise"}
    core = [w for w in words if w.lower() not in modifiers]
    variants = [q.strip()]
    if core:
        variants.append(" ".join(core))
    if len(core) >= 3:
        variants.append(" ".join(core[:3]))
    # If a landmark-specific query has no licensed results, retain a broad regional
    # fallback rather than silently producing text cards. Never broaden arbitrary
    # subjects to their first word.
    regions = {
        "rajasthan", "india", "goa", "kerala", "himachal", "uttarakhand",
        "kashmir", "ladakh", "gujarat", "punjab", "sikkim", "assam",
        "meghalaya", "nagaland", "manipur", "mizoram", "tripura", "odisha",
        "tamil", "karnataka", "maharashtra", "madhya", "uttar", "west",
        "nepal", "bhutan", "sri", "thailand", "vietnam", "japan", "italy",
        "france", "switzerland", "new", "zealand", "australia",
    }
    if core and core[0].lower() in regions:
        variants.append(core[0])
    return list(dict.fromkeys(v for v in variants if v))


def openverse(q: str, kind: str, orientation: str, n: int) -> list[Asset]:
    if kind != "photo":
        return []
    out, seen = [], set()
    # Do not force portrait-only results: landscape Commons photos can be safely fitted
    # into vertical videos with the editor's blurred-background treatment.
    for query in _query_variants(q):
        j = _get("https://api.openverse.org/v1/images/", params={
            "q": query, "license": "cc0,pdm,by", "page_size": n, "mature": "false",
            "excluded_source": "flickr"})  # Flickr image servers commonly refuse GitHub runner downloads.
        for r in j.get("results", []):
            if r["license"] not in ("cc0", "pdm", "by") or r["id"] in seen:
                continue
            lic = f"CC {r['license'].upper()} {r.get('license_version') or ''}".strip().replace("CC PDM", "Public Domain")
            out.append(Asset("openverse", r["id"], "photo", r["url"], r.get("foreign_landing_url") or r["url"],
                             r.get("width") or 0, r.get("height") or 0, author=r.get("creator") or "",
                             licence=lic, credit_required=r["license"] == "by", extra={"source": r.get("source")}))
            seen.add(r["id"])
        if len(out) >= n:
            break
    return out[:n]


def wikimedia(q: str, kind: str, orientation: str, n: int) -> list[Asset]:
    """Search Commons through its stable list=search API, then fetch licensed file metadata.

    Avoid generator=search plus the filetype search operator: Commons has changed
    those search semantics over time and that combination can silently return no pages.
    """
    out, seen = [], set()
    for query in _query_variants(q):
        found = _get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "list": "search",
            "srnamespace": 6, "srsearch": query, "srwhat": "text",
            "srlimit": max(20, n * 4),
        })
        pages = found.get("query", {}).get("search", [])
        pageids = [str(p.get("pageid")) for p in pages if p.get("pageid")]
        if not pageids:
            continue
        details = _get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "pageids": "|".join(pageids),
            "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": 1920,
        })
        for page in (details.get("query", {}).get("pages", {}) or {}).values():
            ii = (page.get("imageinfo") or [{}])[0]
            mime = (ii.get("mime") or "").lower()
            if kind == "photo" and not mime.startswith("image/"):
                continue
            if kind == "video" and not mime.startswith("video/"):
                continue
            meta = ii.get("extmetadata", {})
            lic = re.sub(r"<[^>]+>", "", meta.get("LicenseShortName", {}).get("value", "")).strip()
            if not OK_CC.match(lic):
                continue  # skip BY-SA, NC, ND and unknown licences
            author = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()[:80]
            url = ii.get("thumburl") if kind == "photo" and ii.get("thumburl") else ii.get("url")
            pageid = str(page.get("pageid", ""))
            if not url or not pageid or pageid in seen:
                continue
            out.append(Asset(
                "wikimedia", pageid, kind, url, ii.get("descriptionurl", ""),
                int(ii.get("width") or ii.get("thumbwidth") or 0),
                int(ii.get("height") or ii.get("thumbheight") or 0),
                duration=float(ii.get("duration") or 0), author=author, licence=lic,
                credit_required=not lic.lower().startswith(("cc0", "public", "pd")),
            ))
            seen.add(pageid)
            if len(out) >= n:
                break
        if len(out) >= n:
            break
    return out[:n]


PROVIDERS = {"pexels": pexels, "pixabay": pixabay, "unsplash": unsplash, "openverse": openverse, "wikimedia": wikimedia}


# ------------------------------------------------------------------ search + rank
def score(a: Asset, orientation: str, min_duration: float, long_edge: int) -> float:
    s = PRIORITY.get(a.provider, 0.5) + 1.0 / (1 + a.rank)                  # source trust + relevance order
    s += 1.0 if a.orientation == orientation else (-0.6 if a.orientation != "square" else 0)
    edge = max(a.width, a.height)
    s += 0.6 if edge >= long_edge else (-1.5 if edge < long_edge * 0.6 else -0.4)
    if a.kind == "video":
        s += 0.6 if a.duration >= min_duration else -1.0
        s -= 0.3 if a.duration > 60 else 0                                    # very long files are slow to fetch
    s -= 0.4 if a.credit_required else 0                                      # prefer no-attribution licences
    return round(s, 3)


def search(query: str, kind: str = "video", orientation: str = "portrait", per_source: int = 8,
           min_duration: float = 4.0, long_edge: int = 1920, sources: list[str] | None = None) -> list[Asset]:
    """All sources, deduplicated and ranked best-first. Cached per query for the run."""
    ck = CACHE / "search" / (hashlib.sha1(f"{query}|{kind}|{orientation}".encode()).hexdigest()[:16] + ".json")
    if ck.exists():
        found = [Asset(**d) for d in json.loads(ck.read_text(encoding="utf-8"))]
    else:
        found, errors = [], []
        for name in sources or list(PROVIDERS):
            try:
                res = PROVIDERS[name](query, kind, orientation, per_source)
                print(f"  stock source {name}: {len(res)} {kind} result(s) for '{query}'")
                for i, a in enumerate(res):
                    a.rank, a.query = i, query
                found += res
            except Exception as e:  # noqa: BLE001 - one source failing must not stop the others
                errors.append(f"{name}: {str(e)[:90]}")
        if errors:
            print(f"  search '{query}' ({kind}): " + "; ".join(errors))
        if found:
            ck.parent.mkdir(parents=True, exist_ok=True)
            ck.write_text(json.dumps([asdict(a) for a in found]), encoding="utf-8")
    seen, out = set(), []
    for a in found:
        if a.key in seen or max(a.width, a.height) < long_edge * 0.5:   # too small to use full-frame
            continue
        seen.add(a.key)
        a.score = score(a, orientation, min_duration, long_edge)
        out.append(a)
    return sorted(out, key=lambda a: -a.score)


def download(a: Asset) -> Path:
    ext = ".jpg" if a.kind == "photo" else (".webm" if ".webm" in a.url.lower() else ".mp4")
    dest = CACHE / f"{a.provider}_{re.sub(r'[^A-Za-z0-9_-]', '', a.id)[:40]}{ext}"
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    if a.provider == "unsplash" and a.extra.get("download_location"):   # required by Unsplash API terms
        try:
            requests.get(a.extra["download_location"], timeout=15,
                         headers={**UA, "Authorization": f"Client-ID {env('UNSPLASH_ACCESS_KEY')}"})
        except Exception:  # noqa: BLE001
            pass
    import time
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(4):
        if a.provider == "wikimedia":
            time.sleep(1.5)                       # Wikimedia rate-limits bursts of downloads
        with requests.get(a.url, headers=UA, stream=True, timeout=(10, 30)) as r:   # never hang a render
            if r.status_code in (429, 503) and attempt < 3:
                time.sleep(min(float(r.headers.get("Retry-After") or 0) or 4 * (attempt + 1), 15))
                continue
            r.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        break
    tmp.replace(dest)
    dest.with_suffix(".json").write_text(json.dumps(asdict(a), ensure_ascii=False), encoding="utf-8")
    return dest


def configured_sources() -> list[str]:
    keyed = {"pexels": "PEXELS_API_KEY", "pixabay": "PIXABAY_API_KEY", "unsplash": "UNSPLASH_ACCESS_KEY"}
    return [n for n in PROVIDERS if n not in keyed or env(keyed[n])]
