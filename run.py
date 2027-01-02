#!/usr/bin/env python
"""India-travel Instagram pipeline - command line.

  python run.py plan                 trend scan + Claude picks this week's topics
  python run.py generate [--plan W]  write + render carousels for the plan -> approval queue
  python run.py week                 plan + generate in one go (what the weekly workflow runs)
  python run.py review               show pending posts
  python run.py approve <id|all>     approve post(s)
  python run.py reject <id> [note]   reject a post
  python run.py publish [--dry-run]  publish the next approved post (requires PUBLISHING_ENABLED=true)
  python run.py analytics            pull insights + Claude summary (weekly workflow)
  python run.py render <id>          re-render one post's PNGs (after editing post.json)
  python run.py demo                 offline: render a sample carousel without any API keys

Agent-driven mode (no Anthropic API key; a Claude Code routine writes the JSON files itself):
  python run.py trends               collect trend signals -> content/trends/<date>.json (no key needed)
  python run.py context              print everything the planning agent needs (brand, signals, recent plans, analytics)
  python run.py validate <id>        validate content/posts/<id>/post.json against the Carousel schema
  python run.py enqueue              render + queue every post.json that has no slides yet
  python run.py analytics --collect-only   pull insights JSON only; the agent writes summary_<date>.md

Shorts / Reels / YouTube:
  python run.py short-validate <id>          check content/shorts/<id>/short.json
  python run.py short-render <id|all> [--allow-silent]   render MP4(s) and queue them as pending
  python run.py short-review                 list pending Shorts
  python run.py short-approve <id|all>       approve Short(s)
  python run.py reel-drafts                  build review packs with captions + recommended time (never uploads)
  python run.py short-publish [--dry-run]    upload the next approved Short (requires PUBLISHING_ENABLED=true)
  python run.py short-demo                   offline: render a sample Short (silent narration, no keys)
  python run.py youtube-auth                 one-time OAuth on a personal computer -> YT_REFRESH_TOKEN
  python run.py writer-check                 which AI writes in API mode (WRITER=openai|claude|gemini) + a test request
  python run.py stories                      API mode: write this week's Shorts + long video scripts for the plan
  python run.py seasons-due                  is the learned seasonal calendar due for its monthly refresh?
  python run.py seasons-context              evidence for the refresh (search data by month, our best places, schema)
  python run.py seasons-validate             check config/seasons.json after writing it
  python run.py seasons-refresh [--force]    API mode: the writer (Gemini/Claude) refreshes config/seasons.json
  python run.py ig-token-setup               one-time: Instagram Page token that does not expire -> IG_* secrets
  python run.py ig-token-check               fail (and alert) if the Instagram token is invalid or expiring

Alerts:
  python run.py status [--notify]            items waiting for approval, days with nothing approved
  python run.py notify "<text>" [--with-run] send a Telegram message (TELEGRAM_* secrets) + Actions summary

Story videos (one storytelling engine for 9:16 Shorts/Reels and 16:9 long YouTube videos):
  python run.py stock-search "<query>" [--kind video|photo] [--orientation portrait|landscape]
                                             search all licensed sources, ranked
  python run.py story-validate <id>          check content/videos/<id>/story.json
  python run.py story-plan <id> [--allow-silent] [--offline]    narrate + build the edit (edl.json), print shots
  python run.py story-render <id> [--allow-silent] [--offline]  plan + render the MP4
  python run.py story-render all             render every new story and queue it (Shorts -> Shorts queue, long -> long queue)
  python run.py story-demo short|long [--offline]               render a demo story (silent narration)
  python run.py long-review | long-approve <id|all> | long-publish [--dry-run]   long YouTube videos

Your own photos and videos:
  python run.py media-ingest [--local-only]  pull new files from media/inbox and the Drive folder into the library
  python run.py media-pending                list new items with thumbnails to look at
  python run.py media-describe <id> '<json>' record what an item shows (description, location, tags, quality 1-5,
                                             best_segments [{start,end}], has_people) -> status ready
  python run.py media-list                   show the whole library
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from datetime import date

from pipeline import approval
from pipeline.settings import POSTS_DIR, cfg, env_bool


def cmd_plan(_a):
    from pipeline.plan import make_plan
    plan = make_plan()
    print(f"Plan for week of {plan.week_of}\n{plan.summary}\n")
    for t in plan.topics:
        print(f"  [{t.pillar}] {t.title}  ({t.slug})\n      why now: {t.why_now}")


def cmd_generate(a):
    from pipeline.generate import generate_carousel, post_id, save_carousel
    from pipeline.plan import load_plan
    from pipeline.render import render_pngs
    plan = load_plan(a.plan)
    if not plan:
        sys.exit("No plan found. Run `python run.py plan` first.")
    slots = approval.next_slots(len(plan.topics))
    auto = env_bool("AUTO_APPROVE", False)
    for topic, when in zip(plan.topics, slots):
        pid = post_id(topic.slug, when)
        if (POSTS_DIR / pid / "post.json").exists():
            print(f"skip {pid} (exists)")
            continue
        print(f"generating {pid} ...")
        car = generate_carousel(topic)
        save_carousel(car, pid)
        pngs = render_pngs(car, pid)
        approval.add(pid, car.pillar, car.hook, len(pngs), when, notes=car.fact_check_notes[:200])
        if auto:
            approval.set_status(pid, "approved")
        print(f"  {len(pngs)} slides -> content/posts/{pid}/  scheduled {when}  "
              f"{'(auto-approved)' if auto else '(pending review)'}")
        if car.fact_check_notes:
            print(f"  check: {car.fact_check_notes}")


def cmd_week(a):
    cmd_plan(a)
    a.plan = None
    cmd_generate(a)


def cmd_review(_a):
    rows = [r for r in approval.all_rows() if r["status"] == "pending"]
    if not rows:
        print("Nothing pending.")
        return
    for r in rows:
        print(f"{r['id']}\n  {r['scheduled_for']}  [{r['pillar']}]  {r['hook']}")
        if r.get("notes"):
            print(f"  fact-check: {r['notes']}")
        print(f"  slides: content/posts/{r['id']}/slide_01.png ...  caption: content/posts/{r['id']}/caption.txt")


def cmd_approve(a):
    if a.id == "all":
        for r in approval.all_rows():
            if r["status"] == "pending":
                approval.set_status(r["id"], "approved")
                print(f"approved {r['id']}")
    else:
        print("approved" if approval.set_status(a.id, "approved") else "not found")


def cmd_reject(a):
    print("rejected" if approval.set_status(a.id, "rejected", notes=a.note or "") else "not found")


def cmd_style_list(_a):
    from pipeline import styles
    for st in styles.all_styles():
        print(f"{st.slug:24} {st.cover} / {st.slide} / {st.cta}, grade {st.grade}, updated {st.updated}")
        print(f"{'':24} {st.summary}")
        if st.use_for:
            print(f"{'':24} use for: {st.use_for}")


def cmd_style_validate(a):
    from pipeline import styles
    bad = 0
    for p in ([styles.path(a.slug)] if a.slug != "all" else sorted(styles.STYLES_DIR.glob("*.json"))):
        try:
            st = styles.StyleSpec.model_validate_json(p.read_text(encoding="utf-8"))
            problems = []
            if st.grade not in styles.GRADES: problems.append(f"grade must be one of {list(styles.GRADES)}")
            for k, f in st.fonts.items():
                if not (styles.FONTS / f).exists(): problems.append(f"font {k}={f} not in assets/fonts")
            for k, v in st.palette.model_dump().items():
                lo = -1 if k == "warmth" else 0
                if len(v) != 2 or not lo <= v[0] <= v[1] <= 1: problems.append(f"palette.{k} must be [low, high] in {lo}..1")
            if st.slug != p.stem: problems.append("slug must match the file name")
        except Exception as e:  # noqa: BLE001
            problems = [str(e)[:300]]
        print(f"{'OK' if not problems else 'INVALID'} {p.stem}" + "".join(f"\n  - {x}" for x in problems))
        bad += bool(problems)
    if bad:
        sys.exit(1)


def cmd_style_pick(a):
    """Rank the owner's photos for a style (best fit first, near-duplicates removed)."""
    from pipeline import styles
    for r in styles.rank_library(styles.load(a.slug), a.place or "", a.min_quality)[:a.n]:
        print(f"{r['id']}  fit {r['score']:.2f}  used {r['used']}  {r['location'][:30]:30} {r['description'][:80]}")


def cmd_style_preview(a):
    """Render a styled post locally (stock photos need network) so its slides can be checked."""
    from pipeline.generate import load_carousel
    from pipeline.render import render_pngs
    for p in render_pngs(load_carousel(a.id), a.id):
        print(p)


def cmd_publish_window(a):
    """Which formats should go out now (per config/posting_schedule.json). Writes GitHub step outputs."""
    import os
    from pipeline import schedule
    res = {f: (True if a.all else schedule.due_now(f)) for f in schedule.FORMATS}
    res["any"] = any(res.values())
    lines = [f"{k}={'true' if v else 'false'}" for k, v in res.items()]
    print("\n".join(lines))
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def cmd_schedule(_a):
    from datetime import datetime
    from pipeline import schedule
    s = schedule.load()
    if not s:
        print(f"No posting schedule yet: everything posts at {cfg('posting.time_ist', '18:30')} IST. "
              "Run: python agents/best_time/agent.py")
        return
    print(f"Posting schedule (IST), updated {s.get('updated')}, from: {', '.join(s.get('sources', []))}")
    today = schedule.DAYS[datetime.now(schedule.IST).weekday()]
    for d, v in s["days"].items():
        print(f"  {d}{' (today)' if d == today else '':9} carousel {v['carousel']}  reel {v['reel']}  long {v['long']}")


def cmd_publish(a):
    from pipeline.settings import env_bool
    if not a.dry_run and not env_bool("PUBLISHING_ENABLED", False):
        print("Publishing is disabled (PUBLISHING_ENABLED is not true). Nothing was uploaded.")
        return
    from pipeline.generate import load_carousel
    from pipeline.publish import IG, story_repost_enabled
    row = approval.due_for_publish()
    if not row:
        print(f"Nothing approved and due on {date.today()}.")
        return
    pid = row["id"]
    car = load_carousel(pid)
    from pipeline.render import ai_disclosure, uses_ai
    from pipeline.affiliate import instagram_line
    bio = instagram_line()
    from pipeline.settings import POSTS_DIR
    cf = POSTS_DIR / pid / "photo_credit.txt"
    credits = ""
    if cf.exists():   # licensed stock (e.g. CC BY) must be credited
        lines = [ln.split(" http")[0].strip() for ln in cf.read_text(encoding="utf-8").splitlines() if ln.strip()]
        credits = "Photo credits: " + "; ".join(lines) if lines else ""
    caption = (car.caption.strip() + (f"\n\n{ai_disclosure()}" if uses_ai(car, pid) else "")
               + (f"\n\n{credits}" if credits else "") + (f"\n\n{bio}" if bio else "")
               + "\n.\n.\n.\n" + " ".join(car.hashtags))
    if a.dry_run:
        print(f"DRY RUN would publish {pid}\n--- caption ---\n{caption}")
        return
    ig = IG()
    media_id = ig.publish_carousel(pid, caption, car.alt_text)
    approval.mark_published(pid, media_id)
    print(f"published {pid} -> media {media_id}")
    if story_repost_enabled():
        try:
            sid = ig.publish_story_image(ig.story_url(pid))
            print(f"story posted -> {sid}")
        except Exception as e:  # noqa: BLE001
            print(f"story repost failed (post itself is live): {e}")


def cmd_analytics(a):
    from pipeline import writer
    from pipeline.analytics import collect, summarize
    data = collect()
    if a.auto and not writer.available():
        a.collect_only = True   # no writer key: a Claude Code routine writes the summary instead
    if a.collect_only:
        print(f"saved content/analytics/insights_{data['as_of']}.json with {len(data['posts'])} posts; "
              "write content/analytics/summary_<date>.md from it")
        return
    print(summarize(data))


def cmd_render(a):
    from pipeline.generate import load_carousel
    from pipeline.render import render_pngs
    pngs = render_pngs(load_carousel(a.id), a.id)
    print(f"rendered {len(pngs)} slides for {a.id}")


def cmd_demo(_a):
    """Offline smoke test: no Claude, no Instagram. Renders a sample carousel."""
    from pipeline.models import Carousel, Slide
    from pipeline.generate import save_carousel
    from pipeline.render import render_pngs
    car = Carousel(
        slug="demo-spiti-4-days", pillar="itinerary",
        hook="4 days in Spiti for under 12k",
        slides=[
            Slide(kind="cover", title="4 days in Spiti for under ₹12,000", body="Shimla side, shared taxis, homestays. Real numbers inside."),
            Slide(kind="content", tag="DAY 1", title="Shimla → Reckong Peo", bullets=["HRTC bus 6 am, ~₹450", "9-10 hours, sit left side", "Stay: Kalpa, ₹800 homestay"]),
            Slide(kind="content", tag="DAY 2", title="Kalpa → Nako → Tabo", bullets=["Shared taxi ₹600-800", "Nako lake stop, 30 min", "Tabo monastery, 1,000+ years old"]),
            Slide(kind="content", tag="DAY 3", title="Tabo → Dhankar → Kaza", body="Dhankar fort monastery is the best 1-hour stop on the route. Kaza homestays ₹700-1,200."),
            Slide(kind="content", tag="COST", title="Where the ₹12k goes", bullets=["Transport ₹3,800", "Stay 3 nights ₹2,700", "Food ₹2,400", "Permits + buffer ₹1,500"]),
            Slide(kind="content", tag="WHEN", title="June to September only", body="Shimla side opens around May. October onwards buses get cancelled without notice."),
            Slide(kind="cta", title="Save this for your Spiti plan", body="Which side would you enter from: Shimla or Manali? Tell me below.", bullets=[]),
        ],
        caption="4 days in Spiti for under ₹12,000.\n\nThe Shimla side is slower but cheaper and you acclimatise properly...\n\nSave this, you will not find the bus timings when you need them.",
        hashtags=["#indiatravel", "#incredibleindia", "#travelindia", "#spiti", "#spitivalley", "#himachal", "#kaza", "#budgettravelindia", "#kinnaur", "#tabo", "#himalayas", "#roadtripindia"],
        alt_text="Carousel with a 4-day budget itinerary for Spiti Valley from Shimla.",
        photo_query="Spiti valley monastery", fact_check_notes="Bus fare and permit costs are 2025 estimates.",
    )
    pid = "demo-spiti"
    save_carousel(car, pid)
    pngs = render_pngs(car, pid)
    print(f"rendered {len(pngs)} slides -> content/posts/{pid}/")


def cmd_trends(_a):
    from pipeline.trends import collect
    s = collect()
    print(f"saved content/trends/{s['collected_on']}.json  reddit={len(s['reddit'])} searches={len(s.get('searches', []))} "
          f"youtube_top={len(s.get('youtube_top', []))} gtrends={len(s['google_trends'])} errors={s['errors']}")


def cmd_context(_a):
    """Everything a planning agent needs, in one dump."""
    import json
    from pipeline.plan import recent_slugs, week_start
    from pipeline.settings import load_brand
    from pipeline.trends import collect, load_latest
    from pipeline.models import WeeklyPlan, Carousel, ShortScript
    brand = load_brand()
    signals = load_latest() or collect()
    print("=== WEEK OF ===", week_start(date.today()).isoformat())
    print("=== BRAND (config/brand.yaml) ===")
    print(json.dumps({k: brand[k] for k in ("handle", "name", "niche", "audience", "voice", "video_language", "video_voice", "pillars", "posting", "hashtags") if k in brand}, indent=1, ensure_ascii=False))
    print("=== SEASONAL ===", json.dumps(signals["seasonal"], ensure_ascii=False))
    print("=== REDDIT TOP THIS WEEK ===")
    for r in sorted(signals["reddit"], key=lambda x: -x["score"])[:40]:
        print(f"  [{r['score']}] {r['title']}  ({r['source']})")
    print("=== WHAT PEOPLE SEARCH (Google / YouTube autocomplete for seasonal places) ===")
    for x in signals.get("searches", [])[:40]:
        print(f"  [{x['source']}] {x['query']}: {'; '.join(x['suggestions'])}")
    print("=== MOST-VIEWED INDIA TRAVEL VIDEOS, LAST 14 DAYS (YouTube) ===")
    for v in signals.get("youtube_top", [])[:20]:
        print(f"  {v['title']}  ({v['channel']}, {v['published']})")
    print("=== GOOGLE TRENDS (travel-ish) ===")
    for g in signals["google_trends"][:20]:
        print(f"  {g['title']} {g.get('traffic','')}")
    perf = signals.get("performance") or {}
    print("=== WHAT WORKS FOR US (pillar weights: 0.5 = average; places from our best content) ===")
    print(json.dumps({"pillar_weights": perf.get("pillar_weights"), "top_places": perf.get("top_places")}, ensure_ascii=False))
    print("=== SEASONAL CALENDAR ===", f"last refreshed {perf.get('calendar_last_updated') or 'never'}",
          "- REFRESH DUE (see CLAUDE.md step 1b)" if perf.get("calendar_refresh_due") else "")
    print("=== OUR LATEST ANALYTICS SUMMARY ===")
    print(signals.get("own_analytics_summary") or "(none yet)")
    print("=== RECENTLY COVERED SLUGS (do not repeat) ===", ", ".join(recent_slugs()) or "(none)")
    print("=== NEXT POSTING SLOTS ===", ", ".join(d.isoformat() for d in approval.next_slots(int(brand["posting"]["posts_per_week"]))))
    print("=== NEXT SHORTS SLOTS ===", ", ".join(d.isoformat() for d in approval.SHORTS.next_slots(int(brand["shorts"]["per_week"]))))
    print("=== NEXT LONG VIDEO SLOTS ===", ", ".join(d.isoformat() for d in approval.LONG.next_slots(int(brand.get("long_video", {}).get("per_week", 1)))))
    print("=== SHORTS RULES ===", json.dumps({k: brand["shorts"][k] for k in ("per_week", "max_seconds", "min_words", "max_words")}))
    from pipeline import library
    lib = library.summary()
    print(f"=== MEDIA LIBRARY: {len(lib)} ready, {len(library.pending())} awaiting description ===")
    print(json.dumps(lib, ensure_ascii=False) if lib else "(empty: use AI illustrations sparingly and stock as fallback)")
    print("=== JSON SCHEMAS ===")
    print("WeeklyPlan:", json.dumps(WeeklyPlan.model_json_schema()))
    print("Carousel:", json.dumps(Carousel.model_json_schema()))
    from pipeline.models import Story
    print("Story:", json.dumps(Story.model_json_schema()))


def cmd_validate(a):
    from pipeline.generate import load_carousel
    from pipeline.settings import load_brand
    c = load_brand()["carousel"]
    car = load_carousel(a.id)
    problems = []
    n = len(car.slides)
    if not (c["min_slides"] <= n <= c["max_slides"]):
        problems.append(f"{n} slides; need {c['min_slides']}-{c['max_slides']}")
    if car.slides[0].kind != "cover": problems.append("slide 1 must be kind=cover")
    if car.slides[-1].kind != "cta": problems.append("last slide must be kind=cta")
    if car.layout in ("gallery", "styled"):
        from pipeline import library, styles
        slug = car.style or ("split-letters-moody" if car.layout == "gallery" else "")
        if not slug or not styles.path(slug).exists():
            problems.append(f"style '{slug}' not found (python run.py style-list)")
        else:
            st = styles.load(slug)
            if st.cover == "split_letters":
                word = (car.cover_word or "").strip()
                if not 3 <= len(word) <= 8 or not word.isalpha():
                    problems.append("cover_word must be 3-8 letters")
                elif len(car.cover_photo_ids) + len(car.cover_stock_queries) < len(word):
                    problems.append(f"need {len(word)} cover photos (cover_photo_ids + cover_stock_queries)")
                if car.cover_words and len(car.cover_words) != len(word):
                    problems.append("cover_words must have one entry per cover letter")
            for i, s in enumerate(car.slides, 1):
                if s.kind == "cta" and st.cta == "solid_text":
                    continue
                if s.kind == "cover" and st.cover == "split_letters":
                    continue
                if not (s.photo_id or s.stock_query):
                    problems.append(f"slide {i} needs a photo_id or stock_query")
                if st.slide == "diptych" and s.kind == "photo" and not (s.photo_id_2 or s.stock_query_2):
                    problems.append(f"slide {i}: diptych needs photo_id_2 or stock_query_2")
            for pid_ in list(car.cover_photo_ids) + [x for s in car.slides for x in (s.photo_id, s.photo_id_2) if x]:
                if not library.get(pid_): problems.append(f"photo {pid_} not in the library")
    for i, s in enumerate(car.slides, 1):
        if len(s.title) > 60: problems.append(f"slide {i} title > 60 chars")
        if s.body and len(s.body) > 200: problems.append(f"slide {i} body > 200 chars")
        for b in s.bullets:
            if len(b) > 70: problems.append(f"slide {i} bullet > 70 chars: {b[:30]}...")
    from pipeline import library
    for i, s in enumerate(car.slides, 1):
        if s.kind == "photo" and not (s.photo_id or s.ai_image_prompt or (car.layout != "guide" and s.stock_query)):
            problems.append(f"slide {i} is kind=photo but has no photo_id or ai_image_prompt")
        if s.photo_id:
            it = library.get(s.photo_id)
            if not it: problems.append(f"slide {i} photo_id {s.photo_id} not in the library")
            elif it["kind"] != "photo": problems.append(f"slide {i} {s.photo_id} is a video; slides need photos")
            elif it["status"] != "ready": problems.append(f"slide {i} {s.photo_id} not described yet")
    if len(car.caption) > 1500: problems.append("caption > 1500 chars")
    if "#" in car.caption: problems.append("hashtags must not be inside caption")
    if len(car.hashtags) < 10: problems.append(f"only {len(car.hashtags)} hashtags")
    if problems:
        print(f"INVALID {a.id}:"); [print("  -", p) for p in problems]; sys.exit(1)
    print(f"OK {a.id}: {n} slides, {len(car.hashtags)} hashtags")


def cmd_enqueue(_a):
    """Render + queue every content/posts/<id>/post.json that has no slides yet."""
    from pipeline.generate import load_carousel, save_carousel
    from pipeline.render import render_pngs
    auto = env_bool("AUTO_APPROVE", False)
    # posts marked with a .rerender file get fresh slides (e.g. after a design change), keeping their queue row
    for d in sorted(POSTS_DIR.glob("*/.rerender")):
        pid = d.parent.name
        row = next((r for r in approval.CAROUSELS.all_rows() if r["id"] == pid), None)
        if row and row["status"] == "published":
            d.unlink(); continue
        car = load_carousel(pid)
        pngs = render_pngs(car, pid)
        for old in d.parent.glob("slide_*.png"):
            if old not in pngs:
                old.unlink()
        d.unlink()
        if row:
            from pipeline.review_manifest import add as manifest_add
            manifest_add("carousel", pid, car.hook, row["scheduled_for"])
        print(f"{pid}: re-rendered {len(pngs)} slides")
    todo = sorted(d for d in POSTS_DIR.iterdir() if (d / "post.json").exists() and not list(d.glob("slide_*.png")))
    if not todo:
        print("nothing to enqueue"); return
    slots = approval.next_slots(len(todo))
    for d, when in zip(todo, slots):
        pid = d.name
        car = load_carousel(pid)
        save_carousel(car, pid)  # (re)writes caption.txt
        pngs = render_pngs(car, pid)
        approval.add(pid, car.pillar, car.hook, len(pngs), when, notes=car.fact_check_notes[:200])
        if auto: approval.set_status(pid, "approved")
        from pipeline.review_manifest import add as manifest_add
        manifest_add("carousel", pid, car.hook, when.isoformat())
        print(f"{pid}: {len(pngs)} slides, scheduled {when}{' (auto-approved)' if auto else ''}")

# ------------------------------------------------------------------ Media library
def cmd_media_ingest(a):
    from pipeline import library
    new = library.ingest(local_only=a.local_only)
    print(f"{len(new)} new item(s); {len(library.pending())} awaiting description")


def cmd_media_pending(_a):
    from pipeline import library
    items = library.pending()
    if not items:
        print("nothing to describe"); return
    for it in items:
        extra = f" {it['duration']} s, thumbs at {it['thumb_times']} s" if it["kind"] == "video" else ""
        extra += "  AI CLIP" if it.get("ai_generated") else ""
        print(f"{it['id']}  {it['kind']} {it['orientation']} {it['width']}x{it['height']}{extra}  "
              f"file={it.get('filename')} taken={it.get('taken')}")
        for t in it["thumbs"]:
            print(f"    view: {t}")


def cmd_media_describe(a):
    import json
    from pipeline import library
    it = library.describe(a.id, json.loads(a.json))
    print(f"OK {it['id']} ready: {it.get('location')} q{it.get('quality')}")


def cmd_media_list(_a):
    from pipeline import library
    for it in library.load_catalog():
        print(f"{it['id']}  {it['status']:5} {it['kind']:5} {it.get('orientation',''):9} q{it.get('quality','-')} "
              f"used {len(it['used_in'])}x  {it.get('location') or it.get('filename','')}"
              f"{'  [AI clip]' if it.get('ai_generated') else ''}")


# ------------------------------------------------------------------ Shorts
def _short_ids(arg: str) -> list[str]:
    from pipeline.settings import SHORTS_DIR
    if arg != "all":
        return [arg]
    return sorted(d.name for d in SHORTS_DIR.iterdir()
                  if (d / "short.json").exists() and not d.name.startswith("demo-")
                  and not approval.SHORTS.has(d.name))


def cmd_short_validate(a):
    from pipeline.shorts import load_short, validate
    s = load_short(a.id)
    problems = validate(s)
    words = sum(len(sc.voiceover.split()) for sc in s.scenes)
    if problems:
        print(f"INVALID {a.id}:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print(f"OK {a.id}: {len(s.scenes)} scenes, {words} words (~{words / 2.6:.0f} s)")


def cmd_short_render(a):
    from pipeline.settings import SHORTS_DIR
    from pipeline.shorts import load_short, render_short, validate
    ids = _short_ids(a.id)
    rendered_list = SHORTS_DIR / ".rendered"
    rendered_list.write_text("", encoding="utf-8")
    if not ids:
        print("no new Shorts to render")
        return
    slots = approval.SHORTS.next_slots(len(ids))
    for sid, when in zip(ids, slots):
        s = load_short(sid)
        problems = validate(s)
        if problems:
            print(f"skip {sid}: invalid ({'; '.join(problems)})")
            continue
        print(f"rendering {sid} ...")
        mp4, secs, silent = render_short(s, sid, allow_silent=a.allow_silent)
        from pipeline import editor
        editor.short_thumbnail(s.title, s.scenes[0].onscreen if s.scenes else None,
                               s.scenes[0].tag if s.scenes else None,
                               mp4, SHORTS_DIR / sid / f"{sid}_thumb.jpg")
        size = mp4.stat().st_size / 1e6
        print(f"  {mp4.relative_to(SHORTS_DIR.parent.parent)}  {secs:.1f} s  {size:.1f} MB{'  (SILENT preview)' if silent else ''}")
        if silent:
            continue  # previews never enter the queue
        approval.SHORTS.add(sid, s.pillar, s.title, len(s.scenes), when, notes=s.fact_check_notes[:200])
        from pipeline.review_manifest import add as manifest_add
        manifest_add("reel", sid, s.title, when.isoformat())
        with open(rendered_list, "a", encoding="utf-8") as fh:
            fh.write(sid + "\n")
        print(f"  queued for {when} (pending review)")


def cmd_short_review(_a):
    rows = [r for r in approval.SHORTS.all_rows() if r["status"] == "pending"]
    if not rows:
        print("No Shorts pending.")
    for r in rows:
        print(f"{r['id']}\n  {r['scheduled_for']}  [{r['pillar']}]  {r['hook']}")
        if r.get("notes"):
            print(f"  fact-check: {r['notes']}")


def cmd_short_approve(a):
    for r in approval.SHORTS.all_rows():
        if r["status"] == "pending" and a.id in ("all", r["id"]):
            approval.SHORTS.set_status(r["id"], "approved")
            print(f"approved {r['id']}")


def _ensure_video(sid: str, release: str = "shorts-media", extra: tuple = ()):
    """Rendered files live in GitHub releases (shorts-media / video-media); fetch them if not on disk."""
    import subprocess
    from pipeline.storyteller import story_dir
    if (story_dir(sid) / "story.json").exists():
        d = story_dir(sid)
    else:
        from pipeline.shorts import short_dir
        d = short_dir(sid)
    for name in (f"{sid}.mp4", *extra):
        if not (d / name).exists():
            subprocess.run(["gh", "release", "download", release, "-p", name, "-D", str(d), "--clobber"], check=True)
    return d / f"{sid}.mp4"


def _story_text_for_links(s) -> str:
    """All the words of a story, used to pick matching affiliate links."""
    parts = [s.title, s.logline, s.yt_description, " ".join(s.tags)]
    parts += [getattr(b, "narration", "") or "" for b in getattr(s, "beats", [])]
    return " ".join(p for p in parts if p)


def _story_texts(sid):
    """(story, YouTube description, Instagram caption) for a rendered story video."""
    import json as _json
    from pipeline.settings import load_brand
    from pipeline.storyteller import description, load_story, story_dir
    s = load_story(sid)
    brand = load_brand()
    d = story_dir(sid)
    edl = _json.loads((d / "edl.json").read_text(encoding="utf-8")) if (d / "edl.json").exists() else {"chapters": [], "ai_used": False, "credits": []}
    yt = (d / "description.txt").read_text(encoding="utf-8") if (d / "description.txt").exists() else description(s, edl)
    from pipeline.affiliate import add_to_description, instagram_line
    yt = add_to_description(yt, _story_text_for_links(s))
    from pipeline.storyteller import ai_note
    ai = f"\n\n{ai_note(edl)}" if ai_note(edl) else ""
    bio = f"\n\n{instagram_line()}" if instagram_line() else ""
    ig = (f"{(s.ig_caption or s.logline).strip()}{ai}{bio}\n\nWatch more on YouTube: {brand.get('links', {}).get('youtube', '')}"
          f"\n.\n.\n{' '.join(dict.fromkeys([*s.hashtags, *brand['hashtags']['always']]))}")
    return s, yt, ig


def cmd_short_publish(a):
    from pipeline.settings import env_bool
    if not a.dry_run and not env_bool("PUBLISHING_ENABLED", False):
        print("Publishing is disabled (PUBLISHING_ENABLED is not true). Nothing was uploaded.")
        return
    from pipeline import youtube
    from pipeline.settings import load_brand
    from pipeline.shorts import load_short
    row = approval.SHORTS.due_for_publish()
    if not row:
        print(f"No Short approved and due on {date.today()}.")
        return
    sid = row["id"]
    brand = load_brand()
    from pipeline.storyteller import story_dir
    if (story_dir(sid) / "story.json").exists():          # story-engine Short
        s, yt_desc, ig_caption = _story_texts(sid)
        return _publish_short(a, sid, s.title, yt_desc, ig_caption, s.tags, brand)
    s = load_short(sid)
    links = brand.get("links", {})
    tags_line = " ".join(s.hashtags)
    from pipeline.shorts import uses_ai as short_uses_ai
    ai_note = "\n\nSome visuals are AI-generated illustrations." if short_uses_ai(s) else ""
    yt_desc = (f"{s.yt_description.strip()}{ai_note}\n\nMore India travel plans on Instagram: {links.get('instagram', '')}\n\n"
               f"{tags_line} #Shorts")
    from pipeline.affiliate import add_to_description
    yt_desc = add_to_description(yt_desc, f"{s.title} {s.yt_description} {' '.join(s.tags)}")
    ig_caption = (f"{s.ig_caption.strip()}{ai_note}\n\nWatch more on YouTube: {links.get('youtube', '')}\n.\n.\n"
                  f"{' '.join(dict.fromkeys([*s.hashtags, *brand['hashtags']['always']]))}")
    return _publish_short(a, sid, s.title, yt_desc, ig_caption, s.tags, brand, youtube_too=not s.instagram_only)


def _publish_reel_with_music(ig, sid, mp4, caption, brand, scenic=False):
    """Reel with a song from Instagram's own library (the copy without our background music), else
    the normal video with our generated music. Never fails the post over music.
    scenic=True (Instagram-only photo Reels with no voice-over): a TRENDING song is required, at full
    volume. If none can be attached, nothing is posted and the item stays approved for the next run."""
    m = brand.get("instagram_music", {})
    if scenic:
        voice = _ensure_video(sid, extra=(f"{sid}_voice.mp4",)).with_name(f"{sid}_voice.mp4")
        from pipeline.media import media_duration
        track = ig.pick_music(media_duration(voice), sid, trending_only=True)
        if not track:
            raise RuntimeError("no trending Instagram song available for this Reel; not posted, will retry next run")
        audio = {"audio_id": str(track["audio_id"]), "audio_volume": 100, "video_volume": 0}
        rid = ig.publish_reel(voice, caption, audio=audio)
        print(f"  trending song: {track.get('title')} - {track.get('display_artist', '')}")
        return rid
    if m.get("enabled", True):
        try:
            voice = _ensure_video(sid, extra=(f"{sid}_voice.mp4",)).with_name(f"{sid}_voice.mp4")
            from pipeline.media import media_duration
            track = ig.pick_music(media_duration(voice), sid)
            if track:
                audio = {"audio_id": str(track["audio_id"]), "audio_volume": int(m.get("music_volume", 25)),
                         "video_volume": 100}
                rid = ig.publish_reel(voice, caption, audio=audio)
                print(f"  music: {track.get('title')} - {track.get('display_artist', '')}")
                return rid
            print("  no fitting Instagram music found; using our own background music")
        except Exception as e:  # noqa: BLE001
            print(f"  Instagram music skipped ({str(e)[:200]}); using our own background music")
    return ig.publish_reel(mp4, caption)


def _publish_short(a, sid, title, yt_desc, ig_caption, tags, brand, youtube_too=True):
    from pipeline import youtube
    if a.dry_run:
        print(f"DRY RUN {sid}{'' if youtube_too else ' (Instagram only)'}\n--- YouTube title ---\n{title}\n"
              f"--- YouTube description ---\n{yt_desc}\n--- Instagram caption ---\n{ig_caption}")
        return
    mp4 = _ensure_video(sid)
    ids: dict[str, str] = {}
    errors = []
    if not youtube_too:
        print("Instagram-only Reel: YouTube skipped")
    elif youtube.configured():
        try:
            ids["yt_video_id"] = youtube.upload(mp4, title, yt_desc, tags)
            print(f"YouTube: https://youtube.com/shorts/{ids['yt_video_id']}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"YouTube: {e}")
    else:
        print("YouTube not configured (YT_* secrets missing) - skipped")
    if brand["shorts"].get("to_instagram", True):
        try:
            from pipeline.publish import IG
            ig = IG()
            ids["ig_media_id"] = _publish_reel_with_music(ig, sid, mp4, ig_caption, brand, scenic=not youtube_too)
            print(f"Instagram Reel: {ids['ig_media_id']}")
        except (Exception, SystemExit) as e:  # noqa: BLE001
            errors.append(f"Instagram: {e}")
    if ids:
        approval.SHORTS.mark_published(sid, **ids)
    for e in errors:
        print("ERROR", e)
    if errors and not ids:
        sys.exit(1)


def cmd_long_review(_a):
    rows = [r for r in approval.LONG.all_rows() if r["status"] == "pending"]
    if not rows:
        print("No long videos pending.")
    for r in rows:
        print(f"{r['id']}\n  {r['scheduled_for']}  {r['hook']}\n  watch: video-media release, thumbnail: content/videos/{r['id']}/{r['id']}_thumb.jpg")
        if r.get("notes"):
            print(f"  fact-check: {r['notes']}")


def cmd_long_approve(a):
    for r in approval.LONG.all_rows():
        if r["status"] == "pending" and (a.id == "all" or r["id"] == a.id):
            approval.LONG.set_status(r["id"], "approved"); print("approved", r["id"])


def cmd_long_publish(a):
    """Next approved long video due today -> YouTube, with subtitles and custom thumbnail."""
    from pipeline.settings import env_bool
    if not a.dry_run and not env_bool("PUBLISHING_ENABLED", False):
        print("Publishing is disabled (PUBLISHING_ENABLED is not true). Nothing was uploaded.")
        return
    from pipeline import youtube
    from pipeline.settings import load_brand
    from pipeline.storyteller import story_dir
    row = approval.LONG.due_for_publish()
    if not row:
        print(f"No long video approved and due on {date.today()}."); return
    sid = row["id"]
    s, yt_desc, _ = _story_texts(sid)
    if a.dry_run:
        print(f"DRY RUN {sid}\n--- title ---\n{s.title}\n--- description ---\n{yt_desc}"); return
    if not youtube.configured():
        print("YouTube not configured (YT_* secrets missing)"); sys.exit(1)
    mp4 = _ensure_video(sid, "video-media", (f"{sid}.srt", f"{sid}_thumb.jpg"))
    vid = youtube.upload(mp4, s.title, yt_desc, s.tags)
    print(f"YouTube: https://youtu.be/{vid}")
    approval.LONG.mark_published(sid, yt_video_id=vid)
    d = story_dir(sid)
    for what, fn in (("subtitles", lambda: youtube.upload_captions(
                         vid, d / f"{sid}.srt",
                         language=load_brand().get("shorts", {}).get("youtube", {}).get("caption_language", "en"),
                         name=load_brand().get("shorts", {}).get("youtube", {}).get("caption_name", "English"))),
                     ("thumbnail", lambda: youtube.set_thumbnail(vid, d / f"{sid}_thumb.jpg"))):
        try:
            fn(); print(f"  {what} added")
        except Exception as e:  # noqa: BLE001 - the video is up; these are extras
            print(f"  {what} skipped: {e}")


def cmd_ig_token_setup(_a):
    from pipeline.igtoken import setup
    setup()


def cmd_ig_token_check(_a):
    from pipeline.igtoken import check
    from pipeline.notify import run_url, send
    problems = check()
    if problems:
        send("Instagram token problem\n- " + "\n- ".join(problems) + (f"\n{run_url()}" if run_url() else ""))
        sys.exit(1)
    print("Instagram token OK")


def cmd_notify(a):
    from pipeline.notify import run_url, send
    url = run_url()
    send(a.text + (f"\n{url}" if url and a.with_run else ""))


def cmd_reel_drafts(_a):
    """Build review-ready caption packs and recommended times for pending/approved Reels."""
    from pipeline.instagram_drafts import build
    made = build()
    print(f"Prepared {len(made)} Instagram Reel review pack(s). No Instagram API upload or publish was called.")


def cmd_review_manifest_init(_a):
    from pipeline.review_manifest import reset
    reset()
    print("Reset this run's review-ready manifest.")


def cmd_whatsapp_review_notify(_a):
    from pipeline.review_manifest import load
    from pipeline.whatsapp import send_review_ready
    items = load()
    if not items:
        print("No new review-ready carousels or Reels.")
        return
    if send_review_ready(items):
        return

    # Keep the existing Telegram / GitHub Actions summary as a fallback.
    from pipeline.notify import send
    lines = ["WhatsApp notification was not delivered; review items are still ready:"]
    for item in items[:10]:
        kind = "Carousel" if item["kind"] == "carousel" else "Reel"
        lines.append(f"- {kind}: {item['title']} ({item['scheduled_for']})")
    from pipeline.settings import env
    sheet_id = env("SHEET_ID")
    queue_url = (f"https://docs.google.com/spreadsheets/d/{sheet_id}" if sheet_id else
                 "https://github.com/shailesh-singh-chauhan/Ig_test/tree/main/content")
    lines.append(f"Review queue: {queue_url}")
    send("\n".join(lines))


def cmd_status(a):
    """What needs you: items waiting for approval and days with nothing approved to post.
    --notify sends it to Telegram (only when something needs attention)."""
    from datetime import timedelta
    from pipeline.notify import repo_url, send
    today = date.today()
    lines, warn = [], []
    queues = (("Carousels", approval.CAROUSELS, "content/queue.csv"),
              ("Shorts/Reels", approval.SHORTS, "content/shorts/queue.csv"),
              ("Long videos", approval.LONG, "content/videos/long_queue.csv"))
    for name, q, path in queues:
        rows = [r for r in q.all_rows() if not approval.is_test_id(r["id"])]
        pending = [r for r in rows if r["status"] == "pending"]
        approved_ahead = [r for r in rows if r["status"] == "approved" and r["scheduled_for"] >= today.isoformat()]
        overdue = [r for r in rows if r["status"] == "pending" and r["scheduled_for"] < today.isoformat()]
        lines.append(f"{name}: {len(pending)} waiting for approval, {len(approved_ahead)} approved and scheduled")
        from pipeline.sheet import _sheet_id_or_empty
        if pending and _sheet_id_or_empty():
            lines.append(f"  approve in your Sheet: https://docs.google.com/spreadsheets/d/{_sheet_id_or_empty()}")
        elif pending:
            link = repo_url(f"edit/main/{path}")
            lines.append(f"  approve: {link}" if link else f"  approve: edit {path}")
        if overdue:
            warn.append(f"{name}: {len(overdue)} pending item(s) already past their date ({', '.join(r['id'] for r in overdue[:3])})")
        posting = q._posting()
        days = {approval.DAY_IDX[d] for d in posting["days"]}
        nxt = [today + timedelta(days=i) for i in range(1, 3)]
        gap = [d for d in nxt if d.weekday() in days and not any(r["scheduled_for"] == d.isoformat() and r["status"] == "approved" for r in rows)]
        if gap:
            warn.append(f"{name}: nothing approved for {', '.join(d.strftime('%a %d %b') for d in gap)}")
    text = "\n".join(lines + ([""] + ["Needs you:"] + [f"- {w}" for w in warn] if warn else []))
    print(text)
    if a.notify and (warn or any("waiting" in l and not l.split(": ")[1].startswith("0 ") for l in lines)):
        send("Chalain Ghoomne pipeline\n" + text)


def cmd_sheet_setup(_a):
    from pipeline import sheet
    print("Sheet ready:", sheet.setup())


def cmd_music_sync(_a):
    """Download new tracks from your Drive music folder into media/music (used by the editor)."""
    from pipeline import gdrive
    from pipeline.music import MUSIC_DIR
    if not gdrive.configured():
        print("Drive not configured: skipped"); return
    got = gdrive.sync_music(MUSIC_DIR)
    print(f"{len(got)} new track(s)" + (": " + ", ".join(got) if got else ""))


def cmd_sheet_sync(_a):
    """Approvals from the Google Sheet -> queue CSVs, then the Sheet is refreshed from the CSVs."""
    from pipeline import sheet
    if not sheet.configured():
        print("Sheet not configured (SHEET_ID / Google login missing): skipped"); return
    log = sheet.sync()
    print("\n".join(log) if log else "no changes from the Sheet")


def cmd_sheet_reconcile(_a):
    """Reverse-check Instagram and YouTube; archive then keep only confirmed uploads in the Sheet."""
    from pipeline.reconcile import reconcile
    reconcile()


def cmd_stories(_a):
    """API mode: write this week's Shorts + long video scripts for the latest plan."""
    from pipeline.plan import load_plan
    from pipeline.storywriter import write_week
    plan = load_plan()
    if not plan:
        sys.exit("No plan found. Run `python run.py plan` (or week) first.")
    ids = write_week(plan)
    print(f"wrote {len(ids)} story script(s)" + (": " + ", ".join(ids) if ids else " (all slots already filled)"))


def cmd_writer_check(_a):
    """Which writer is configured, and does a tiny request work?"""
    from pydantic import BaseModel
    from pipeline import writer
    print("writer:", writer.describe(), "| key present:", writer.available())
    if not writer.available():
        sys.exit("Set OPENAI_API_KEY, ANTHROPIC_API_KEY or GEMINI_API_KEY for the selected WRITER.")

    class Ping(BaseModel):
        place: str
        best_month: str
    r = writer.structured("Name one Indian hill station and its best month to visit.", Ping, max_tokens=300)
    print("OK:", r.model_dump())


def cmd_seasons_context(_a):
    import json
    from pipeline import seasons
    print(json.dumps(seasons.context(), indent=1, ensure_ascii=False))


def cmd_seasons_due(_a):
    from pipeline import seasons
    cal = seasons.learned()
    print(f"{'DUE' if seasons.due() else 'fresh'} (last updated {cal.updated if cal else 'never'}, "
          f"refresh every {seasons.refresh_days()} days)")


def cmd_seasons_validate(_a):
    from pipeline import seasons
    probs = seasons.validate_file()
    if probs:
        print("INVALID config/seasons.json:"); [print("  -", x) for x in probs]; sys.exit(1)
    print("OK config/seasons.json")


def cmd_seasons_refresh(a):
    """API-key mode. Agent mode: the Monday routine writes config/seasons.json itself (CLAUDE.md)."""
    from pipeline import seasons
    if not a.force and not seasons.due():
        print("calendar is fresh; use --force to refresh anyway"); return
    cal = seasons.refresh_with_api()
    print(f"refreshed {', '.join(cal.months)}: {cal.notes}")


def cmd_youtube_auth(_a):
    from pipeline.youtube import auth_flow
    auth_flow()


def cmd_short_demo(_a):
    """Offline: renders a sample Short with silent narration and branded backgrounds."""
    from pipeline.models import ShortScene, ShortScript
    from pipeline.shorts import render_short, save_short, validate
    s = ShortScript(
        slug="demo-spiti-short", pillar="itinerary",
        title="Spiti Valley in 4 days for under 12,000 rupees",
        scenes=[
            ShortScene(voiceover="Spiti in four days, for under twelve thousand rupees.", onscreen="Spiti for under ₹12,000",
                       tag="4 DAYS", broll_query="spiti valley road"),
            ShortScene(voiceover="Day one. Take the six a.m. government bus from Shimla to Reckong Peo. About four hundred and fifty rupees.",
                       onscreen="Shimla → Reckong Peo", tag="DAY 1", broll_query="himalaya bus road"),
            ShortScene(voiceover="Day two. Shared taxi to Nako lake, then on to Tabo. Sleep in a homestay for around eight hundred.",
                       onscreen="Nako → Tabo", tag="DAY 2", broll_query="mountain lake india"),
            ShortScene(voiceover="Day three. Stop at Dhankar monastery for an hour, then roll into Kaza.",
                       onscreen="Dhankar → Kaza", tag="DAY 3", broll_query="buddhist monastery mountain"),
            ShortScene(voiceover="Go between June and September. After that, buses get cancelled without warning.",
                       onscreen="June to September only", tag="WHEN", broll_query="snow mountain pass"),
            ShortScene(voiceover="Save this, and tell me: would you enter from Shimla or Manali?",
                       onscreen="Shimla or Manali?", tag="YOUR CALL", broll_query="travel backpack mountains"),
        ],
        yt_description="A 4-day budget route through Spiti from the Shimla side: buses, shared taxis, homestays.\nFull cost breakdown on Instagram.",
        tags=["spiti valley", "spiti budget trip", "spiti itinerary", "himachal travel", "india travel", "kaza", "tabo", "budget travel india"],
        hashtags=["#spiti", "#himachal", "#indiatravel"],
        ig_caption="Spiti in 4 days for under ₹12,000, Shimla side.\n\nSave it for your summer plan.",
        fact_check_notes="Bus fare and homestay prices are 2025 estimates.",
    )
    probs = validate(s)
    if probs:
        print("demo script problems:", probs)
    sid = "demo-spiti-short"
    save_short(s, sid)
    mp4, secs, silent = render_short(s, sid, allow_silent=True)
    print(f"rendered {mp4} ({secs:.1f} s, {mp4.stat().st_size / 1e6:.1f} MB, silent={silent})")


# ------------------------------------------------------------------ Story videos (Shorts + long YouTube)
def cmd_stock_search(a):
    from pipeline import stock
    print("sources:", ", ".join(stock.configured_sources()))
    res = stock.search(a.query, kind=a.kind, orientation=a.orientation,
                       long_edge=1920, min_duration=4)
    for r in res[:a.n]:
        dur = f" {r.duration:.0f}s" if r.kind == "video" else ""
        print(f"{r.score:5.2f} {r.provider:9} {r.width}x{r.height}{dur}  {r.licence:22} {r.author[:28]:28} {r.page_url}")
    if not res:
        print("no results (add PEXELS_API_KEY / PIXABAY_API_KEY / UNSPLASH_ACCESS_KEY for more sources)")


def cmd_story_validate(a):
    from pipeline.storyteller import load_story, validate
    s = load_story(a.id)
    probs = validate(s)
    words = sum(len(b.narration.split()) for b in s.beats)
    if probs:
        print(f"INVALID {a.id}:"); [print("  -", x) for x in probs]; sys.exit(1)
    print(f"OK {a.id}: {s.format}, {len(s.beats)} beats, {words} words (~{words / 2.5 / 60:.1f} min)")


def _print_edl(edl):
    print(f"{edl['format']} {edl['W']}x{edl['H']}  {edl['total']:.1f} s  {len(edl['shots'])} shots"
          f"  avg {edl['total'] / len(edl['shots']):.2f} s/shot  music bpm={edl['bpm']}  silent={edl['silent']}")
    for sh in edl["shots"]:
        what = sh.get("title") or sh.get("ghost") or Path(sh.get("path", "")).name
        extra = f" in={sh['in']}" if sh.get("in") else ""
        extra += f" x{sh['speed']}" if sh.get("speed", 1) != 1 else ""
        extra += f" {sh['motion']}" if sh.get("motion") and sh["type"] != "video" else ""
        extra += " fit" if sh.get("fit") else ""
        extra += " AI" if sh.get("ai") else ""
        print(f"  {sh['start']:7.2f}-{sh['end']:7.2f}  beat {sh['beat']:>2}  {sh['type']:7} {what[:44]}{extra}")
    if edl["chapters"]:
        from pipeline.storyteller import chapter_text
        print("chapters:\n" + chapter_text(edl["chapters"]))


def cmd_story_plan(a):
    from pipeline.storyteller import load_story, plan
    edl = plan(load_story(a.id), a.id, allow_silent=a.allow_silent, offline=a.offline)
    _print_edl(edl)


def _render_one_story(sid, allow_silent=False, offline=False, quiet=False):
    from pipeline import editor
    from pipeline.storyteller import load_story, plan, quality_problems, story_dir, validate
    s = load_story(sid)
    probs = validate(s, check_length=not sid.startswith("demo-"))
    if probs:
        print(f"{sid} problems:", "; ".join(probs))
        if not sid.startswith("demo-"):
            return None
    edl = plan(s, sid, allow_silent=allow_silent, offline=offline)
    if not quiet:
        _print_edl(edl)
    weak = [] if offline or allow_silent or sid.startswith("demo-") else quality_problems(edl)
    if weak:
        print(f"{sid} NOT queued, quality too low: " + "; ".join(weak))
        return None
    out = editor.render(edl, story_dir(sid) / f"{sid}.mp4", progress=not quiet)
    editor.thumbnail(s, edl, out, story_dir(sid) / f"{sid}_thumb.jpg")
    print(f"rendered {out.name} ({edl['total']:.0f} s, {out.stat().st_size / 1e6:.1f} MB){' SILENT preview' if edl['silent'] else ''}")
    return s, edl


def cmd_story_render(a):
    """One id, or 'all' = every story not yet queued: render, then queue as pending with a slot."""
    from pipeline.storyteller import VIDEOS_DIR
    if a.id != "all":
        _render_one_story(a.id, a.allow_silent, a.offline)
        return
    listing = VIDEOS_DIR / ".rendered"
    listing.write_text("", encoding="utf-8")
    ids = sorted(d.name for d in VIDEOS_DIR.iterdir() if (d / "story.json").exists() and not d.name.startswith("demo-")
                 and not approval.SHORTS.has(d.name) and not approval.LONG.has(d.name))
    # Shorts first (soonest first), long videos last: a free voice quota then goes to the next posts
    ids.sort(key=lambda i: ("-long" in i or json.loads((VIDEOS_DIR / i / "story.json").read_text(encoding="utf-8"))
                            .get("format") == "long", i))
    if not ids:
        print("no new story videos to render"); return
    failed = 0
    for sid in ids:
        try:
            res = _render_one_story(sid, a.allow_silent, a.offline, quiet=True)
        except Exception as e:  # noqa: BLE001 - one bad story must not block the rest
            print(f"FAILED {sid}: {e}"); failed += 1
            if "429" in str(e) or "quota" in str(e).lower():
                print("voice quota used up for today: the rest render on the next run"); break
            continue
        if not res:
            failed += 1; continue
        s, edl = res
        if edl["silent"]:
            continue  # previews never enter the queue
        if s.format == "short":
            from pipeline.settings import load_brand
            limit = float(load_brand().get("shorts", {}).get("max_seconds", 55))
            if edl["total"] > limit * 1.15:
                print(f"FAILED {sid}: rendered {edl['total']:.0f} s, over the {limit:.0f} s Short limit; not queued "
                      "(shorten the narration, or check the voice for spoken stage directions)")
                failed += 1; continue
        q = approval.LONG if s.format == "long" else approval.SHORTS
        when = q.next_slots(1)[0]
        q.add(sid, s.format, s.title, len(edl["shots"]), when,
              notes=s.fact_check_notes[:200])
        if s.format == "short":
            from pipeline.review_manifest import add as manifest_add
            manifest_add("reel", sid, s.title, when.isoformat())
        with open(listing, "a", encoding="utf-8") as fh:
            fh.write(f"{sid} {s.format}\n")
        print(f"  queued {s.format} {sid} for {when} (pending review)")
    if failed:
        sys.exit(1)


def cmd_story_demo(a):
    """Offline-capable demo stories (silent narration, estimated timings)."""
    from pipeline.models import Beat, Story, Visual
    from pipeline.storyteller import save_story
    V = lambda q, **k: Visual(query=q, **k)
    if a.which == "short":
        s = Story(slug="demo-spiti-story", format="short", title="Spiti in 4 days for under 12,000 rupees",
            logline="Budget travellers get a bus-and-taxi route through Spiti with real costs.",
            beats=[
                Beat(role="hook", narration="Spiti in four days, for under twelve thousand rupees.", onscreen="Spiti for under ₹12,000",
                     tag="4 DAYS", emphasis=["twelve thousand"], energy="high", visuals=[V("Spiti valley road"), V("Himalaya mountain road")]),
                Beat(role="journey", narration="Day one. Take the six a.m. government bus from Shimla to Reckong Peo. About four hundred and fifty rupees.",
                     onscreen="Shimla → Reckong Peo", tag="DAY 1", emphasis=["four hundred and fifty"],
                     visuals=[Visual(route=["Shimla", "Reckong Peo", "Nako", "Tabo", "Kaza"], query="Himachal bus mountain road"),
                              V("Kinnaur valley", anchor="Reckong Peo")]),
                Beat(role="journey", narration="Day two. Shared taxi to Nako lake, then on to Tabo. Homestays run about eight hundred a night.",
                     onscreen="Nako → Tabo", tag="DAY 2", emphasis=["eight hundred"],
                     visuals=[V("Nako lake"), V("Tabo monastery", anchor="Tabo")]),
                Beat(role="payoff", narration="Day three. One hour at Dhankar monastery, then into Kaza before dark.",
                     onscreen="Dhankar → Kaza", tag="DAY 3", visuals=[V("Dhankar monastery cliff"), V("Kaza town", anchor="Kaza")]),
                Beat(role="tip", narration="Only go June to September. After that, buses get cancelled without warning.",
                     onscreen="June to September only", tag="WHEN", emphasis=["June to September"], visuals=[V("snow mountain pass")]),
                Beat(role="cta", narration="Save this, and tell me: would you enter from Shimla or Manali?", onscreen="Shimla or Manali?",
                     tag="YOUR CALL", visuals=[V("backpacker mountains", prefer="photo")]),
            ],
            yt_description="A 4-day budget route through Spiti from the Shimla side.", tags=["spiti", "spiti budget trip", "himachal travel"],
            hashtags=["#spiti", "#himachal", "#indiatravel"], ig_caption="Spiti in 4 days for under ₹12,000.")
    else:
        ch = ["Getting there", "Where to stay", "What it costs"]
        s = Story(slug="demo-spiti-long", format="long", title="Spiti Valley on a budget: the complete route (demo)",
            logline="First-timers get the full Spiti loop with transport, stays and costs.",
            beats=[
                Beat(role="hook", narration="Most people do Spiti backwards, and it costs them two extra days and a lot of money. Here is the route that fixes that.",
                     onscreen="Spiti, the right way round", emphasis=["two extra days"], energy="high", visuals=[V("Spiti valley"), V("Key monastery")]),
                Beat(role="promise", narration="By the end of this video you will know how to get in, where to sleep, and exactly what it costs.",
                     visuals=[V("mountain road himalaya")]),
                Beat(role="setup", chapter=ch[0], narration="Start from Shimla, not Manali. The Shimla side climbs slowly, so your body adjusts to the altitude, and the buses run even when the Kunzum pass is closed.",
                     onscreen="Enter from Shimla", tag="ROUTE", emphasis=["Shimla"], visuals=[V("Shimla hills"), V("Himachal bus", anchor="buses run")]),
                Beat(role="journey", chapter=ch[0], narration="The government bus leaves at six in the morning and reaches Reckong Peo by late afternoon.",
                     visuals=[Visual(route=["Shimla", "Narkanda", "Reckong Peo"], query="bus mountain road india")]),
                Beat(role="detail", chapter=ch[1], narration="Skip hotels. Homestays in Tabo, Kaza and Langza cost about eight hundred rupees a night with dinner and breakfast.",
                     onscreen="Homestays ~₹800/night", tag="STAY", emphasis=["eight hundred"], visuals=[V("Himalayan village homestay"), V("Langza village", anchor="Langza")]),
                Beat(role="payoff", chapter=ch[2], narration="All in, four days cost under twelve thousand rupees, including transport, food and stays.",
                     onscreen="Under ₹12,000 all in", tag="COST", emphasis=["twelve thousand"], visuals=[V("Kaza Spiti")]),
                Beat(role="recap", chapter=ch[2], narration="So: enter from Shimla, sleep in homestays, and go between June and September.",
                     visuals=[V("Chandratal lake")]),
                Beat(role="cta", chapter=ch[2], narration="The full cost sheet is on Instagram. Tell me in the comments which valley we should do next.",
                     visuals=[V("mountains sunset himalaya", prefer="photo")]),
            ],
            yt_description="The complete budget route through Spiti Valley.", tags=["spiti", "spiti valley", "himachal"],
            hashtags=["#spiti", "#himachal", "#indiatravel"])
    save_story(s, s.slug)
    a.id = s.slug
    a.allow_silent = True
    cmd_story_render(a)



# ------------------------------------------------------------------ Owner-gated Higgsfield motion
def cmd_motion_plan(a):
    from pipeline.motion import create_plan, status
    path = create_plan(a.id, max_jobs=a.max_jobs)
    print(f"Draft motion plan created: {path}")
    print("No media was uploaded and no generation was submitted.")
    status(a.id)


def cmd_motion_add_genjutsu(a):
    from pipeline.motion import add_genjutsu_job
    job = add_genjutsu_job(
        a.id, a.video, a.reference_image, a.prompt, a.resolution,
        target_media_id=a.target_media_id,
        non_person_reference=a.non_person_reference,
    )
    print(f"Added {job['id']} to content/videos/{a.id}/motion_plan.json")


def cmd_motion_prepare(a):
    from pipeline.motion import prepare
    messages = prepare(
        a.id, confirm_upload=a.confirm_upload,
        confirm_likeness_rights=a.confirm_likeness_rights,
    )
    print("\n".join(messages) if messages else "All job inputs were already prepared.")


def cmd_motion_quote(a):
    from pipeline.motion import quote
    rows = quote(a.id, a.job)
    for job_id, cost in rows:
        print(f"{job_id}: estimated {cost:.4f} USD (no generation submitted)")
    if not rows:
        print("No unfinished jobs to quote.")


def cmd_motion_approve(a):
    from pipeline.motion import approve
    approve(
        a.id, a.job, a.max_usd,
        confirm_likeness_rights=a.confirm_likeness_rights,
    )
    print(f"Owner approval recorded for {a.job}; ceiling {a.max_usd:.2f} USD.")


def cmd_motion_run(a):
    from pipeline.motion import run
    rows = run(a.id, a.job)
    if not rows:
        print("No approved unfinished jobs were executed.")


def cmd_motion_apply(a):
    from pipeline.motion import apply
    count = apply(a.id, a.job)
    print(f"Applied {a.job} to {count} Story visual(s). Review and rerender before publishing.")


def cmd_motion_status(a):
    from pipeline.motion import status
    status(a.id)


def main():
    for stream in (sys.stdout, sys.stderr):   # Windows consoles default to cp1252 (no ₹)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan").set_defaults(fn=cmd_plan)
    g = sub.add_parser("generate"); g.add_argument("--plan", default=None); g.set_defaults(fn=cmd_generate)
    w = sub.add_parser("week"); w.add_argument("--plan", default=None); w.set_defaults(fn=cmd_week)
    sub.add_parser("review").set_defaults(fn=cmd_review)
    ap = sub.add_parser("approve"); ap.add_argument("id"); ap.set_defaults(fn=cmd_approve)
    rj = sub.add_parser("reject"); rj.add_argument("id"); rj.add_argument("note", nargs="?"); rj.set_defaults(fn=cmd_reject)
    pb = sub.add_parser("publish"); pb.add_argument("--dry-run", action="store_true"); pb.set_defaults(fn=cmd_publish)
    an = sub.add_parser("analytics"); an.add_argument("--collect-only", action="store_true")
    an.add_argument("--auto", action="store_true", help="summarise if a writer key is set, else collect only"); an.set_defaults(fn=cmd_analytics)
    sub.add_parser("stories").set_defaults(fn=cmd_stories)
    sub.add_parser("writer-check").set_defaults(fn=cmd_writer_check)
    sub.add_parser("trends").set_defaults(fn=cmd_trends)
    sub.add_parser("context").set_defaults(fn=cmd_context)
    va = sub.add_parser("validate"); va.add_argument("id"); va.set_defaults(fn=cmd_validate)
    sub.add_parser("enqueue").set_defaults(fn=cmd_enqueue)
    mi = sub.add_parser("media-ingest"); mi.add_argument("--local-only", action="store_true"); mi.set_defaults(fn=cmd_media_ingest)
    sub.add_parser("media-pending").set_defaults(fn=cmd_media_pending)
    md = sub.add_parser("media-describe"); md.add_argument("id"); md.add_argument("json"); md.set_defaults(fn=cmd_media_describe)
    sub.add_parser("media-list").set_defaults(fn=cmd_media_list)
    sub.add_parser("sheet-setup").set_defaults(fn=cmd_sheet_setup)
    sub.add_parser("sheet-sync").set_defaults(fn=cmd_sheet_sync)
    sub.add_parser("sheet-reconcile").set_defaults(fn=cmd_sheet_reconcile)
    sub.add_parser("music-sync").set_defaults(fn=cmd_music_sync)
    sv = sub.add_parser("short-validate"); sv.add_argument("id"); sv.set_defaults(fn=cmd_short_validate)
    sr = sub.add_parser("short-render"); sr.add_argument("id"); sr.add_argument("--allow-silent", action="store_true"); sr.set_defaults(fn=cmd_short_render)
    sub.add_parser("short-review").set_defaults(fn=cmd_short_review)
    sub.add_parser("reel-drafts").set_defaults(fn=cmd_reel_drafts)
    sub.add_parser("review-manifest-init").set_defaults(fn=cmd_review_manifest_init)
    sub.add_parser("whatsapp-review-notify").set_defaults(fn=cmd_whatsapp_review_notify)
    sa = sub.add_parser("short-approve"); sa.add_argument("id"); sa.set_defaults(fn=cmd_short_approve)
    sp = sub.add_parser("short-publish"); sp.add_argument("--dry-run", action="store_true"); sp.set_defaults(fn=cmd_short_publish)
    sub.add_parser("short-demo").set_defaults(fn=cmd_short_demo)
    sub.add_parser("youtube-auth").set_defaults(fn=cmd_youtube_auth)
    sub.add_parser("ig-token-setup").set_defaults(fn=cmd_ig_token_setup)
    sub.add_parser("seasons-context").set_defaults(fn=cmd_seasons_context)
    sub.add_parser("seasons-due").set_defaults(fn=cmd_seasons_due)
    sub.add_parser("seasons-validate").set_defaults(fn=cmd_seasons_validate)
    sr2 = sub.add_parser("seasons-refresh"); sr2.add_argument("--force", action="store_true"); sr2.set_defaults(fn=cmd_seasons_refresh)
    sub.add_parser("ig-token-check").set_defaults(fn=cmd_ig_token_check)
    nt = sub.add_parser("notify"); nt.add_argument("text"); nt.add_argument("--with-run", action="store_true"); nt.set_defaults(fn=cmd_notify)
    st = sub.add_parser("status"); st.add_argument("--notify", action="store_true"); st.set_defaults(fn=cmd_status)
    sl = sub.add_parser("style-list"); sl.set_defaults(fn=cmd_style_list)
    sv = sub.add_parser("style-validate"); sv.add_argument("slug", nargs="?", default="all"); sv.set_defaults(fn=cmd_style_validate)
    sp = sub.add_parser("style-pick"); sp.add_argument("slug"); sp.add_argument("--place", default="")
    sp.add_argument("--n", type=int, default=25); sp.add_argument("--min-quality", type=int, default=4); sp.set_defaults(fn=cmd_style_pick)
    sw = sub.add_parser("style-preview"); sw.add_argument("id"); sw.set_defaults(fn=cmd_style_preview)
    pw = sub.add_parser("publish-window"); pw.add_argument("--all", action="store_true", help="treat every format as due (manual run)")
    pw.set_defaults(fn=cmd_publish_window)
    sub.add_parser("schedule").set_defaults(fn=cmd_schedule)
    rd = sub.add_parser("render"); rd.add_argument("id"); rd.set_defaults(fn=cmd_render)
    sub.add_parser("demo").set_defaults(fn=cmd_demo)
    ss = sub.add_parser("stock-search"); ss.add_argument("query"); ss.add_argument("--kind", default="video", choices=["video", "photo"])
    ss.add_argument("--orientation", default="portrait", choices=["portrait", "landscape"]); ss.add_argument("-n", type=int, default=12)
    ss.set_defaults(fn=cmd_stock_search)
    stv = sub.add_parser("story-validate"); stv.add_argument("id"); stv.set_defaults(fn=cmd_story_validate)
    for name, fn in (("story-plan", cmd_story_plan), ("story-render", cmd_story_render)):
        x = sub.add_parser(name); x.add_argument("id"); x.add_argument("--allow-silent", action="store_true")
        x.add_argument("--offline", action="store_true", help="no stock downloads: own media and cards only"); x.set_defaults(fn=fn)
    sub.add_parser("long-review").set_defaults(fn=cmd_long_review)
    la = sub.add_parser("long-approve"); la.add_argument("id"); la.set_defaults(fn=cmd_long_approve)
    lp = sub.add_parser("long-publish"); lp.add_argument("--dry-run", action="store_true"); lp.set_defaults(fn=cmd_long_publish)
    sd = sub.add_parser("story-demo"); sd.add_argument("which", choices=["short", "long"]); sd.add_argument("--offline", action="store_true")
    sd.set_defaults(fn=cmd_story_demo)
    mp = sub.add_parser("motion-plan"); mp.add_argument("id"); mp.add_argument("--max-jobs", type=int, default=2); mp.set_defaults(fn=cmd_motion_plan)
    mg = sub.add_parser("motion-add-genjutsu"); mg.add_argument("id"); mg.add_argument("--video", required=True)
    mg.add_argument("--reference-image", action="append", required=True); mg.add_argument("--target-media-id")
    mg.add_argument("--prompt", default=""); mg.add_argument("--resolution", choices=["480p", "720p", "1080p"], default="480p")
    mg.add_argument("--non-person-reference", action="store_true", help="reference is an object/place, not a person")
    mg.set_defaults(fn=cmd_motion_add_genjutsu)
    mprep = sub.add_parser("motion-prepare"); mprep.add_argument("id")
    mprep.add_argument("--confirm-upload", action="store_true", help="confirm sending media to Higgsfield temporary storage")
    mprep.add_argument("--confirm-likeness-rights", action="store_true")
    mprep.set_defaults(fn=cmd_motion_prepare)
    mq = sub.add_parser("motion-quote"); mq.add_argument("id"); mq.add_argument("--job"); mq.set_defaults(fn=cmd_motion_quote)
    ma = sub.add_parser("motion-approve"); ma.add_argument("id"); ma.add_argument("--job", required=True)
    ma.add_argument("--max-usd", required=True, type=float); ma.add_argument("--confirm-likeness-rights", action="store_true")
    ma.set_defaults(fn=cmd_motion_approve)
    mr = sub.add_parser("motion-run"); mr.add_argument("id"); mr.add_argument("--job"); mr.set_defaults(fn=cmd_motion_run)
    mapl = sub.add_parser("motion-apply"); mapl.add_argument("id"); mapl.add_argument("--job", required=True); mapl.set_defaults(fn=cmd_motion_apply)
    mst = sub.add_parser("motion-status"); mst.add_argument("id"); mst.set_defaults(fn=cmd_motion_status)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
