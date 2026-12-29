"""Storytelling + edit-planning algorithm. Turns a Story (beats of narration + visual ideas)
into an edit decision list (EDL) that editor.py renders. Same algorithm for 9:16 Shorts/Reels
and 16:9 long YouTube videos; only the pacing parameters differ.

The algorithm
-------------
1. STRUCTURE  check the story has the right shape for its format:
     short: hook (<= 15 words, < 3 s) -> 3-7 value beats -> payoff/cta, 60-150 words (<= 58 s)
     long : cold-open hook -> promise ("by the end you'll know...") -> 3+ chapters, each a
            mini-arc (setup -> journey/detail -> payoff) -> recap -> cta, 6-13 minutes
2. NARRATE    one TTS call per beat with per-word timestamps; beats are laid on one timeline
     with breathing gaps (longer before a new chapter, where a chapter card plays).
3. CUT POINTS every word boundary is a candidate cut, scored by how natural a cut is there:
     sentence end 3.0, clause 1.8, onto an emphasis word 2.5, onto a number 1.2, + pause length;
     with music, candidates within 120 ms of a beat snap onto it (+1.2, downbeat +0.6).
4. SEGMENT    per beat, dynamic programming picks the cuts minimising
     sum(((len - T)/T)^2) - 0.12 * sum(cut scores), with min/max shot length, where the target
     shot length T depends on format, beat role and energy (Shorts ~2 s, hook 1.3 s; long ~4.5 s).
     Visual anchors force a cut exactly where their words are spoken.
5. CAST       each shot gets a visual: anchored ones where anchored, the rest in story order;
     extra shots reuse the same idea as alternates (next stock result, another segment of your
     clip, another camera move), never the same asset within 3 shots. Source priority:
     route map (when a visual names a route) > your own media > licensed stock video >
     licensed stock photo > labelled AI > branded card.
6. TRIM/MOVE  video in-points come from your clip's best segments or spread across a stock clip;
     short clips are slowed (to 0.7x) or looped. Stills get Ken Burns moves that rotate
     (in, pan right, out, pan left; faster on high-energy beats). Mismatched aspect ratios
     are shown whole on a blurred fill instead of being cropped to a sliver.
7. OVERLAYS   Shorts: headline per beat, word-synced captions (2-3 words) with numbers and
     emphasis words highlighted, progress bar. Long: lower-thirds, chapter cards, burned-in
     handle, SRT subtitles and YouTube chapter timestamps.
8. FINISH     (finish.py) per-shot colour correction + one look, transitions chosen per cut,
     synthesised sound effects; narration + music ducked under the voice, -14 LUFS.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from . import library, stock, voice
from .media import concat_wavs, media_duration
from .models import Story
from .settings import CONTENT_DIR, cfg, load_brand

FPS = 30
VIDEOS_DIR = CONTENT_DIR / "videos"
BANNED = ("hidden gem", "paradise", "breathtaking", "bucket list", "wanderlust", "vibes")

FORMATS = {
    "short": {"W": 1080, "H": 1920, "orientation": "portrait", "gap": 0.12, "chapter_gap": 0.0, "tail": 0.35,
              "T": {"hook": 1.3, "cta": 2.4, "_": 2.1}, "min": 0.55, "max": 1.9,
              "words": (60, 150), "beats": (4, 10)},
    "long": {"W": 1920, "H": 1080, "orientation": "landscape", "gap": 0.45, "chapter_gap": 1.8, "tail": 1.5,
             "T": {"hook": 2.6, "promise": 3.4, "recap": 3.2, "cta": 4.0, "_": 4.6}, "min": 0.5, "max": 1.8,
             "words": (800, 1900), "beats": (8, 80)},
}
ENERGY = {"high": 0.72, "mid": 1.0, "low": 1.35}
MOTIONS = ["in", "right", "out", "left"]
# Quality rules for Shorts (the picture comes first: no weak own shots, no repeats, no filler)
MIN_OWN_QUALITY = 4        # library rating 1-5; anything lower is replaced by licensed stock
MAX_USES = {"still": 1, "video": 2}
MAX_CARD_SHARE = 0.15
NO_CARD_BEFORE = 3.0       # seconds
MIN_DISTINCT = 9           # different photos / clips in one Short
ROUTE_MIN = {"short": 3.6, "long": 5.0}   # seconds a route map stays on screen (video_style.route_seconds)


def fmt(name: str) -> dict:
    """Format parameters with brand.yaml `video_style.pacing.<format>` overrides
    (target shot seconds per beat role, min/max shot length factors)."""
    f = {**FORMATS[name], "T": dict(FORMATS[name]["T"])}
    over = cfg(f"video_style.pacing.{name}", {}) or {}
    for role, sec in (over.get("target") or {}).items():
        f["T"]["_" if role == "default" else role] = float(sec)
    for k in ("min", "max"):
        if k in over:
            f[k] = float(over[k])
    return f


def route_min(name: str) -> float:
    return float(cfg(f"video_style.route_seconds.{name}", ROUTE_MIN[name]))


def relpath(p) -> str:
    from .settings import ROOT
    p = Path(p).resolve()
    try:
        return p.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def norm(w: str) -> str:
    """Comparable form of a word: Latin letters, digits, ₹ and Devanagari (Hindi) letters/matras."""
    return re.sub(r"[^a-z0-9₹\u0900-\u0963\u0966-\u097f]", "", w.lower())


def story_dir(sid: str) -> Path:
    return VIDEOS_DIR / sid


def load_story(sid: str) -> Story:
    return Story.model_validate_json((story_dir(sid) / "story.json").read_text(encoding="utf-8"))


def save_story(s: Story, sid: str) -> None:
    story_dir(sid).mkdir(parents=True, exist_ok=True)
    (story_dir(sid) / "story.json").write_text(s.model_dump_json(indent=1, exclude_none=True), encoding="utf-8")


# ------------------------------------------------------------------ 1. structure
def find_phrase(words: list[str], phrase: str) -> int | None:
    target = [norm(w) for w in phrase.split() if norm(w)]
    toks = [norm(w) for w in words]
    for i in range(len(toks) - len(target) + 1):
        if toks[i:i + len(target)] == target:
            return i
    return None


def validate(s: Story, check_length: bool = True) -> list[str]:
    f = fmt(s.format)
    p: list[str] = []
    n = len(s.beats)
    words = sum(len(b.narration.split()) for b in s.beats)
    lo, hi = f["beats"]
    if not lo <= n <= hi:
        p.append(f"{n} beats; {s.format} needs {lo}-{hi}")
    if check_length and not f["words"][0] <= words <= f["words"][1]:
        p.append(f"{words} spoken words; {s.format} needs {f['words'][0]}-{f['words'][1]}")
    if s.beats and s.beats[0].role != "hook":
        p.append("first beat must be role=hook")
    if s.beats and s.beats[-1].role != "cta":
        p.append("last beat must be role=cta")
    if s.format == "short" and s.beats and len(s.beats[0].narration.split()) > 15:
        p.append("hook over 15 words (must land in under 3 seconds)")
    if s.format == "long":
        if s.beats and len(s.beats[0].narration.split()) > 70:
            p.append("cold-open hook over 70 words (keep it under ~25 s)")
        if not any(b.role == "promise" for b in s.beats[:3]):
            p.append("long video needs a 'promise' beat in the first 3 (what the viewer will get)")
        chapters = [b.chapter for b in s.beats if b.chapter]
        if len(dict.fromkeys(chapters)) < 3:
            p.append("long video needs at least 3 chapters (YouTube chapters need 3+)")
        for c in dict.fromkeys(chapters):
            if len(c) > 40:
                p.append(f"chapter title over 40 chars: {c}")
    for i, b in enumerate(s.beats, 1):
        if not b.visuals:
            p.append(f"beat {i} has no visuals")
        if b.onscreen and len(b.onscreen) > 40:
            p.append(f"beat {i} onscreen over 40 chars")
        if b.tag and len(b.tag) > 14:
            p.append(f"beat {i} tag over 14 chars")
        ws = b.narration.split()
        for e in b.emphasis:
            if find_phrase(ws, e) is None:
                p.append(f"beat {i} emphasis '{e}' not in its narration")
        for v in b.visuals:
            if not (v.media_id or v.query or v.ai_image_prompt or v.route):
                p.append(f"beat {i} has a visual with no media_id/query/ai_image_prompt/route")
            if v.route is not None and not 2 <= len(v.route) <= 8:
                p.append(f"beat {i}: a route needs 2-8 stops")
            if v.anchor and find_phrase(ws, v.anchor) is None:
                p.append(f"beat {i} anchor '{v.anchor}' not in its narration")
            if v.media_id:
                it = library.get(v.media_id)
                if not it:
                    p.append(f"beat {i} media {v.media_id} not in library")
                elif it["status"] != "ready":
                    p.append(f"beat {i} media {v.media_id} not described yet")
    if len(s.title) > 90:
        p.append("title over 90 chars")
    if not 3 <= len(s.hashtags) <= 5 or any(not h.startswith("#") for h in s.hashtags):
        p.append("need 3-5 hashtags starting with #")
    text = " ".join([s.title, s.yt_description, s.ig_caption or ""] + [b.narration for b in s.beats]).lower()
    p += [f"banned phrase: {w}" for w in BANNED if w in text]
    return p


# ------------------------------------------------------------------ 2. narrate
def narrate(s: Story, build: Path, allow_silent: bool) -> tuple[list[dict], list[tuple[str, float]], Path, float, bool]:
    f = fmt(s.format)
    beats, chapters, wavs, pads, silent = [], [], [], [], False
    t, prev_ch = 0.0, None
    voice.use_format(s.format)
    for i, b in enumerate(s.beats):
        ch_gap = 0.0
        if s.format == "long" and b.chapter and b.chapter != prev_ch:
            if i > 0:
                ch_gap = f["chapter_gap"]
                if pads:
                    pads[-1] += ch_gap
            chapters.append((b.chapter, t))
            prev_ch = b.chapter
        card_start = t
        t += ch_gap
        wav = build / f"vo_{i:02d}.wav"
        secs, words, was_silent = voice.synthesize_timed(b.narration, wav, allow_silent=allow_silent)
        silent = silent or was_silent
        after = f["tail"] if i == len(s.beats) - 1 else f["gap"]
        beats.append({"i": i, "start": t, "speech_end": t + secs, "end": t + secs + after,
                      "card": (card_start, t) if ch_gap else None,
                      "words": [(w, t + a, t + e) for w, a, e in words]})
        wavs.append(wav)
        pads.append(after)
        t += secs + after
    if s.format == "long" and (not chapters or chapters[0][1] > 0):
        chapters.insert(0, ("Intro", 0.0))
    voice_wav = build / "voice.wav"
    concat_wavs(wavs, pads, voice_wav)
    return beats, chapters, voice_wav, t, silent


# ------------------------------------------------------------------ 3. cut candidates
def cut_candidates(words: list, emphasis: set[str], grid: dict | None) -> list[tuple[float, float]]:
    beats_t = grid.get("beats", []) if grid else []
    down = set(grid.get("downbeats", [])) if grid else set()
    out = []
    for k in range(1, len(words)):
        pw, ps, pe = words[k - 1]
        w, ws, we = words[k]
        t = max(pe, ws - 0.05)
        sc = 0.3
        if pw[-1] in ".!?":
            sc = 3.0
        elif pw[-1] in ",;:—-":
            sc = 1.8
        if norm(w) in emphasis:
            sc += 2.5
        elif re.search(r"[0-9₹]", w):
            sc += 1.2
        sc += min(max(ws - pe, 0), 0.4) * 4
        if beats_t:
            nb = min(beats_t, key=lambda b: abs(b - t))
            if abs(nb - t) <= 0.12:
                t, sc = nb, sc + 1.2 + (0.6 if nb in down else 0)
        out.append((round(t, 3), sc))
    return out


# ------------------------------------------------------------------ 4. segment
def segment(a: float, b: float, cands: list[tuple[float, float]], T: float, mn: float, mx: float) -> list[tuple[float, float]]:
    """Dynamic programming over candidate cuts: shots close to T, cuts on natural points."""
    lo, hi = mn * T, mx * T
    if b - a <= hi:
        if b - a < 2 * lo:
            return [(a, b)]
    pts = [(a, 0.0)] + [(t, s) for t, s in cands if a + lo <= t <= b - lo] + [(b, 0.0)]
    n = len(pts)
    cost, prev = [math.inf] * n, [-1] * n
    cost[0] = 0.0
    for j in range(1, n):
        for i in range(j - 1, -1, -1):
            L = pts[j][0] - pts[i][0]
            if L > hi:
                break
            if L < lo or cost[i] == math.inf:
                continue
            c = cost[i] + ((L - T) / T) ** 2 - (0.12 * pts[j][1] if j < n - 1 else 0)
            if c < cost[j]:
                cost[j], prev[j] = c, i
    if cost[-1] == math.inf:  # no feasible path (sparse words): equal split
        k = max(1, round((b - a) / T))
        return [(a + (b - a) * i / k, a + (b - a) * (i + 1) / k) for i in range(k)]
    out, j = [], n - 1
    while j > 0:
        out.append((pts[prev[j]][0], pts[j][0]))
        j = prev[j]
    return out[::-1]


# ------------------------------------------------------------------ 5/6. cast + trim
class Caster:
    def __init__(self, s: Story, offline: bool, build: Path):
        self.s, self.f, self.offline, self.build = s, fmt(s.format), offline, build
        self.recent: list[str] = []
        self.used: dict[str, int] = {}
        self.credits: dict[str, str] = {}
        self.ai_used = False
        self.ai_video_used = False   # AI clips from the library (e.g. made in Kling)
        self.motion_i = 0

    def _motion(self, energy: str) -> str:
        m = MOTIONS[self.motion_i % len(MOTIONS)]
        self.motion_i += 1
        return ("fast_" if energy == "high" else "") + m

    def _fit(self, w: int, h: int) -> bool:
        if not w or not h:
            return False
        frame = self.f["W"] / self.f["H"]
        return max(frame, w / h) / min(frame, w / h) > 1.6

    def _note(self, key: str):
        self.recent = (self.recent + [key])[-3:]
        self.used[key] = self.used.get(key, 0) + 1

    def _spent(self, key: str, kind: str) -> bool:
        """Shorts only: this picture has been shown enough, or was on screen just now."""
        return self.s.format == "short" and (self.used.get(key, 0) >= MAX_USES[kind] or key in self.recent[-1:])

    def _video_in(self, dur: float, L: float, k: int, segs: list[dict] | None) -> tuple[float, float, bool]:
        """in-point, speed, loop"""
        if segs:
            seg = segs[k % len(segs)]
            start = seg["start"] + (k // len(segs)) * L
            if start + L <= dur:
                return round(start, 2), 1.0, False
        if dur >= L + 0.3:
            span = max(dur - L - 0.15, 0.0)
            start = (dur * 0.15 + k * L * 1.05) % (span + 1e-6) if span > 0 else 0.0
            return round(min(start, span), 2), 1.0, False
        if dur >= L * 0.7:
            return 0.0, round(dur / L, 3), False
        return 0.0, 1.0, True

    def own(self, mid: str, L: float, k: int, energy: str) -> dict | None:
        it = library.get(mid)
        if not it or it["status"] != "ready":
            return None
        if self.s.format == "short":
            kind = "still" if it["kind"] == "photo" else "video"
            if (it.get("quality") or 0) < MIN_OWN_QUALITY or self._spent(f"own:{mid}", kind):
                return None
        try:
            path = library.fetch_original(it)
        except Exception as e:  # noqa: BLE001
            print(f"  own media {mid} unavailable here ({str(e)[:60]})")
            return None
        key = f"own:{mid}"
        self._note(key)
        base = {"path": str(path), "key": key, "fit": self._fit(it["width"], it["height"]), "credit": None}
        if it.get("ai_generated"):
            self.ai_video_used = True
            base["ai_clip"] = True
        if it["kind"] == "photo":
            return {**base, "type": "still", "motion": self._motion(energy)}
        start, speed, loop = self._video_in(it["duration"], L, k, it.get("best_segments"))
        return {**base, "type": "video", "in": start, "speed": speed, "loop": loop}

    def stock(self, q: str, prefer: str, L: float, k: int, energy: str) -> dict | None:
        if self.offline:
            return None
        kinds = ["video", "photo"] if self.s.format == "short" or prefer in ("video", "any") else ["photo", "video"]
        for kind in kinds:
            res = stock.search(q, kind=kind, orientation=self.f["orientation"], min_duration=L,
                               long_edge=max(self.f["W"], self.f["H"]))
            # fresh assets first, then least-used; never one of the last 3 shots if avoidable
            fresh = sorted(res, key=lambda a: (a.key in self.recent, self.used.get(a.key, 0), -a.score)) if res else []
            fresh = [a for a in fresh if not self._spent(a.key, "still" if a.kind == "photo" else "video")]
            for a in fresh[:6]:
                try:
                    path = stock.download(a)
                except Exception as e:  # noqa: BLE001
                    print(f"  download failed {a.key}: {str(e)[:60]}")
                    continue
                reuse = self.used.get(a.key, 0)
                self._note(a.key)
                self.credits[a.key] = a.credit()
                base = {"path": str(path), "key": a.key, "fit": self._fit(a.width, a.height), "credit": a.credit()}
                if a.kind == "photo":
                    return {**base, "type": "still", "motion": self._motion(energy)}
                dur = a.duration or media_duration(path)
                start, speed, loop = self._video_in(dur, L, reuse, None)
                return {**base, "type": "video", "in": start, "speed": speed, "loop": loop}
            if kind == "video":
                # If every licensed clip misses, try Pexels' direct endpoint then Higgsfield image-to-video.
                from . import broll
                used_pexels = {int(x.split(":", 1)[1]) for x in self.used if x.startswith("pexels:") and x.split(":", 1)[1].isdigit()}
                clip = broll.find_clip(q, self.build, used_pexels)
                if clip:
                    is_ai = clip.name.startswith("hf_ai_")
                    key = ("ai-video:" if is_ai else "pexels:") + (clip.stem.replace("broll_", "") if not is_ai else clip.stem)
                    self._note(key)
                    if is_ai:
                        self.ai_video_used = True
                    return {"path": str(clip), "key": key, "fit": False, "credit": None,
                            "type": "video", "in": 0.0, "speed": 1.0, "loop": True, "ai_clip": is_ai, "ai": is_ai}
        return None

    def ai(self, prompt: str, energy: str) -> dict | None:
        from . import aiimage
        p = aiimage.try_generate(prompt, "9:16" if self.f["orientation"] == "portrait" else "16:9")
        if not p:
            return None
        self.ai_used = True
        self._note(f"ai:{p.name}")
        return {"type": "still", "path": str(p), "key": f"ai:{p.name}", "fit": False, "motion": self._motion(energy),
                "ai": True, "credit": None}

    def route_map(self, v, L: float, k: int) -> dict | None:
        """Animated route map clip (first use draws the route; alternates show it finished)."""
        from . import routemap
        try:
            m = routemap.render(v.route, self.f["W"], self.f["H"], L + 0.1, v.route_mode, animate=(k == 0))
        except Exception as e:  # noqa: BLE001 - fall back to the visual's other sources
            print(f"  route map {' -> '.join(v.route)} skipped: {str(e)[:80]}")
            return None
        key = f"map:{m['path'].name}"
        self._note(key)
        self.credits[key] = m["credit"]
        return {"type": "video", "path": str(m["path"]), "key": key, "fit": False, "in": 0.0, "speed": 1.0,
                "loop": False, "graphic": True, "credit": m["credit"], "sfx": m["sfx"]}

    def cast(self, v, L: float, k: int, beat) -> dict:
        src = None
        if v is not None:
            if v.route and len(v.route) >= 2 and (k == 0 or self.s.format != "short"):
                src = self.route_map(v, L, k)
            if not src and v.media_id:
                src = self.own(v.media_id, L, k, beat.energy)
            if not src and v.query:
                src = self.stock(v.query, v.prefer, L, k, beat.energy)
            if not src and v.ai_image_prompt:
                src = self.ai(v.ai_image_prompt, beat.energy)
        if not src and self.s.format == "short":
            # more footage of the same beat, then of the hook, before giving up
            for alt in [*beat.visuals, *self.s.beats[0].visuals]:
                if alt.query:
                    src = self.stock(alt.query, alt.prefer, L, k, beat.energy)
                if src:
                    break
        if not src:  # last resort: branded card showing the beat's key words
            ghost = beat.tag or beat.onscreen or self.s.title
            ghost = ghost if len(ghost) <= 22 else ghost[:22].rsplit(" ", 1)[0]
            src = {"type": "card", "ghost": ghost, "key": "card",
                   "motion": self._motion("low"), "credit": None}
        src.setdefault("ai", False)
        return src


# ------------------------------------------------------------------ quality gate
def quality_problems(edl: dict) -> list[str]:
    """Why a Short is too weak to queue ([] = good enough). Long videos are not checked."""
    if edl["format"] != "short":
        return []
    cards = [x for x in edl["shots"] if x["type"] == "card"]
    share = sum(x["end"] - x["start"] for x in cards) / edl["total"]
    pictures = {x["key"] for x in edl["shots"] if x["type"] != "card" and not str(x["key"]).startswith("map:")}
    p = []
    if share > MAX_CARD_SHARE:
        p.append(f"text cards fill {share:.0%} of the video (limit {MAX_CARD_SHARE:.0%})")
    if any(x["start"] < NO_CARD_BEFORE for x in cards):
        p.append(f"a text card shows in the first {NO_CARD_BEFORE:.0f} seconds")
    if len(pictures) < MIN_DISTINCT:
        p.append(f"only {len(pictures)} different photos/clips (need {MIN_DISTINCT})")
    return p


# ------------------------------------------------------------------ 7. overlays + subtitles
def caption_chunks(words: list, emphasis: set[str], end: float, max_words: int = 3) -> list[dict]:
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or w[0][-1] in ".,!?;:":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    out = []
    for i, c in enumerate(chunks):
        a = c[0][1]
        b = chunks[i + 1][0][1] if i + 1 < len(chunks) else min(c[-1][2] + 0.3, end)
        out.append({"type": "caption", "start": round(a, 3), "end": round(max(b, a + 0.2), 3),
                    "words": [[w, bool(re.search(r"[0-9₹]", w) or norm(w) in emphasis)] for w, _, _ in c]})
    return out


def subtitles(beats: list[dict]) -> list[tuple[float, float, str]]:
    subs = []
    for bt in beats:
        cur = []
        for w in bt["words"]:
            cur.append(w)
            if len(cur) >= 9 or (w[0][-1] in ".!?" and len(cur) >= 3):
                subs.append((cur[0][1], cur[-1][2] + 0.15, " ".join(x[0] for x in cur)))
                cur = []
        if cur:
            subs.append((cur[0][1], cur[-1][2] + 0.15, " ".join(x[0] for x in cur)))
    return [(a, min(b, subs[i + 1][0] - 0.02) if i + 1 < len(subs) else b, txt) for i, (a, b, txt) in enumerate(subs)]


def srt(subs: list) -> str:
    def ts(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "".join(f"{i}\n{ts(a)} --> {ts(b)}\n{txt}\n\n" for i, (a, b, txt) in enumerate(subs, 1))


def chapter_text(chapters: list[tuple[str, float]]) -> str:
    return "\n".join(f"{int(t // 60)}:{int(t % 60):02d} {name}" for name, t in chapters)


# ------------------------------------------------------------------ the planner
def plan(s: Story, sid: str, allow_silent: bool = False, offline: bool = False) -> dict:
    from . import music
    f = fmt(s.format)
    build = story_dir(sid) / "_build"
    build.mkdir(parents=True, exist_ok=True)

    beats, chapters, voice_wav, total, silent = narrate(s, build, allow_silent)
    track = music.pick(s.music, sid)
    grid = music.beat_grid(track, total) if track else None
    if track is None and load_brand().get("music", {}).get("generate", True):
        from . import musicgen
        mood = "calm" if s.format == "long" else "upbeat"
        track = build / f"music_{mood}.wav"
        info = musicgen.generate(track, sid, mood)
        grid = musicgen.grid(info["bpm"], total)
        print(f"  music: generated {info['mood']} loop in {info['key']}, {info['bpm']:.0f} BPM")

    caster = Caster(s, offline, build)
    shots, overlays = [], []
    n = len(s.beats)
    for bt, b in zip(beats, s.beats):
        emph = {norm(w) for e in b.emphasis for w in e.split()}
        T = f["T"].get(b.role, f["T"]["_"]) * ENERGY[b.energy]
        if bt["card"]:  # chapter card shot during the pause before a new chapter
            ca, cb = bt["card"]
            idx = [c[0] for c in chapters if c[0] != "Intro"].index(b.chapter) + 1
            shots.append({"start": ca, "end": cb, "type": "chapter", "title": b.chapter, "num": idx,
                          "beat": bt["i"], "key": "chapter", "ai": False, "credit": None})

        # forced cuts at anchors -> pieces of the beat, each optionally owned by a visual
        ws = [w[0] for w in bt["words"]]
        anchors = []
        for vi, v in enumerate(b.visuals):
            if v.anchor:
                k = find_phrase(ws, v.anchor)
                if k is not None and k > 0:
                    anchors.append((max(bt["words"][k - 1][2], bt["words"][k][1] - 0.05), vi))
                elif k == 0:
                    anchors.append((bt["start"], vi))
        anchors.sort()
        # pieces of the beat: (start, owning visual). The piece before the first anchor has no owner.
        bounds: list[tuple[float, int | None]] = [(bt["start"], None)]
        for t, vi in anchors:
            if t <= bt["start"] + 0.05:
                bounds[0] = (bt["start"], vi)          # anchor on the first word owns the opening
            elif t - bounds[-1][0] >= 0.4 and bt["end"] - t >= 0.4:
                bounds.append((t, vi))
        free = [vi for vi, v in enumerate(b.visuals) if not v.anchor] or list(range(len(b.visuals)))
        cands = cut_candidates(bt["words"], emph, grid)
        uses: dict[int, int] = {}
        free_i = 0
        for pi, (pa, owner) in enumerate(bounds):
            pb = bounds[pi + 1][0] if pi + 1 < len(bounds) else bt["end"]
            segs = segment(pa, pb, cands, T, f["min"], f["max"])
            j = 0
            while j < len(segs):
                a, c = segs[j]
                j += 1
                if owner is not None:
                    vi = owner
                elif b.visuals:
                    vi = free[free_i % len(free)]
                    free_i += 1
                else:
                    vi = None
                if vi is not None and b.visuals[vi].route and uses.get(vi, 0) == 0:
                    # a route map needs time to draw itself: give it one longer shot
                    while c - a < route_min(s.format) and j < len(segs):
                        c = segs[j][1]
                        j += 1
                k = uses.get(vi, 0) if vi is not None else 0
                if vi is not None:
                    uses[vi] = k + 1
                src = caster.cast(b.visuals[vi] if vi is not None else None, c - a, k, b)
                shots.append({"start": round(a, 3), "end": round(c, 3), "beat": bt["i"],
                              "energy": b.energy, "role": b.role, **src})

        # overlays
        if s.format == "short":
            overlays.append({"type": "frame", "start": bt["start"] if bt["i"] else 0.0, "end": bt["end"],
                             "tag": b.tag, "onscreen": b.onscreen, "progress": round((bt["i"] + 1) / n * 100)})
            overlays += caption_chunks(bt["words"], emph, bt["end"])
        elif b.onscreen:
            overlays.append({"type": "lower", "start": round(bt["start"] + 0.3, 3),
                             "end": round(min(bt["start"] + 5.0, bt["end"]), 3), "tag": b.tag, "onscreen": b.onscreen})

    # make the timeline gap-free and frame-exact
    shots.sort(key=lambda x: x["start"])
    shots[0]["start"] = 0.0
    for a, b2 in zip(shots, shots[1:]):
        a["end"] = b2["start"]
    shots[-1]["end"] = total
    for sh in shots:
        sh["f0"], sh["f1"] = round(sh["start"] * FPS), round(sh["end"] * FPS)
    shots = [sh for sh in shots if sh["f1"] > sh["f0"]]
    for sh in shots:
        if sh.get("path"):
            sh["path"] = relpath(sh["path"])
    if s.format == "long":  # fades around chapter cards, open and close
        for i, sh in enumerate(shots):
            if sh["type"] == "chapter":
                sh["fade_in"] = sh["fade_out"] = 0.3
                if i:
                    shots[i - 1]["fade_out"] = 0.35
                if i + 1 < len(shots):
                    shots[i + 1]["fade_in"] = 0.35
        shots[0]["fade_in"] = 0.5
        shots[-1]["fade_out"] = 1.0
        overlays.append({"type": "watermark", "start": 0.0, "end": total})

    edl = {
        "id": sid, "format": s.format, "W": f["W"], "H": f["H"], "fps": FPS, "total": round(total, 3),
        "frames": shots[-1]["f1"], "voice": relpath(voice_wav), "silent": silent,
        "music": relpath(track) if track else None, "bpm": grid["bpm"] if grid else None,
        "shots": shots, "overlays": overlays, "chapters": chapters,
        "credits": sorted(set(caster.credits.values())), "ai_used": caster.ai_used,
        "ai_video_used": caster.ai_video_used,
    }
    d = story_dir(sid)
    (d / "edl.json").write_text(json.dumps(edl, indent=1, ensure_ascii=False), encoding="utf-8")
    if s.format == "long":
        (d / f"{sid}.srt").write_text(srt(subtitles(beats)), encoding="utf-8")
    (d / "description.txt").write_text(description(s, edl), encoding="utf-8")
    return edl


def ai_note(edl: dict) -> str:
    """Disclosure line for captions/descriptions ('' if no AI visuals were used)."""
    clips, ill = edl.get("ai_video_used"), edl.get("ai_used")
    if clips and ill:
        return "Some clips and illustrations in this video are AI-generated."
    if clips:
        return "Some clips in this video are AI-generated."
    if ill:
        return "Some visuals are AI-generated illustrations."
    return ""


def description(s: Story, edl: dict) -> str:
    links = load_brand().get("links", {})
    parts = [s.yt_description.strip()]
    if s.format == "long" and len(edl["chapters"]) >= 3:
        parts.append("Chapters\n" + chapter_text(edl["chapters"]))
    note = ai_note(edl)
    if note:
        parts.append(note)
    if links.get("instagram"):
        parts.append(f"Plans, costs and maps on Instagram: {links['instagram']}")
    if edl["credits"]:
        parts.append("Footage and photo credits\n" + "\n".join(edl["credits"]))
    parts.append(" ".join(s.hashtags) + (" #Shorts" if s.format == "short" else ""))
    return "\n\n".join(parts)
