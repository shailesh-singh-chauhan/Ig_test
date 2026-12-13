"""Animated route maps: "Shimla -> Narkanda -> Reckong Peo -> Kaza" drawn on screen.

A story visual with `route: [...]` becomes a short animated clip: the route line draws itself
with a glowing head, each stop pops in with its name (and a tick sound) as the line reaches it,
then a summary chip shows the distance and drive time. Same brand colours as the rest of the
video. Clean, stylised map with no country or state borders on purpose: no tile licensing, and
no risk of publishing a wrong border of India.

Data, all free:
  * place coordinates: config/geocache.json first (committed, so it fills up over time),
    else OpenStreetMap Nominatim (1 request/second, cached).
  * road routes: the public OSRM server gives the real road line, distance and time (cached);
    if it fails, or for trains and flights, a smooth approximate line with "~" distances.
  Attribution "Map data © OpenStreetMap contributors" is drawn on the map and added to credits.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .media import ffmpeg_exe
from .settings import CONFIG_DIR, ROOT, cfg, load_brand

GEOCACHE = CONFIG_DIR / "geocache.json"
CACHE_DIR = ROOT / "media" / "cache" / "maps"
UA = {"User-Agent": "india-travel-ig/1.0 (route map animation; low volume, cached)"}
OSM_CREDIT = "Map data © OpenStreetMap contributors (ODbL)"
FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
_last_nominatim = 0.0


# ------------------------------------------------------------------ data
def _font(size: int) -> ImageFont.ImageFont:
    for p in [*(cfg("fonts", []) or []), *FONT_PATHS]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def _load_geocache() -> dict:
    return json.loads(GEOCACHE.read_text(encoding="utf-8")) if GEOCACHE.exists() else {}


def geocode(name: str) -> tuple[float, float]:
    """(lat, lon) for a place in India. Cached in config/geocache.json."""
    global _last_nominatim
    cache = _load_geocache()
    key = name.strip().lower()
    if key in cache:
        return cache[key]["lat"], cache[key]["lon"]
    wait = 1.1 - (time.time() - _last_nominatim)
    if wait > 0:
        time.sleep(wait)
    _last_nominatim = time.time()
    r = requests.get(cfg("services.nominatim_url", "https://nominatim.openstreetmap.org/search"), headers=UA, timeout=20,
                     params={"q": name, "countrycodes": cfg("region.country_code", "in"), "format": "json", "limit": 1})
    r.raise_for_status()
    res = r.json()
    if not res:
        raise LookupError(f"place not found: {name}")
    lat, lon = float(res[0]["lat"]), float(res[0]["lon"])
    cache[key] = {"lat": round(lat, 5), "lon": round(lon, 5), "source": "nominatim"}
    GEOCACHE.write_text(json.dumps(dict(sorted(cache.items())), indent=1, ensure_ascii=False), encoding="utf-8")
    return lat, lon


def haversine(a, b) -> float:
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dl, dp = math.radians(lo2 - lo1), p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _curve(a, b, bend: float, n: int = 40) -> list[tuple[float, float]]:
    """Smooth arc a->b (lat, lon), bent sideways by `bend` x length."""
    (la1, lo1), (la2, lo2) = a, b
    mx, my = (lo1 + lo2) / 2, (la1 + la2) / 2
    dx, dy = lo2 - lo1, la2 - la1
    cx, cy = mx - dy * bend, my + dx * bend
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * lo1 + 2 * (1 - t) * t * cx + t * t * lo2
        y = (1 - t) ** 2 * la1 + 2 * (1 - t) * t * cy + t * t * la2
        pts.append((y, x))
    return pts


def route_geometry(stops: list[tuple[float, float]], mode: str) -> dict:
    """{'line': [(lat, lon)...], 'stop_idx': [...], 'km': float, 'hours': float|None, 'exact': bool}"""
    if mode == "road":
        key = hashlib.sha1(json.dumps(stops).encode()).hexdigest()[:16]
        cf = CACHE_DIR / f"osrm_{key}.json"
        try:
            if cf.exists():
                data = json.loads(cf.read_text())
            else:
                coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in stops)
                osrm = cfg("services.osrm_url", "https://router.project-osrm.org").rstrip("/")
                r = requests.get(f"{osrm}/route/v1/driving/{coords}", headers=UA, timeout=25,
                                 params={"overview": "simplified", "geometries": "geojson", "steps": "false"})
                r.raise_for_status()
                data = r.json()
                if data.get("code") != "Ok":
                    raise RuntimeError(data.get("code"))
                cf.parent.mkdir(parents=True, exist_ok=True)
                cf.write_text(json.dumps(data))
            rt = data["routes"][0]
            line = [(lat, lon) for lon, lat in rt["geometry"]["coordinates"]]
            stop_idx = [min(range(len(line)), key=lambda i: (line[i][0] - s[0]) ** 2 + (line[i][1] - s[1]) ** 2)
                        for s in stops]
            stop_idx[0], stop_idx[-1] = 0, len(line) - 1
            for i in range(1, len(stop_idx)):           # keep stops in order along the line
                stop_idx[i] = max(stop_idx[i], stop_idx[i - 1])
            return {"line": line, "stop_idx": stop_idx, "km": rt["distance"] / 1000,
                    "hours": rt["duration"] / 3600, "exact": True}
        except Exception as e:  # noqa: BLE001
            print(f"  route: OSRM unavailable ({str(e)[:50]}), drawing an approximate line")
    bend = 0.22 if mode == "flight" else 0.08
    line, stop_idx, km = [stops[0]], [0], 0.0
    for i, (a, b) in enumerate(zip(stops, stops[1:])):
        seg = _curve(a, b, bend if i % 2 == 0 else -bend)
        line += seg[1:]
        stop_idx.append(len(line) - 1)
        km += haversine(a, b) * (1.0 if mode == "flight" else 1.3)
    return {"line": line, "stop_idx": stop_idx, "km": km, "hours": None, "exact": False}


# ------------------------------------------------------------------ drawing
def _hex(c: str, a: int = 255) -> tuple[int, int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a


def _ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


class Projector:
    def __init__(self, pts: list[tuple[float, float]], W: int, H: int, portrait: bool):
        lat0 = sum(p[0] for p in pts) / len(pts)
        self.k = math.cos(math.radians(lat0))
        xs = [p[1] * self.k for p in pts]
        ys = [-p[0] for p in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        span = max(x1 - x0, y1 - y0, 0.35)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        x0, x1 = min(x0, cx - span * 0.2), max(x1, cx + span * 0.2)
        y0, y1 = min(y0, cy - span * 0.2), max(y1, cy + span * 0.2)
        ax0, ax1, ay0, ay1 = ((0.13, 0.87, 0.27, 0.74) if portrait else (0.10, 0.90, 0.14, 0.80))
        aw, ah = (ax1 - ax0) * W, (ay1 - ay0) * H
        self.s = min(aw / (x1 - x0), ah / (y1 - y0))
        self.ox = ax0 * W + (aw - (x1 - x0) * self.s) / 2 - x0 * self.s
        self.oy = ay0 * H + (ah - (y1 - y0) * self.s) / 2 - y0 * self.s
        self.c = (W / 2, (ay0 + ay1) / 2 * H)

    def __call__(self, lat: float, lon: float, zoom: float = 1.0) -> tuple[float, float]:
        x = lon * self.k * self.s + self.ox
        y = -lat * self.s + self.oy
        return self.c[0] + (x - self.c[0]) * zoom, self.c[1] + (y - self.c[1]) * zoom


def _base(W: int, H: int, theme: dict, proj: Projector, deg_step: float) -> Image.Image:
    """Gradient background, faint graticule and a dot grid."""
    top, bot = np.array(_hex(theme["bg_from"])[:3]), np.array(_hex(theme["bg_to"])[:3])
    g = np.linspace(0, 1, H)[:, None]
    arr = (top * (1 - g) + bot * g)[:, None, :].repeat(W, axis=1).astype(np.uint8)
    im = Image.fromarray(arr, "RGB").convert("RGBA")
    lay = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(lay)
    grid = _hex(theme["muted"], 22)
    lat_c = (proj.c[1] - proj.oy) / -proj.s
    lon_c = (proj.c[0] - proj.ox) / (proj.s * proj.k)
    for i in range(-40, 41):
        lat = round(lat_c / deg_step) * deg_step + i * deg_step
        y = proj(lat, lon_c)[1]
        if 0 <= y <= H:
            d.line([(0, y), (W, y)], fill=grid, width=1)
        lon = round(lon_c / deg_step) * deg_step + i * deg_step
        x = proj(lat_c, lon)[0]
        if 0 <= x <= W:
            d.line([(x, 0), (x, H)], fill=grid, width=1)
    dot = _hex(theme["muted"], 16)
    step = max(W, H) // 48
    for y in range(step // 2, H, step):
        for x in range(step // 2, W, step):
            d.point((x, y), fill=dot)
    # vignette
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse((-W * 0.35, -H * 0.2, W * 1.35, H * 1.2), fill=255)
    v = v.filter(ImageFilter.GaussianBlur(max(W, H) // 8))
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 150))
    im = Image.alpha_composite(im, lay)
    return Image.composite(im, Image.alpha_composite(im, dark), v)


def _label(d: ImageDraw.ImageDraw, xy, text: str, font, W: int, H: int, fg, bg, scale: float, side: str):
    if scale <= 0.01:
        return
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    tw, th = r - l, b - t
    pad = int(th * 0.45)
    x, y = xy
    off = int(th * 0.9)
    bx0 = x + off if side == "r" else x - off - tw - 2 * pad
    by0 = y - th / 2 - pad
    bx0 = min(max(bx0, 12), W - tw - 2 * pad - 12)
    a = int(255 * min(scale, 1))
    d.rounded_rectangle((bx0, by0, bx0 + tw + 2 * pad, by0 + th + 2 * pad), radius=pad, fill=bg[:3] + (int(bg[3] * a / 255),))
    d.text((bx0 + pad - l, by0 + pad - t), text, font=font, fill=fg[:3] + (a,))


def render(places: list[str], W: int, H: int, seconds: float, mode: str = "road", animate: bool = True) -> dict:
    """Render the map clip. Returns {'path', 'credit', 'sfx': [{'t', 'kind'}], 'km', 'hours'}."""
    brand = load_brand()
    theme = brand["carousel"]["theme"]
    stops = [tuple(geocode(p)) for p in places]
    geo = route_geometry(stops, mode)
    portrait = H > W
    proj = Projector(geo["line"], W, H, portrait)
    span_deg = max(max(p[0] for p in geo["line"]) - min(p[0] for p in geo["line"]),
                   max(p[1] for p in geo["line"]) - min(p[1] for p in geo["line"]), 0.3)
    deg_step = 0.25 if span_deg < 2 else 0.5 if span_deg < 5 else 1.0 if span_deg < 12 else 2.0

    key = hashlib.sha1(json.dumps([places, W, H, round(seconds, 2), mode, animate, theme]).encode()).hexdigest()[:14]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out = CACHE_DIR / f"route_{key}.mp4"

    # cumulative length along the line, to animate at constant speed
    pts0 = [proj(*p) for p in geo["line"]]
    seg = [math.dist(a, b) for a, b in zip(pts0, pts0[1:])]
    cum = np.concatenate([[0], np.cumsum(seg)])
    total_len = float(cum[-1]) or 1.0
    stop_frac = [float(cum[i]) / total_len for i in geo["stop_idx"]]

    fps = 30
    n = max(int(round(seconds * fps)), 1)
    draw_end = 0.68 * seconds if animate else 0.0
    sfx = []
    if animate:
        sfx.append({"t": 0.0, "kind": "whoosh"})
        for i, f in enumerate(stop_frac):
            sfx.append({"t": round(0.15 + _inv_ease(f) * (draw_end - 0.15), 3), "kind": "tick"})

    base = _base(W, H, theme, proj, deg_step)
    acc, txt, muted = _hex(theme["accent"]), _hex(theme["text"]), _hex(theme["muted"])
    fs = int((W if portrait else H) * (0.034 if portrait else 0.036))
    f_lab, f_chip, f_small = _font(fs), _font(int(fs * 1.05)), _font(max(int(fs * 0.48), 12))
    lw = max(int(min(W, H) * 0.0075), 4)
    names = [p.split(",")[0].strip() for p in places]
    km = geo["km"]
    dist = f"{'' if geo['exact'] else '~'}{round(km, -1) if km >= 100 else round(km):.0f} km"
    how = {"road": "by road", "train": "by train", "flight": "by air"}[mode]
    # distance only: routing engines badly underestimate hill-road times (Shimla -> Kaza is
    # 12+ h, OSRM says under 8), so real durations belong in the narration, checked by a human
    chip = f"{names[0]} → {names[-1]}   ·   {dist} {how}"

    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
           "-pix_fmt", "yuv420p", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for fi in range(n):
            t = fi / fps
            zoom = 1.0 + 0.06 * (t / max(seconds, 0.1))
            p = 1.0 if not animate else _ease((t - 0.15) / max(draw_end - 0.15, 0.1))
            pts = [proj(*q, zoom=zoom) for q in geo["line"]]
            frame = base.copy()
            lay = Image.new("RGBA", (W, H))
            d = ImageDraw.Draw(lay)
            # whole route, faint and dashed, so viewers see where we're heading
            for a, b in list(zip(pts, pts[1:]))[::2]:
                d.line([a, b], fill=muted[:3] + (70,), width=max(lw // 2, 2))
            # drawn part
            target = p * total_len
            k = int(np.searchsorted(cum, target, side="right"))
            drawn = pts[:k]
            if k < len(pts) and k > 0:
                a, b = pts[k - 1], pts[k]
                r = (target - cum[k - 1]) / max(cum[k] - cum[k - 1], 1e-6)
                drawn = drawn + [(a[0] + (b[0] - a[0]) * r, a[1] + (b[1] - a[1]) * r)]
            if len(drawn) >= 2:
                glow = Image.new("RGBA", (W, H))
                ImageDraw.Draw(glow).line(drawn, fill=acc[:3] + (150,), width=lw * 4, joint="curve")
                lay = Image.alpha_composite(lay, glow.filter(ImageFilter.GaussianBlur(lw * 2)))
                d = ImageDraw.Draw(lay)
                if mode == "train":
                    for i2, (a, b) in enumerate(zip(drawn, drawn[1:])):
                        d.line([a, b], fill=acc if i2 % 2 == 0 else txt, width=lw)
                else:
                    d.line(drawn, fill=acc, width=lw, joint="curve")
            # stops
            for i, (sf, idx) in enumerate(zip(stop_frac, geo["stop_idx"])):
                x, y = pts[idx]
                reached = p >= sf - 1e-6
                if not reached:
                    d.ellipse((x - lw, y - lw, x + lw, y + lw), outline=muted[:3] + (120,), width=2)
                    continue
                t_hit = 0.15 + _inv_ease(sf) * (draw_end - 0.15) if animate else 0.0
                pop = min(max((t - t_hit) / 0.22, 0), 1) if animate else 1.0
                sc = 1 + 0.35 * math.sin(math.pi * pop) if pop < 1 else 1.0
                r = lw * 1.9 * sc
                d.ellipse((x - r, y - r, x + r, y + r), fill=txt, outline=acc, width=max(lw // 2, 3))
                side = "r" if x < W * 0.62 else "l"
                _label(d, (x, y), names[i], f_lab, W, H, txt, (10, 14, 26, 200), pop, side)
            # moving head
            if animate and 0 < p < 1 and drawn:
                hx, hy = drawn[-1]
                pulse = 1 + 0.25 * math.sin(t * 14)
                r = lw * 2.2 * pulse
                d.ellipse((hx - r * 1.8, hy - r * 1.8, hx + r * 1.8, hy + r * 1.8), fill=acc[:3] + (60,))
                d.ellipse((hx - r, hy - r, hx + r, hy + r), fill=txt)
            # summary chip
            ca = 1.0 if not animate else min(max((t - draw_end - 0.1) / 0.35, 0), 1)
            if ca > 0:
                l, tt, rr, bb = d.textbbox((0, 0), chip, font=f_chip)
                tw, th = rr - l, bb - tt
                pad = int(th * 0.6)
                cx = (W - tw) / 2
                cy = H * (0.80 if portrait else 0.86) + (1 - ca) * 30
                d.rounded_rectangle((cx - pad, cy - pad, cx + tw + pad, cy + th + pad), radius=pad,
                                    fill=acc[:3] + (int(235 * ca),))
                d.text((cx - l, cy - tt), chip, font=f_chip, fill=(17, 17, 17, int(255 * ca)))
            d.text((int(W * 0.03), int(H * 0.975) - f_small.size), OSM_CREDIT + ("" if geo["exact"] else "  ·  approximate route"),
                   font=f_small, fill=muted[:3] + (150,))
            frame = Image.alpha_composite(frame, lay).convert("RGB")
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="replace")
        proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("route map encode failed: " + err[-500:])
    return {"path": out, "credit": OSM_CREDIT, "sfx": sfx, "km": km, "hours": geo["hours"], "exact": geo["exact"]}


def _inv_ease(y: float) -> float:
    """Inverse of _ease on [0, 1] (bisection; used to time stop sounds)."""
    lo, hi = 0.0, 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if _ease(mid) < y:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
