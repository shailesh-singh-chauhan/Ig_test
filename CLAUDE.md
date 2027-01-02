# India Travel IG — instructions for Claude Code (local sessions and cloud routines)

This repo is an Instagram + YouTube content pipeline for India travel: carousels, Shorts/Reels
and long videos, built around the owner's own photos and clips (media/library), with AI
illustrations only where a camera can't help. In **agent-driven mode** there is no Anthropic
API key: Claude Code's **Team Lead** coordinates research, writing, fact-checking, editing and
quality review; Python and GitHub Actions handle trends, rendering, queueing, review packs and
insights. Publishing: since 2 Jan 2027 (owner's request) the "Auto publish" workflow posts items
that are `approved` in the Sheet/queue at their best-time slot. Agents never approve, publish or
change that workflow or `PUBLISHING_ENABLED` unless the owner asks.

Setup in any fresh checkout:
    pip install -r requirements.txt && python -m playwright install --with-deps chromium

## Team Lead: single point of coordination

**Always delegate project-level tasks, the weekly content batch and incidents to `team-lead` first.**
Team Lead is accountable for directing the specialist agents, checking their work, diagnosing failures,
asking `pipeline-engineer` for safe repairs, validating the fix and reporting only the owner-only
blockers. The main Claude session is the owner-facing entry point; do not make the owner coordinate
the individual specialists.

Team Lead may spawn only the allowlisted specialists declared in its frontmatter. It should run
independent research/diagnostics in parallel but never let agents edit the same JSON/code files
concurrently. It may retry a safe code repair once after the first repair attempt; after two failures
for the same root cause it must stop, preserve diagnostics and escalate.

Team Lead cannot read or modify secrets, billing, permissions, WhatsApp recipient/opt-in, or the
manual-only publishing switch. It must never approve, upload, schedule or publish posts. Quota,
credential, Meta template, external service and account-owner problems are escalated with an exact
next action rather than hidden or repeatedly retried.

## Specialist agent team

Use the specialist Claude Code sub-agents in `.claude/agents/` through **team-lead**. Team Lead chooses the sequence, gives specialists their context and acceptance criteria, checks handoffs and resolves disagreements. The main session should review Team Lead's final report rather than coordinating specialists directly. Full roster, deliverables and workflow: `docs/AGENT_TEAM.md`.

Team Lead owns the Monday content batch in this order:
1. Team Lead delegates to **travel-researcher** — prepare `content/research/<week_of>/research-brief.md` from current travel sources.
2. Team Lead chooses the final editorial topics and briefs **travel-story-writer** to create carousel and story JSON first drafts.
3. **travel-fact-checker** — independently verify claims. If it reports FIX REQUIRED, send corrections to the writer and re-check until critical claims are resolved. Never leave invented facts in place.
4. **hinglish-editor** — polish language only after factual review; it must preserve every checked number, date, route and caveat.
5. **visual-director** — inspect the media library and align every visual with the actual place/story beat.
6. **content-quality-reviewer** — run the validators and issue the pre-render PASS / FIX REQUIRED report. Do not commit the batch for rendering until blocking issues are resolved.

Do not run multiple agents concurrently when they will edit the same JSON files. Reports belong in `content/research/<week_of>/`. The specialist profiles are available only when this routine is running in Claude Code; the optional GitHub API-writer workflow does not invoke Claude Code sub-agents.

## Weekly routine (Mondays) — "plan + write this week's carousels"

0. **Describe new media.** `git pull`, then `python run.py media-pending`. For each item, open
   its thumbnails with the Read tool (videos have 4 frames at the listed seconds) and record
   what it shows: `python run.py media-describe <id> '{"description": "...", "location": "...",
   "tags": [...], "quality": 1-5, "has_people": true|false, "best_segments": [{"start": s, "end": s}]}'`
   (best_segments only for videos: the steadiest, most striking stretches, 2-8 s each).
   Only write a location you can actually tell from the picture or the filename/date; otherwise
   "unknown". Quality 1 = blurry/dark/unusable, 5 = cover-worthy.
1. `python run.py trends` then `python run.py context` — read ALL of it: brand voice, pillars,
   seasonal calendar, Reddit, search-autocomplete, YouTube and Google Trends signals, our latest analytics summary, recently covered
   slugs, the next posting slots, and the two JSON schemas.
   The external signals are collected on Sundays by the "Collect trends" GitHub Action (the cloud
   routine's network blocks those sites); `trends` reuses that file, so "network blocked" errors
   are expected. If the context shows no Reddit/search data at all, say so in the report.
   Then delegate destination-specific research to **travel-researcher** and read
   `content/research/<week_of>/research-brief.md` before choosing topics.
1b. **Seasonal calendar (monthly).** If `python run.py seasons-due` prints DUE: run
   `python run.py seasons-context` and refresh `config/seasons.json` (SeasonCalendar schema in that
   output) for the months it lists: 6-12 entries per month that are genuinely good that month THIS
   year (weather windows, festivals, snow, blooms, wildlife, roads/parks opening). Use the
   "what_people_search_by_month" data to find places people are looking for and "our_best_places"
   for what our audience responds to; keep good current entries, drop weak ones, add new ones.
   Verify this year's festival dates with web search (at most 8 searches); confidence "low" if
   unverified. Keep other months as they are, set `updated` to today, write a one-paragraph
   `notes`. Run `python run.py seasons-validate` until OK, then re-run `python run.py trends`
   so this week's research uses the new calendar. Commit `config/seasons.json` with the content.
2. Decide `posting.posts_per_week` topics (from brand.yaml). Follow pillar weights roughly;
   let strong seasonal/trend signals override. Topics must be useful for trips in the next
   2-6 weeks, concrete, and not repeats. Use web search only to verify time-sensitive facts
   (festival dates, road/permit status, new trains). Never invent prices: give ranges and
   flag uncertainty in `fact_check_notes`.
3. Write `content/plans/<week_of>.json` matching the WeeklyPlan schema. You own the final
   topic selection and editorial balance; the research agent advises but does not decide the plan.
4. Delegate first drafts of `content/posts/<YYYYMMDD>-<slug>/post.json` and
   `content/videos/<YYYYMMDD>-<slug>/story.json` to **travel-story-writer**, using the approved
   research brief and the schemas. The writer must not render or publish. Follow the brand voice.
   Limits:
   6-9 slides; slide 1 `cover`, last `cta`; title <= 60 chars, bullet <= 70, body <= 200;
   caption <= 1500 chars with NO hashtags; exactly `hashtags.pool_size` hashtags including the
   `always` ones. Run `python run.py validate <id>` for each and fix until OK.
   **Pictures, in this order of preference:**
   - The owner's own photos (MEDIA LIBRARY in the context output, `kind: photo`, quality >= 3):
     set `photo_id` on cover/cta slides, and use `kind: "photo"` slides (short title + one-line
     body) to show the real place. Build posts around the media you have: a carousel with 2-4
     real photos beats a text-only one. Prefer items with low `times_used`.
   - Never claim a photo shows a place it doesn't. If the library has nothing for a topic, use text
     slides; don't borrow a photo of somewhere else.
   - `ai_image_prompt` ONLY for things a camera can't show: a route map, a packing flat-lay, a
     cost breakdown illustration. Never a realistic view of a real place, never people. At most
     2 per carousel. They get an "AI ILLUSTRATION" badge and a caption disclosure automatically.
   - Otherwise leave it: cover/cta fall back to a licensed stock photo (`photo_query`).
   - Text slides automatically get a dimmed photo behind the words: more of the owner's shots of the
     same places, else licensed stock for `photo_query` (credited in the caption). So always give a
     concrete `photo_query` for the post's main place.
   **Layouts** (`layout` in post.json): `guide` (default: text slides with photos, for costs,
   itineraries, how-tos) and `styled`: a photo-led trend style from `config/styles/`
   (`python run.py style-list`; e.g. split-letters-moody, film-polaroid, magazine-cover,
   cinematic-title). Make at most one `styled` post a week, following
   `.claude/skills/trend-carousel/SKILL.md` steps 3-4 (rank photos with `style-pick`, sequence them,
   preview and check the slides, delete the rendered files before pushing). (`gallery` = the
   split-letters-moody style.)
5. Do NOT render. GitHub Actions renders the slides and queues them as `pending` after your push.
5b. **Videos (story engine; see "Story videos" below).** Write them as
   `content/videos/<YYYYMMDD>-<slug>/story.json` (Story schema), YYYYMMDD = the slot:
   - `shorts.per_week` Shorts (`format: "short"`, "NEXT SHORTS SLOTS"). Base most on this
     week's strongest carousel topics (`related_post`), plus one or two fast standalone tips.
     They go to YouTube Shorts and Instagram Reels.
   - `long_video.per_week` long video (`format: "long"`, "NEXT LONG VIDEO SLOTS"): the deepest
     version of the week's best topic, 6-12 minutes, 3+ chapters, with `thumbnail_text`.
     Long videos earn most of the watch hours and ad revenue; Shorts bring people to them, so
     end related Shorts with a pointer to the full video.
   Run `python run.py story-validate <id>` on each until OK. Do NOT render: GitHub Actions
   narrates (ElevenLabs), edits and renders after your push. Do not write legacy short.json.

5c. **Independent review before commit.** Delegate all new carousel/story drafts to
   **travel-fact-checker**. Resolve every critical FIX REQUIRED item with the writer and ask the
   fact-checker to re-check. Once facts pass, run **hinglish-editor**, then **visual-director**, then
   **content-quality-reviewer**. The quality reviewer must return PASS; fix blocking items and
   re-run the relevant review. Keep reports under `content/research/<week_of>/`. A quality PASS
   means ready for GitHub rendering only, not approved for publication.
6. Commit everything under `content/` (including `content/research/<week_of>/` reports) and `media/library/` (and `config/seasons.json` /
   `config/geocache.json` if they changed) to `main` and push:
   `git add content media/library config/seasons.json config/geocache.json && git commit -m "content: week of <week_of>" && git push`.
   Do not open a PR. Do not touch other files unless asked.
7. Finish with a short report: topics chosen, why, anything the owner should fact-check.

## Story videos (content/videos/<id>/story.json, Story schema)

One storytelling engine makes both 9:16 Shorts/Reels (`format: "short"`, <= 58 s) and 16:9
long YouTube videos (`format: "long"`, 6-13 min). You write beats; `pipeline/storyteller.py`
narrates them, cuts on natural speech points (and on the music beat), picks and trims the
visuals, and `pipeline/editor.py` renders. Check with `python run.py story-validate <id>`;
preview the edit with `python run.py story-plan <id> --allow-silent`.

**Language:** narration, `onscreen`, `emphasis` and `anchor` are spoken Hindi in Devanagari script
(`video_voice` in config/brand.yaml): everyday Hindi, common English words written in Devanagari
(ट्रेन, बजट), numbers as digits, sentences ending in "।" or "?". `title`, `logline`,
`description`, `thumbnail_text` and Reel captions stay Hinglish in Roman script; visual `query`
and `route` stops stay English. Anchors and emphasis must be copied exactly from the narration.

How to write one:
- **Short:** hook (<= 15 words, a specific promise; no greeting, no channel name) -> 3-7 beats, one fact each -> cta with a
  question. 60-150 spoken words.
- **Long:** cold-open hook (the most surprising fact, <= 25 s) -> promise ("by the end you'll
  know...") -> 3+ chapters (`chapter` on each beat), each a mini-arc: setup -> journey/detail ->
  payoff -> recap -> cta. Open a question early and answer it late. 800-1900 words.
- `emphasis`: 1-3 words per beat (numbers, places): cuts land on them and captions highlight them.
- **AI clips** (library items with `ai_generated: true`, made in Kling from a photo): use them
  for hooks and scenery shots only (mist, water, clouds, slow camera moves), at most 1-2 per Short.
  Never present one as real footage of a specific day, event or crowd, and never as the owner's
  own trip. The AI disclosure is added to the caption and description automatically.
- `visuals`: 1-4 per beat, in story order. Own media first (`media_id`), then a concrete
  stock `query` ("Kaza monastery snow", never "beautiful view"), `ai_image_prompt` only for maps
  or concepts. Use `anchor` (exact words from the narration) when a visual must appear as
  something is named: "Tabo" -> a Tabo shot.
- **Route maps:** on journey/itinerary beats add a visual with `route` (2-8 stops in travel order,
  e.g. `{"route": ["Shimla", "Reckong Peo", "Kaza"], "route_mode": "road", "query": "Kinnaur road"}`;
  the `query` is the fallback if the map can't be made). It becomes an animated map that draws
  the real road and shows the distance; give it the beat's opening (no `anchor`) or anchor it on
  the first place name. Add the state when a name is ambiguous ("Rampur, Himachal Pradesh").
  At most one route per beat and 1-2 per Short; long videos one per "getting there" chapter.
  The map shows distance only: say realistic travel times in the narration (hill roads are slow).
- `energy`: high on the hook and reveals (faster cuts, zoom/whip transitions, flash on a
  high-energy payoff), low on calm scenery (crossfades in long videos).
- Stock comes only from licensed sources (Pexels, Pixabay, Unsplash, Openverse CC0/BY,
  Wikimedia CC0/BY); credits are added to the description automatically. Never other creators'
  YouTube/Instagram content.

## Reel review handoff (after morning render)

GitHub Actions at 07:45 IST renders new media and prepares `content/drafts/instagram/` review packs;
the 13:50 IST run is a quota-reset catch-up. When asked to audit the batch, delegate to
**publishing-prep-coordinator**. It verifies the MP4 preview link, caption, planned date, recommended
IST time and confidence note, and flags missing renders. The pack is a repository review artifact,
not an Instagram in-app Draft. The owner must upload it in Instagram and choose Save draft or the
native scheduler manually. Never call any publishing command or change `PUBLISHING_ENABLED`.

## Analytics routine (Sundays) — "summarise last week's performance"

GitHub Actions has already run `python run.py analytics --collect-only`, which commits
`content/analytics/insights_<date>.json`. Pull first (`git pull`). Delegate the analysis to
**performance-analyst**; it writes `content/analytics/summary_<same date>.md` (max 300 words)
with top performers, underperformers, evidence limitations, next-week recommendations and one
experiment. Then have Team Lead use the existing **best-time-planner** when an explanation or sanity check of the
posting schedule is needed; the Python scorer `agents/best_time/agent.py` is still what writes
`config/posting_schedule.json`. Commit and push the summary.

## Rules

- Official Instagram and YouTube APIs only; no view/sub/engagement bots, sub4sub, or bought traffic.
- Every Short must add real information (routes, costs, timing, trade-offs). No reworded
  copies of other creators' videos, no repetitive template spam: YouTube demonetises that.
- Official Instagram API only; no browser automation, follow/like/DM bots, or scraping Instagram.
- No banned words: hidden gem, paradise, breathtaking, bucket list, wanderlust, vibes.
- No emojis on slides; 0-3 in captions.
- Use only media the owner provided (library), licensed stock, or labelled AI illustrations.
- Never commit `.env` or any token. Secrets live in GitHub Actions secrets.
