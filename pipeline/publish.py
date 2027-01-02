"""Instagram Graph API publisher (official API only - no browser automation).

Carousel flow:
  1. POST /{ig-user-id}/media  (one call per slide, is_carousel_item=true)  -> child container ids
  2. POST /{ig-user-id}/media  (media_type=CAROUSEL, children=..., caption)  -> carousel container id
  3. wait until container status_code == FINISHED
  4. POST /{ig-user-id}/media_publish (creation_id)                          -> media id
Story flow: POST /media (media_type=STORIES, image_url) -> wait -> media_publish
Reel flow:  POST /media (media_type=REELS, upload_type=resumable) -> POST the file to
            rupload.facebook.com (no public hosting needed) -> wait -> media_publish

Carousel images must be publicly reachable: MEDIA_BASE_URL/posts/<id>/slide_01.png
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

from .settings import cfg, POSTS_DIR, env, env_bool, load_brand

GRAPH = "https://graph.facebook.com"


class IG:
    def __init__(self) -> None:
        self.user_id = env("IG_USER_ID", required=True)
        self.token = env("IG_ACCESS_TOKEN", required=True)
        self.ver = env("GRAPH_API_VERSION", cfg("services.graph_api_version", "v21.0"))
        self.media_base = env("MEDIA_BASE_URL").rstrip("/")  # only carousels/stories need it

    # ---- low level ----
    def _post(self, path: str, **data) -> dict:
        data["access_token"] = self.token
        r = requests.post(f"{GRAPH}/{self.ver}/{path}", data=data, timeout=60)
        if r.status_code >= 400:
            raise RuntimeError(f"Graph API error {r.status_code}: {r.text}")
        return r.json()

    def _get(self, path: str, **params) -> dict:
        params["access_token"] = self.token
        r = requests.get(f"{GRAPH}/{self.ver}/{path}", params=params, timeout=60)
        if r.status_code >= 400:
            raise RuntimeError(f"Graph API error {r.status_code}: {r.text}")
        return r.json()

    def _wait_ready(self, container_id: str, timeout_s: int = 180) -> None:
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            st = self._get(container_id, fields="status_code,status")
            code = st.get("status_code")
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"container {container_id} failed: {st}")
            time.sleep(5)
        raise TimeoutError(f"container {container_id} not ready after {timeout_s}s")

    # ---- public ----
    def slide_url(self, pid: str, i: int) -> str:
        if not self.media_base:
            raise SystemExit("MEDIA_BASE_URL is not set (see .env.example)")
        return f"{self.media_base}/posts/{pid}/slide_{i:02d}.png"

    def story_url(self, pid: str) -> str:
        """The 9:16 story frame if one was rendered, else slide 1 (Instagram crops it)."""
        from .settings import CONTENT_DIR
        if (CONTENT_DIR / "posts" / pid / "story.png").exists():
            return f"{self.media_base}/posts/{pid}/story.png"
        return self.slide_url(pid, 1)

    def verify_media_public(self, pid: str, n: int) -> None:
        for i in range(1, n + 1):
            url = self.slide_url(pid, i)
            for wait in (5, 15, 45, 0):   # GitHub sometimes answers 503 / 429 for a short while
                r = requests.head(url, timeout=30, allow_redirects=True)
                if r.status_code == 200 or not wait or (r.status_code < 500 and r.status_code != 429):
                    break
                time.sleep(wait)
            if r.status_code != 200:
                raise RuntimeError(f"Slide not publicly reachable ({r.status_code}): {url}\n"
                                   "Push the rendered PNGs to the public repo / host first.")

    def publish_carousel(self, pid: str, caption: str, alt_text: str = "") -> str:
        n = len(list((POSTS_DIR / pid).glob("slide_*.png")))
        if n < 2:
            raise RuntimeError(f"{pid}: need at least 2 rendered slides, found {n}")
        self.verify_media_public(pid, n)
        children = []
        for i in range(1, n + 1):
            kwargs = {"image_url": self.slide_url(pid, i), "is_carousel_item": "true"}
            if i == 1 and alt_text:
                kwargs["alt_text"] = alt_text[:1000]
            children.append(self._post(f"{self.user_id}/media", **kwargs)["id"])
        for cid in children:
            self._wait_ready(cid)
        carousel = self._post(
            f"{self.user_id}/media", media_type="CAROUSEL", children=",".join(children), caption=caption[:2200]
        )["id"]
        self._wait_ready(carousel)
        return self._post(f"{self.user_id}/media_publish", creation_id=carousel)["id"]

    def search_music(self, query: str = "") -> list[dict]:
        """Instagram Audio API: music licensed for third-party use (trending when query is empty)."""
        params = {"audio_type": "music", "user_id": self.user_id}
        if query:
            params["search_query"] = query
        return self._get("ig_audio", **params).get("audio", [])

    def pick_music(self, seconds: float, seed: str, trending_only: bool = False) -> dict | None:
        """A track from Instagram's library that fits the Reel: travel-mood searches first, then
        trending; long enough to cover the video; varied between Reels (seeded by the video id).
        trending_only: use only Instagram's trending music list (empty search query)."""
        import hashlib
        cfg = load_brand().get("instagram_music", {})
        queries = list(cfg.get("search", [])) + ([""] if cfg.get("allow_trending", True) else [])
        h = int(hashlib.sha1(seed.encode()).hexdigest(), 16)
        order = queries[h % max(1, len(queries)):] + queries[:h % max(1, len(queries))]
        if trending_only:
            order = [""]
        for q in order:
            try:
                found = [a for a in self.search_music(q)
                         if a.get("audio_id") and (a.get("duration_in_ms") or 0) >= seconds * 1000]
            except Exception as e:  # noqa: BLE001
                print(f"  music search '{q}' failed: {e}")
                continue
            if found:
                top = found[: max(1, int(cfg.get("pick_from_top", 5)))]
                return top[h % len(top)]
        return None

    def publish_reel(self, video: Path, caption: str, audio: dict | None = None) -> str:
        """Upload a local MP4 as a Reel (also shown in the feed) and publish it. `audio` =
        {"audio_id", "audio_volume", "video_volume"} attaches a track from Instagram's library."""
        size = video.stat().st_size
        extra = {"audio_configuration": json.dumps(audio)} if audio else {}
        cid = self._post(f"{self.user_id}/media", media_type="REELS", upload_type="resumable",
                         caption=caption[:2200], share_to_feed="true", **extra)["id"]
        with open(video, "rb") as fh:
            r = requests.post(f"https://rupload.facebook.com/ig-api-upload/{self.ver}/{cid}",
                              headers={"Authorization": f"OAuth {self.token}", "offset": "0",
                                       "file_size": str(size)}, data=fh, timeout=900)
        if r.status_code >= 400:
            raise RuntimeError(f"Reel upload failed {r.status_code}: {r.text}")
        self._wait_ready(cid, timeout_s=900)
        return self._post(f"{self.user_id}/media_publish", creation_id=cid)["id"]

    def publish_story_image(self, image_url: str) -> str:
        cid = self._post(f"{self.user_id}/media", media_type="STORIES", image_url=image_url)["id"]
        self._wait_ready(cid)
        return self._post(f"{self.user_id}/media_publish", creation_id=cid)["id"]

    def media_insights(self, media_id: str) -> dict:
        metrics = "reach,saved,shares,likes,comments,total_interactions"
        data = self._get(f"{media_id}/insights", metric=metrics).get("data", [])
        return {m["name"]: (m.get("values") or [{}])[0].get("value", 0) for m in data}

    def account_insights(self, days: int = 7) -> dict:
        since = int(time.time()) - days * 86400
        out: dict = {}
        try:
            d = self._get(f"{self.user_id}/insights", metric="reach", period="day", since=since).get("data", [])
            out["reach_daily"] = [v["value"] for v in d[0].get("values", [])] if d else []
        except Exception as e:  # noqa: BLE001
            out["reach_error"] = str(e)
        try:
            prof = self._get(self.user_id, fields="followers_count,media_count,username")
            out.update(prof)
        except Exception as e:  # noqa: BLE001
            out["profile_error"] = str(e)
        return out


def story_repost_enabled() -> bool:
    return env_bool("STORY_REPOST", True)
