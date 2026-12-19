# Chalain Ghoomne – India travel pipeline (Instagram + YouTube)

Instagram [@chalain.ghoomne](https://instagram.com/chalain.ghoomne) ·
YouTube [@ChalainGhoomne](https://youtube.com/@ChalainGhoomne)

An automated pipeline for a Hinglish India-travel channel. Every week it plans topics, writes
carousels, Shorts/Reels and one long YouTube video, renders them with the owner's own photos and
clips, lists everything in a Google Sheet for approval, and posts what is approved. Everything
runs on GitHub Actions and scheduled Claude tasks, so the laptop can stay off.

**Setup guide (browser only):** [docs/SETUP.md](docs/SETUP.md).
Optional local Docker + n8n route: [docs/SETUP_MAC.md](docs/SETUP_MAC.md) (not used).

```
Drive photos/clips ─► ingest ─► library ─┐
trends + seasons ────────────────────────┼─► Claude writes the week (Mon) ─► render (Actions)
                                         │      carousels · Shorts · long video
                                         └─► Google Sheet: pending → you set "approved"
                                                ─► daily publish 18:30 IST ─► Instagram + YouTube
                                                ─► insights (Sun) ─► Claude summary ─► next week
```

## How a week runs

| When (IST) | Who | What |
|---|---|---|
| Daily 06:00 | Action *Ingest media* | Copies new photos/clips from the Drive folders into `media/library` (EXIF/GPS removed) |
| Mon 07:51 | Claude scheduled task | Describes new media, reads trends, writes the plan, 5 carousels, 7 Shorts and 1 long video in Hinglish (`CLAUDE.md`), pushes to `main` |
| On push + daily 13:50 | Action *Render content* | Slides, Story frames, voice-over, music, video edit; queues everything as `pending` |
| Every 3 h | Action *Sheet sync* | Your Sheet edits (status, date, notes) → queue CSVs; new items → Sheet |
| Daily 18:30 | Action *Daily publish* | Posts whatever is approved and due: carousel + Story, Short → YouTube + Reel, long video → YouTube |
| Sun 06:30 | Action *Weekly insights* | Collects Instagram/YouTube stats, checks the Instagram token |
| Sun 07:48 | Claude scheduled task | Writes `content/analytics/summary_<date>.md`, which shapes next week |

**Your part:** open the [approval Sheet](https://docs.google.com/spreadsheets/d/1M4ljPa7UXkfgOZcpKWYWS4_aJUO1QcmjcVOyZrJmfeM)
(Queue tab), watch/look via **Preview**, read **Your notes** (fact-check flags), set **Status** to
`approved` or `rejected`, change **Post date** if you like. Nothing is posted without approval.

## What gets made

**Carousels** (1080×1350, 6–9 slides): built around your own photos. Every text slide also shows a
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
- One publisher run at a time: don't start *Daily publish* twice at once (it can double-post).
- Planned: comment-reply drafts, fact-checker and Hinglish-editor sub-agents.
