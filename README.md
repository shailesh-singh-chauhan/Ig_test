# Chalain Ghoomne – India travel pipeline (Instagram + YouTube)

**Setup (everything on GitHub, approvals in a Google Sheet):** see [docs/SETUP.md](docs/SETUP.md).
Optional local Docker + n8n setup: [docs/SETUP_MAC.md](docs/SETUP_MAC.md).

An automated Instagram content pipeline for an India-travel Creator account.

```
trends  ->  plan  ->  generate + render  ->  approval queue  ->  publish  ->  analytics
(free     (Claude     (Claude + HTML         (queue.csv,         (Instagram    (Insights ->
signals)   + web      template -> PNG)        you review)         Graph API)    Claude summary
           search)                                                               -> next plan)
```

Everything runs on GitHub Actions on a schedule, so it does not depend on your
laptop. Rendered slides are committed to the repo and Instagram fetches them
from `raw.githubusercontent.com` – **the repo must be public** (or set
`MEDIA_BASE_URL` to any other public host).

## Layout

| Path | What |
|---|---|
| `config/brand.yaml` | Handle, voice, pillars, posting days, theme colours, seasonal calendar. **Edit this first.** |
| `pipeline/trends.py` | Reddit + Google Trends + seasonal calendar + own analytics → `content/trends/` |
| `pipeline/plan.py` | Claude picks the week's topics (uses web search to verify dates) → `content/plans/` |
| `pipeline/generate.py` | Claude writes each carousel (structured output) → `content/posts/<id>/post.json` |
| `templates/carousel.html` + `pipeline/render.py` | HTML → 1080×1350 PNG via Playwright, optional Pexels photo |
| `pipeline/approval.py` | `content/queue.csv` – pending / approved / rejected / published |
| `pipeline/publish.py` | Official Instagram Graph API: carousel + Story repost |
| `pipeline/analytics.py` | Insights per post → Claude summary → feeds next week's plan |
| `run.py` | CLI for all of the above |
| `.github/workflows/` | Monday plan+generate · daily publish · Sunday analytics |

## Local setup

```powershell
cd india-travel-ig
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
copy .env.example .env     # then fill in keys
python run.py demo         # renders a sample carousel offline -> content/posts/demo-spiti/
```

`run.py demo` needs no API keys at all. Use it to tweak the template/theme.

## Instagram setup (one time, from a personal device)

1. Instagram app → Settings → Account type → **switch to Creator**.
2. Create a Facebook Page (can be empty) and link it: Instagram → Settings → Sharing to other apps → Facebook.
3. https://developers.facebook.com → My Apps → **Create app** → type *Business*.
4. In the app: add product **Instagram Graph API** (and *Facebook Login for Business*).
5. Tools → **Graph API Explorer**: select your app, add permissions
   `instagram_basic, instagram_content_publish, instagram_manage_insights, pages_show_list, pages_read_engagement`,
   Generate Access Token, log in and grant.
6. Exchange for a long-lived token (60 days):
   `GET https://graph.facebook.com/v21.0/oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=SHORT_TOKEN`
7. Find your IG user id: `GET /me/accounts` → page id → `GET /{page-id}?fields=instagram_business_account`.
8. Put `IG_USER_ID` and `IG_ACCESS_TOKEN` into `.env` locally and into **GitHub → Settings → Secrets → Actions**.

While the app is in *Development* mode this works for accounts that are app admins/testers – that is all you need for your own account. No App Review required.

**Token that does not expire (recommended instead of steps 6-7):** put `IG_APP_ID`, `IG_APP_SECRET`
(App settings → Basic) and the Explorer token as `IG_SHORT_TOKEN` in `.env`, then run
`python run.py ig-token-setup`. It exchanges the token and prints a **Page token with no expiry
date** plus your `IG_USER_ID`; store those two as secrets. A plain long-lived user token dies
after ~60 days and publishing would stop. The Sunday workflow runs `ig-token-check` and alerts
you if the token is invalid, expiring, or missing permissions.

## Two ways to run the Claude steps

| | A. API key | B. Claude Code routines (default here) |
|---|---|---|
| Planning + writing carousels | GitHub Action `weekly-plan.yml` calls the Claude API | A scheduled Claude Code cloud routine follows `CLAUDE.md`, writes the JSON, runs `run.py enqueue`, commits |
| Weekly summary | Action calls the Claude API | Action collects insights (`--collect-only`); a Sunday routine writes `summary_*.md` |
| Daily publish | GitHub Action | GitHub Action (same) |
| Needs | `ANTHROPIC_API_KEY`, or free `GEMINI_API_KEY` (see below) | Claude subscription + repo connected at claude.ai/code |

Mode B is what the workflows are set to. `weekly-plan.yml` is kept as a manual workflow for mode A.

## Writer without an Anthropic key: Gemini free tier

Everything Claude writes in routine mode can instead be written on GitHub Actions by Google
Gemini's free tier (`pipeline/writer.py`): the monthly seasonal calendar, the weekly plan,
carousels, Shorts and long-video scripts (`pipeline/storywriter.py`, using the same rules as the
"Story videos" section of CLAUDE.md) and the Sunday summary.

1. aistudio.google.com → **Get API key** (free, no card). Sign in with a personal Google account.
2. GitHub → Settings → Secrets → Actions: `GEMINI_API_KEY`. Variables: `WRITER` = `gemini`.
3. Actions → *Weekly plan + write* → **Run workflow** once to test (the first step,
   `writer-check`, makes one tiny request). After that it runs every Monday 08:00 IST, then starts
   *Render content*; the Sunday insights job writes the summary too.

Facts are checked with Google Search grounding in a separate research step; whatever can't be
verified ends up in `fact_check_notes`, which you see in the approval queue. Free-tier limits are
respected (calls spaced ~7 s, 429s retried, a second model tried if the first is out of quota).
Model names change: set the `GEMINI_MODEL` variable or `writer.gemini_models` in `brand.yaml` to a
current free model from AI Studio. Google may use free-tier prompts to improve its products; the
prompts here are public travel content only. With a Claude Code routine instead, leave `WRITER` unset.
Not covered in Gemini mode: describing your *own* uploaded photos/videos (`media-describe`).

## GitHub Actions setup

Secrets: `IG_USER_ID`, `IG_ACCESS_TOKEN`, optional `PEXELS_API_KEY` (mode A also needs `ANTHROPIC_API_KEY`).
Shorts add `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.
Alerts (optional): `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
Variables (optional): `AUTO_APPROVE` (`false` default), `STORY_REPOST` (`true` default).

Schedule (IST): Monday 08:00 plan+generate (routine) · every day 18:30 publish (Action) · Sunday 06:30 insights (Action) + 08:00 summary (routine).
Change posting days/time in `brand.yaml` and the cron lines.

## Weekly routine (10–15 min)

1. Monday morning the bot commits `content/posts/<id>/slide_*.png` + `caption.txt` and adds rows to `content/queue.csv` as `pending`.
2. Look at the slides (GitHub web UI works from a phone). Check anything in the `notes` column (Claude's fact-check flags).
3. Approve: edit `queue.csv` status → `approved` (or locally `python run.py approve <id>` / `approve all`, then push). Reject what you don't like.
4. Daily 18:30 IST the publisher posts the next approved item that is due, and reposts the cover to Stories.
5. Sunday the analytics summary lands in `content/analytics/summary_*.md` and shapes next week's plan.

To edit a post: change `post.json`, run `python run.py render <id>`, commit.

Set `AUTO_APPROVE=true` only once you trust the output.

## Costs (approx.)

Claude: 5 carousels + plan + analytics ≈ $1–3 / week with `claude-opus-5-5`. Pexels: free. GitHub Actions: free tier is plenty. Instagram API: free.

## Rules this pipeline respects

- Official Graph API only (no browser automation of Instagram).
- No auto-follow / auto-like / DM automation.
- Stock photos from Pexels (licence allows commercial use; credit saved in `photo_credit.txt`).
- Claude flags uncertain numbers in `fact_check_notes` → `queue.csv notes`. Check them.

## Shorts, Reels and YouTube (Phase 2)

```
Monday routine writes content/shorts/<id>/short.json  (script: hook, scenes, captions, b-roll queries)
  -> push triggers "Render content" Action: ElevenLabs narration in your voice + Pexels portrait footage
     + headline/caption overlays -> 1080x1920 MP4 -> uploaded to the "shorts-media" release
  -> you watch it on the Releases page (phone is fine) and set status=approved in content/shorts/queue.csv
  -> daily Action uploads it to YouTube (as a Short) and to Instagram as a Reel, with cross-links
```

Try it offline: `python run.py short-demo` renders a silent sample to `content/shorts/demo-spiti-short/`.

### ElevenLabs (your voice)
1. elevenlabs.io → Voices → Add voice → **Instant voice clone**. Upload 2–5 minutes of clean speech
   (quiet room, phone held close, read any travel text naturally). Paid plan needed for cloning.
2. Copy the voice's **Voice ID**; create an API key.
3. GitHub secrets: `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`. Also add `PEXELS_API_KEY` (free) for real footage.

### YouTube
1. Create the channel (YouTube app → Create a channel). Same name/handle as Instagram if you can.
2. console.cloud.google.com → new project → enable **YouTube Data API v3**.
3. OAuth consent screen: External; add yourself as a test user; then **Publish app** ("In production").
   Otherwise the refresh token stops working after 7 days.
4. Credentials → Create OAuth client ID → **Desktop app**. Put the ID/secret in `.env` on a personal computer.
5. `python run.py youtube-auth` → sign in with the channel's Google account → copy the printed refresh token.
6. GitHub secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.
7. **Audit:** Google locks API uploads from unaudited projects to *private*. Submit the YouTube API
   audit form (Google Cloud → YouTube Data API → Quotas → "request audit"; describe it as uploading your
   own channel's videos). Until it's approved, videos land as private in YouTube Studio and you press
   Publish there (or upload the MP4 from the Releases page with the YouTube app). After approval set the
   repo variable `YT_PRIVACY=public`.
8. Quota: 10,000 units/day; one upload costs ~1,600, so up to 6 uploads a day. We do 1.

### Linking the two channels
- Set `links.instagram` and `links.youtube` in `config/brand.yaml`; every Short description points to
  Instagram and every Reel caption points to YouTube.
- By hand, once: Instagram bio link → YouTube channel; YouTube channel → Customise → Links → Instagram.

### What actually grows the channels
Daily Shorts that hold viewers past 3 seconds and get rewatched, consistent topic (India travel),
and long-form videos later for watch hours. The Sunday summary now ranks Shorts by YouTube views and
Reel reach so next week's scripts follow what works. No bots, sub-for-sub, or bought views: YouTube
removes those and they disqualify the channel from the Partner Program.

Monetisation needs 1,000 subscribers plus 4,000 watch hours in 12 months, or 10M Shorts views in 90 days.

## Your own photos and videos

Real pictures from your trips are what make the account worth following; the pipeline is built
around them. Stock footage is only a fallback, and AI images are only for things a camera can't
show (route maps, packing lists), always badged "AI ILLUSTRATION" with a caption disclosure.

**Adding media (from your phone):**
- **Google Drive (best for videos):** make a folder, e.g. `IG media inbox`, and put its id (the
  last part of the folder URL) in the `DRIVE_FOLDER_ID` secret. Drop photos and clips there from
  the Drive app. The *Ingest media* Action picks them up every morning. Uses the same Google
  OAuth as YouTube: add the Drive API to that Cloud project and re-run `youtube-auth` once.
- **GitHub upload (photos, small clips under 25 MB):** upload into `media/inbox/` on github.com.

Ingest strips EXIF and GPS from photos (your home location is not published), keeps a 2160 px
copy and thumbnails in `media/library/`, and stores video originals in the `media-library`
release (or leaves them in Drive). On Monday the routine looks at each thumbnail, records what
and where it is, and plans that week's carousels and Shorts around the best items.

- `photo` slides: full-bleed photo with a short caption, between the text slides.
- Shorts: your clips play behind the narration from the best moment; landscape clips are shown
  whole on a blurred fill, photos get a slow zoom.
- Tips: shoot vertical when you can, hold each shot 5+ seconds, and note places in the file name
  (`kaza-monastery.jpg`) so they are never mislabelled. Avoid close-ups of strangers.

**AI illustrations (optional):** Google AI Studio key in the `GEMINI_API_KEY` secret (a few
rupees per image). Without it, those slides simply stay text-only.

## Story videos: Shorts and long YouTube from one engine

`content/videos/<id>/story.json` describes a video as beats (narration, on-screen text, visual
ideas). `python run.py story-render <id>` then:

1. narrates each beat with your ElevenLabs voice and gets per-word timestamps;
2. scores every word boundary as a cut point (sentence ends, emphasis words, numbers, pauses,
   music beats) and picks the cuts with dynamic programming so shots stay near the target length
   (Shorts ~2 s, hooks ~1.3 s, long videos ~4.5 s, faster on high-energy beats);
3. fills each shot: your own clip or photo, else the best-ranked licensed stock across Pexels,
   Pixabay, Unsplash, Openverse and Wikimedia Commons, else a labelled AI illustration, else a
   branded card; no asset repeats within 3 shots; clips start at their best moment and short
   clips are slowed or looped; stills get rotating Ken Burns moves; mismatched aspect ratios sit
   whole on a blurred fill;
4. adds overlays: Shorts get headlines, word-synced captions and a progress bar; long videos get
   lower-thirds, chapter cards, a handle watermark, an `.srt` subtitle file and YouTube chapter
   timestamps;
5. mixes narration with optional music from `media/music/` (ducked under the voice, -14 LUFS).

6. **finishing** (`pipeline/finish.py`, settings in `video_style` in `brand.yaml`):
   - *colour grading*: each clip is corrected from a sampled frame (white balance, exposure,
     levels) so footage from different sources matches, then one warm channel look is applied;
   - *transitions*: hard cuts inside a beat; at beat changes zoom-throughs and whip-pans on
     Shorts, a flash on high-energy reveals, crossfades on calm long-form beats. Captions stay
     steady across them, and timing stays frame-exact with the narration;
   - *sound effects*: synthesised (no licences needed) whooshes on transitions and maps, a hit
     on the hook, pops on new headlines, ticks as a map route reaches each stop;
7. **animated route maps** (`pipeline/routemap.py`): a visual with `route: ["Shimla", "Reckong Peo",
   "Kaza"]` becomes a map where the real road line draws itself, stops pop in with their names, and
   a chip shows the distance. Place coordinates come from `config/geocache.json` (committed, grows
   over time) or OpenStreetMap Nominatim; roads from the public OSRM server; both cached. No
   country/state borders are drawn, so there's no tile licence to worry about and no risk of a
   wrong border of India. Drive times are not shown because routing engines underestimate hill roads.

Keys (all optional, more keys = better footage): `PEXELS_API_KEY`, `PIXABAY_API_KEY`,
`UNSPLASH_ACCESS_KEY`. Openverse and Wikimedia Commons need none. Music: only tracks you hold
rights to (YouTube Audio Library, Pixabay Music).

Try it without any keys: `py run.py story-demo short` or `py run.py story-demo long --offline`.

**Weekly flow:** Monday's routine writes the week's story Shorts (daily) and one long video
(Saturday) into `content/videos/`. The *Render content* Action voices and renders them: Shorts go to
the `shorts-media` release and `content/shorts/queue.csv`; long videos (with `.srt` subtitles and a
thumbnail) go to the `video-media` release and `content/videos/long_queue.csv`, all as `pending`.
Watch them, set `approved`, and *Daily publish* uploads them: Shorts to YouTube + Instagram Reels,
long videos to YouTube with subtitles, chapters and custom thumbnail (needs a phone-verified
channel). Re-run `youtube-auth` once after this update: captions need an extra permission.

## Alerts on your phone (Telegram, optional but recommended)

GitHub emails you when a scheduled workflow fails. For instant pings, create a Telegram bot
(@BotFather → /newbot), send it one message, read your chat id from
`https://api.telegram.org/bot<TOKEN>/getUpdates`, and add the secrets `TELEGRAM_BOT_TOKEN` and
`TELEGRAM_CHAT_ID`. You then get:

- after each render: what is waiting for approval, with a link to the queue file to approve it;
- every evening: a warning if the next two posting days have nothing approved;
- any failed workflow (publish, render, ingest, token check) with a link to the run.

`python run.py status` prints the same overview locally.

## Affiliate links (income from day one)

Fill `affiliate.links[].url` in `config/brand.yaml` with your own tracking links (Travelpayouts
covers Booking.com, Agoda, Klook, Airalo and more with one account; Amazon Associates India for
gear). Each YouTube description gets up to 4 links whose keywords match that video (a hotel link
on a stays video), plus any `always: true` link, followed by the disclosure line. Instagram
captions can't hold links, so set `affiliate.instagram_line` (e.g. "Hotel and train links: link
in bio") and put a link-in-bio page on your profile. Empty urls are skipped.

## Trend signals

`python run.py trends` collects: Google and YouTube search autocomplete for this and next
month's seasonal places (what people actually type: "goa trip cost per person for 3 days"), the
most-viewed India travel videos of the last 14 days (needs the `YT_*` secrets), Google Trends,
and Reddit RSS (Reddit often rate-limits or blocks cloud servers, so treat it as a bonus).

## Nothing fixed: calendar, research and settings

- **Seasonal calendar learns.** `brand.yaml` `seasons` is only a seed. Once a month (every
  `seasons_refresh_days`) the Monday routine refreshes `config/seasons.json` for the next three
  months from month-level search data, our best-performing places and web-verified festival
  dates (`run.py seasons-due / seasons-context / seasons-validate`; API mode: `seasons-refresh`).
  The trend scanner uses the learned calendar first.
- **Research follows results.** `pipeline/performance.py` reads the latest insights: pillars that
  perform better get their search patterns probed first, and places from our best posts and
  videos are researched before the calendar's. With no data yet, everything is neutral.
- **Settings in one file.** Region, search patterns, noise filter, YouTube research queries, API
  version, map services, fonts, grading looks, transition lengths, sound levels, shot pacing and
  route-map timing all live in `config/brand.yaml` (current values are the defaults).

## Phase 3 (planned)

- HeyGen-style talking avatar Reels
- Comment-reply drafts
