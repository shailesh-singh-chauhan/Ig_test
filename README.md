# Chalain Ghoomne – India travel pipeline (Instagram + YouTube)

Instagram [@chalain.ghoomne](https://instagram.com/chalain.ghoomne) ·
YouTube [@ChalainGhoomne](https://youtube.com/@ChalainGhoomne)

An automated pipeline for a Hinglish India-travel channel. Every week it plans topics, writes
carousels, Shorts/Reels and one long YouTube video, renders them with the owner's own photos and
clips, lists everything in a Google Sheet for approval, and posts what is approved. Everything
runs on GitHub Actions and scheduled Claude tasks, so the laptop can stay off.

**Setup guide (browser only):** [docs/SETUP.md](docs/SETUP.md).
Optional local Docker + n8n route: [docs/SETUP_MAC.md](docs/SETUP_MAC.md) (not used). AI image/video fallback: [docs/AI_MEDIA_FALLBACK.md](docs/AI_MEDIA_FALLBACK.md).

```
media/inbox photos/clips ─► ingest ─► library ─┐
trends + seasons ────────────────────────┼─► Claude writes the week (Mon) ─► render (Actions)
                                         │      carousels · Shorts · long video
                                         └─► Google Sheet: pending → you set "approved"
                                                ─► daily publish 18:30 IST ─► Instagram + YouTube
                                                ─► insights (Sun) ─► Claude summary ─► next week
```

## How a week runs

| When (IST) | Who | What |
|---|---|---|
| Daily 06:00 | Action *Ingest media* | Copies new photos/clips from `media/inbox` into `media/library` (EXIF/GPS removed) |
| Mon 07:51 | Claude scheduled task | Describes new media, reads trends, writes the plan, 5 carousels, 7 Shorts and 1 long video in Hinglish (`CLAUDE.md`), pushes to `main` |
| On push + daily 13:50 | Action *Render content* | Slides, Story frames, voice-over, music, video edit; queues everything as `pending` |
| Every 3 h | Action *Sheet sync* | Your Sheet edits (status, date, notes) → queue CSVs; new items → Sheet |
| Every 30 min, 07:00–23:30 | Action *Daily publish* | At each format's slot from the posting schedule: carousel + Story, Short → YouTube + Reel, long video → YouTube (approved and due only) |
| Sun 06:30 | Action *Weekly insights* | Collects Instagram/YouTube stats, checks the Instagram token, then the **best-time agent** updates the posting schedule |
| Sun 07:48 | Claude scheduled task | Writes `content/analytics/summary_<date>.md`, which shapes next week |

**Your part:** open the [approval Sheet](https://docs.google.com/spreadsheets/d/1M4ljPa7UXkfgOZcpKWYWS4_aJUO1QcmjcVOyZrJmfeM)
(Queue tab), watch/look via **Preview**, read **Your notes** (fact-check flags), set **Status** to
`approved` or `rejected`, change **Post date** if you like. Nothing is posted without approval.
Approve before the day's slot; a manual **Run workflow** on *Daily publish* posts approved items
right away.

## Posting times: the best-time agent

[`agents/best_time/`](agents/best_time/README.md) works out the best time to post for each
weekday, separately for carousels, Reels and long videos, and writes
`config/posting_schedule.json`. It runs every Sunday and blends: when your followers are online
(Instagram gives this from 100 followers), how your own posts did by posting hour, and a starting
assumption for an Indian audience (evening peak) that fades out as real data arrives. Current
schedule: `python run.py schedule`. Claude Code sub-agent for reviewing/explaining it:
`.claude/agents/best-time-planner.md`.

Starting schedule (IST, assumption until data comes in):

| | Carousel | Reel / Short | Long video |
|---|---|---|---|
| Mon–Fri | 20:30 | 18:30 | (22:30) |
| Sat–Sun | 20:30 | 11:00 | 18:30 (Sat) |

## What gets made

**Trend-style carousels** (`layout: styled`): photo-led posts in styles that travel creators are
using now. Each style is a JSON spec in `config/styles/` (cover/slide/CTA layout, colour grade,
fonts, colours, and the kind of photos that suit it). Photos come from your library or licensed
stock and are ranked by how well their colours fit the style; phone watermarks are cropped away;
details go in the caption. Engine: `pipeline/styles.py`. Starter styles: split-letters-moody,
film-polaroid, magazine-cover, cinematic-title. To refresh them from current trends and make one,
ask Claude in this repo: *"Check trends for new carousel styles and make one"* (skill:
`.claude/skills/trend-carousel/SKILL.md`). Commands: `style-list`, `style-validate`,
`style-pick <style> --place Shimla`, `style-preview <post-id>`. At most one styled post a week.

**Guide carousels** (1080×1350, 6–9 slides): built around your own photos. Every text slide also shows a
dimmed photo of the same place (more of your shots, else licensed stock, credited in the caption).
AI illustrations only for maps/concepts, badged "AI ILLUSTRATION". Each post also gets a 9:16
Story image (`story.png`): slide 1 as a card, "NEW POST" above, "Pura post profile pe dekho" below.

**Shorts / Reels** (9:16, ≤ 58 s) and **long videos** (16:9, 6–13 min) from one story engine
(`pipeline/storyteller.py`, `editor.py`, `finish.py`):
- Hinglish voice-over: free Google Gemini TTS now; ElevenLabs (your cloned voice) automatically
  when its keys are added.
- Cuts on natural speech points and music beats; own clips first, then licensed stock (Pexels,
  Pixabay, Unsplash, Openverse, Wikimedia), then labelled AI illustrations or branded cards.
- Word-synced captions, headlines, progress bar (Shorts); chapters, lower-thirds, `.srt`
  subtitles and a thumbnail (long videos).
- Colour grading, transitions, synthesised sound effects, animated route maps (OpenStreetMap).
- **Music:** tracks from a Drive "Music" folder if present, else original royalty-free music
  generated per video (`pipeline/musicgen.py`: upbeat for Shorts, calm for long videos).
- **Instagram music on Reels:** the Reel uses a voice-only copy and attaches a song from
  Instagram's licensed library via the Audio API (travel/Hindi/lofi searches, then trending), at
  volume 25 under the voice. Falls back to our own music. Only tracks Instagram licenses for apps
  are available (no big Bollywood hits), and the API offers music for Reels only, not carousels
  or Stories. Settings: `instagram_music` in `config/brand.yaml`.
- AI clips (made by hand in Kling, dropped in a Drive "AI" folder) are marked `ai_generated`,
  used only for scenery/hooks, and disclosed in captions automatically.

## Secrets (GitHub → Settings → Secrets → Actions)

| Secret | For | Status |
|---|---|---|
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | YouTube uploads (channel account) | set |
| `DRIVE_REFRESH_TOKEN_1`, `DRIVE_REFRESH_TOKEN_2` | Drive folders + Sheet (personal accounts, read-only Drive) | set |
| `GEMINI_API_KEY` | Free voice-over (and optional AI images) | set |
| `IG_USER_ID`, `IG_ACCESS_TOKEN` | Instagram (Page token, never expires) | set |
| `PIXABAY_API_KEY` | Better stock photos/clips | add when possible |
| `UNSPLASH_ACCESS_KEY` | More stock photos | optional |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | Your cloned voice (~$6/month) | later |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Phone alerts | optional |

Variables (optional): `YT_PRIVACY` (`public` after Google's API audit; until then uploads are
private), `AUTO_APPROVE` (`false`), `STORY_REPOST` (`true`). Never paste keys in chat or commit
`.env`.

## Instagram setup (done; for reference)

Meta app *Chalain Ghoomne Publisher* (Development mode is enough for your own account), use case
"Manage messaging & content on Instagram" with **API setup with Facebook login**. Graph API
Explorer → permissions `instagram_basic, instagram_content_publish, instagram_manage_insights,
pages_show_list, pages_read_engagement, business_management` → Generate Access Token → Access
Token Debugger → **Extend** → Explorer `me/accounts?fields=name,access_token,instagram_business_account`:
the Page `access_token` is `IG_ACCESS_TOKEN` (Expires: Never), `instagram_business_account.id`
is `IG_USER_ID`. Or run `python run.py ig-token-setup` with `IG_APP_ID`, `IG_APP_SECRET`,
`IG_SHORT_TOKEN`. The Sunday run checks the token.

## Media from your phone

Put photos/clips in the Drive folders listed under `drive.folders` in `config/brand.yaml`
(a folder named "AI…" = AI clips, "Music…" = music tracks). **The repo is public**: Instagram
downloads slides from it, so only add photos you're happy to publish. Tips: shoot vertical, hold
shots 5+ s, name files by place (`kaza-monastery.jpg`), turn off camera watermarks.

## Layout

| Path | What |
|---|---|
| `CLAUDE.md` | Instructions the Monday/Sunday Claude tasks follow |
| `config/brand.yaml` | Name, handle, Hinglish voice, pillars, slots, theme, music, Drive folders, Sheet id |
| `config/seasons.json` | Seasonal calendar, refreshed monthly |
| `config/posting_schedule.json` | Posting time per weekday and format (written by the best-time agent) |
| `agents/best_time/` | Best-time-to-post agent ([README](agents/best_time/README.md)) |
| `.claude/agents/` | Claude Code sub-agents (`best-time-planner`) |
| `content/posts/<id>/` | `post.json`, `slide_NN.png`, `story.png`, `caption.txt` |
| `content/videos/<id>/` | `story.json` (+ renders in the `shorts-media` / `video-media` releases) |
| `content/queue.csv`, `content/shorts/queue.csv`, `content/videos/long_queue.csv` | Approval queues (mirrored in the Sheet) |
| `pipeline/` | trends, library, render, storyframe, storyteller, editor, voice, music, musicgen, publish, youtube, sheet, analytics… |
| `run.py` | CLI for everything (`python run.py -h`) |
| `.github/workflows/` | ingest, render, sheet-sync, daily-publish, weekly-analytics, sheet-setup, weekly-plan (backup writer) |

Try locally without keys: `python run.py demo` (carousel), `python run.py story-demo short --offline`.

## Costs

Claude: your plan (two scheduled tasks a week). GitHub Actions: free (public repo). Gemini TTS,
YouTube API, Instagram API, generated music: free. Optional: ElevenLabs Starter ~$6/month.
The free Gemini voice quota covers a few videos a day, so a full week may take 2–3 days to render.

## Rules

- Official Instagram and YouTube APIs only; no bots, bought views or Instagram scraping.
- Only your own media, licensed stock (credited automatically) or labelled AI.
- AI clips disclosed; YouTube "altered or synthetic content" is set when needed.
- Every Short carries real information; no reworded copies of other creators.
- No banned words (hidden gem, paradise, breathtaking, bucket list, wanderlust, vibes); no emojis on slides.

## Known limits / next steps

- YouTube uploads stay private until Google approves the API audit.
- Only one *Daily publish* runs at a time (a second one waits), and each format posts at most once
  per day on the schedule.
- GitHub can start scheduled runs 5–30 minutes late.
- Planned: comment-reply drafts, fact-checker and Hinglish-editor sub-agents.
