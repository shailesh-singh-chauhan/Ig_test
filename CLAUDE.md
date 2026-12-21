# India Travel IG — instructions for Claude Code (local sessions and cloud routines)

This repo is an Instagram + YouTube pipeline for India travel: carousels, Shorts/Reels, built
around the owner's own photos and clips (media/library), with AI illustrations only where a
camera can't help. In **agent-driven mode** there is no Anthropic
API key: *you* (the Claude Code agent) do the planning and writing, and the Python scripts do
trends, rendering, queueing, publishing and insights. Instagram publishing runs on GitHub
Actions and never involves you.

Setup in any fresh checkout:
    pip install -r requirements.txt && python -m playwright install --with-deps chromium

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
3. Write `content/plans/<week_of>.json` matching the WeeklyPlan schema.
4. For each topic write `content/posts/<YYYYMMDD>-<slug>/post.json` matching the Carousel
   schema, where YYYYMMDD is that topic's posting slot. Follow the brand voice. Limits:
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
   **Two layouts** (`layout` in post.json): `guide` (default: text slides with photos, for costs,
   itineraries, how-tos) and `gallery` (photo-led, like a travel photographer's post: split-panel
   cover with `cover_word` in big letters over `cover_photo_ids`, one photo per letter, optional
   `cover_words` under each letter; then 6-8 full-bleed photo slides whose `title` is only a tiny
   location label; a photo `cta`; every slide needs an own `photo_id`, quality >= 4, moody/golden/
   blue-hour shots first; all the useful information goes in the caption). Make at most one
   `gallery` post a week, only for a place with 7+ quality >= 4 photos, and never reuse a cover set.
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
6. Commit everything under `content/` and `media/library/` (and `config/seasons.json` /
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

## Analytics routine (Sundays) — "summarise last week's performance"

GitHub Actions has already run `python run.py analytics --collect-only`, which commits
`content/analytics/insights_<date>.json`. Pull first (`git pull`). Read the newest insights
file (carousels under `posts`, Shorts under `shorts`, long videos under `long_videos`, with YouTube views and Reel insights) and write `content/analytics/summary_<same date>.md` (max 300 words): top 3 posts and
why they likely worked, what underperformed, five concrete topic/format recommendations for
next week, one experiment. Rank by saves and shares first, reach second. If the insights file
has no posts yet, write a one-line summary saying so. Commit and push.

## Rules

- Official Instagram and YouTube APIs only; no view/sub/engagement bots, sub4sub, or bought traffic.
- Every Short must add real information (routes, costs, timing, trade-offs). No reworded
  copies of other creators' videos, no repetitive template spam: YouTube demonetises that.
- Official Instagram API only; no browser automation, follow/like/DM bots, or scraping Instagram.
- No banned words: hidden gem, paradise, breathtaking, bucket list, wanderlust, vibes.
- No emojis on slides; 0-3 in captions.
- Use only media the owner provided (library), licensed stock, or labelled AI illustrations.
- Never commit `.env` or any token. Secrets live in GitHub Actions secrets.
