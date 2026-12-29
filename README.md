# Chalain Ghoomne – India travel pipeline (Instagram + YouTube)

Instagram [@chalain.ghoomne](https://instagram.com/chalain.ghoomne) ·
YouTube [@ChalainGhoomne](https://youtube.com/@ChalainGhoomne)

An automated pipeline for a Hinglish India-travel channel. Every week it plans topics, writes
carousels, Shorts/Reels and one long YouTube video with a configurable API writer (OpenAI GPT by
default; Claude Opus 5.5 and Gemini are switchable), renders them with the owner's own photos and
clips, and prepares review packs in a Google Sheet. Reels get a caption, video preview and recommended
posting time each morning. **Nothing is uploaded or published automatically.**

**Setup guide (browser only):** [docs/SETUP.md](docs/SETUP.md).
Optional local Docker + n8n route: [docs/SETUP_MAC.md](docs/SETUP_MAC.md) (not used). AI image/video fallback: [docs/AI_MEDIA_FALLBACK.md](docs/AI_MEDIA_FALLBACK.md). [Thumbnail and Higgsfield motion operations](docs/AI_MEDIA_OPERATIONS.md) (owner-gated). WhatsApp review alerts: [docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md). [Reconcile the Sheet against live Instagram and YouTube uploads](docs/PLATFORM_RECONCILIATION.md).

```
media/inbox photos/clips ─► ingest ─► library ─┐
trends + seasons ────────────────────────┼─► API writer creates the week (Mon) ─► render (Actions)
                                         │      carousels · Shorts · long video
                                         └─► Google Sheet + Reel review pack: pending → you review
                                                ─► manually save as Instagram draft / schedule in app
                                                ─► insights (Sun) ─► API-writer summary ─► next week
```

## AI Studio v2 foundation

A clean orchestration layer is being developed alongside the existing production pipeline. It defines the multi-agent production graph, durable run manifests and fail-closed cost/publishing policies without replacing the current renderer or enabling paid services.

Architecture and implementation phases: [docs/AI_STUDIO_ARCHITECTURE.md](docs/AI_STUDIO_ARCHITECTURE.md).

Local-first quick start (no Higgsfield or cloud AI key required): install [Ollama](https://ollama.com/), run `ollama pull qwen2.5:7b`, then `python -m studio.cli doctor`. Create a video script with `python -m studio.cli write-story --topic "Rajasthan by train" --format short`, or attempt the full local render with `python -m studio.cli produce --topic "Rajasthan by train" --format short`. For the browser dashboard, set `STUDIO_TOKEN` in `.env`, run `python studio/server.py`, and open `http://localhost:8765/dashboard`. Paid generation and public publishing remain disabled.

### Run production entirely on GitHub (no Mac setup)

Use the **Actions** tab → **Chalain Ghoomne — Cloud Video Production** → **Run workflow**.
Enter a travel topic, choose Short or Long, and start the run. GitHub provisions a temporary
Ubuntu runner, installs FFmpeg and eSpeak NG, starts Ollama, downloads the selected model,
writes the script, renders the video, and uploads the output folder as a downloadable workflow
artifact. No Higgsfield, Pexels, Gemini, ElevenLabs or publishing credentials are required for
this basic cloud run. Without a stock API key or your own media, the renderer may use branded
graphic backgrounds rather than destination footage. The GitHub runner is temporary; the model
is downloaded again on later runs. Artifacts are retained for 14 days. Nothing is published.

Workflow file: [studio-cloud-produce.yml](.github/workflows/studio-cloud-produce.yml).

Create a planning manifest (no external API calls): `python -m studio.cli plan --topic "Rajasthan hidden gems"`.

## Specialist agent team

The Claude Code team is led by **Team Lead**, which directs the specialist agents, coordinates safe
repairs through Pipeline Engineer, verifies checks and escalates only owner-only blockers. The team
covers travel research, fact-checking, writing, Hinglish editing, visual direction, quality review,
Reel review preparation, performance analysis and best-time planning. These are nested Claude Code
sub-agents, not always-on background services.

[Agent roster, responsibilities and recovery workflow](docs/AGENT_TEAM.md). Use the Team Lead through
the Claude Code routine in `CLAUDE.md`; the GitHub API-writer workflow uses the selected OpenAI,
Anthropic or Gemini API directly and does not invoke Claude Code sub-agents.
[API writer setup and provider switching](docs/WRITER_PROVIDERS.md).

## How a week runs

| When (IST) | Who | What |
|---|---|---|
| Daily 06:00 | Action *Ingest media* | Copies new photos/clips from `media/inbox` into `media/library` (EXIF/GPS removed) |
| Mon 08:00 | Weekly plan + write workflow | Uses the configured API writer (OpenAI by default) for the plan, carousels, 7 Shorts and 1 long video; pushes to `main` |
| On push + daily 07:45 | Action *Render content* | Morning slides, Shorts/Reels, voice-over, music and video; creates Reel review packs with captions and suggested times |
| Daily 13:50 | Action *Render content* | Quota-reset catch-up for items not completed in the morning |
| Every 3 h | Action *Sheet sync* | Your Sheet edits (status, date, notes) → queue CSVs; new items → Sheet |
| No automatic publisher | — | Publishing workflows are disabled; `approved` is an internal review status only |
| Sun 06:30 | Action *Weekly insights* | Collects Instagram/YouTube stats, checks the Instagram token, then the **best-time agent** updates the posting schedule |
| Sun 07:48 | Weekly insights workflow | Uses the configured API writer for `content/analytics/summary_<date>.md`, which shapes next week |

**Your part:** open the [approval Sheet](https://docs.google.com/spreadsheets/d/1M4ljPa7UXkfgOZcpKWYWS4_aJUO1QcmjcVOyZrJmfeM)
(Queue tab), watch via **Preview**, open the **Draft pack** link for the caption and recommended time,
read **Your notes** (fact-check flags), then set **Status** to `approved` or `rejected` for your own
tracking. To put a Reel into Instagram, upload it in the app and choose **Save draft** or use Instagram's
native scheduler yourself. The GitHub workflow does not upload, schedule or publish it.

## Posting times: the best-time agent

[`agents/best_time/`](agents/best_time/README.md) works out the best time to post for each
weekday, separately for carousels, Reels and long videos, and writes
`config/posting_schedule.json`. It runs every Sunday and blends: when your followers are online
(Instagram gives this from 100 followers), how your own posts did by posting hour, and a starting
assumption for an Indian audience (evening peak) that fades out as real data arrives. Current
schedule: `python run.py schedule`. Claude Code sub-agent for reviewing/explaining it:
`.claude/agents/best-time-planner.md`.

The Sheet's **Recommended time (IST)** is calculated from this schedule for each item's planned date.
The current model has only 2 followers and 4 recent posts in its sample, so its Reel timing is marked
**low confidence** and is still mostly a general-audience assumption. Instagram's follower-online
insight is not available until the account reaches 100 followers. Treat the slot as a starting point,
not a guaranteed best time.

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
- **Instagram music on Reels:** choose licensed audio manually when you upload/save the Reel in
  Instagram. The review pack contains the rendered video and caption; it does not create a native
  Instagram draft or select audio inside the app.
- AI clips (made by hand in Kling, dropped in a Drive "AI" folder) are marked `ai_generated`,
  used only for scenery/hooks, and disclosed in captions automatically.

## Secrets (GitHub → Settings → Secrets → Actions)

| Secret | For | Status |
|---|---|---|
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | YouTube uploads (channel account) | set |
| `DRIVE_REFRESH_TOKEN_1`, `DRIVE_REFRESH_TOKEN_2` | Drive folders + Sheet (personal accounts, read-only Drive) | set |
| `OPENAI_API_KEY` | Default API writer for plans, carousels and video scripts | add |
| `ANTHROPIC_API_KEY` | Optional switch to Claude Opus 5.5 | when ready |
| `GEMINI_API_KEY` | Gemini writer fallback, free voice-over and optional AI images | set |
| `IG_USER_ID`, `IG_ACCESS_TOKEN` | Instagram insights / best-time analysis; publishing remains disabled | set |
| `PIXABAY_API_KEY` | Better stock photos/clips | add when possible |
| `UNSPLASH_ACCESS_KEY` | More stock photos | optional |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | Your cloned voice (~$6/month) | later |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Phone alerts | optional |

Variables (optional): `WRITER_PROVIDER` (`openai` by default; set to `claude` to use Opus 5.5 once
`ANTHROPIC_API_KEY` is added, or `gemini`), `OPENAI_MODEL`, `CLAUDE_MODEL`, `YT_PRIVACY`,
`AUTO_APPROVE` (`false`, internal queue only), `PUBLISHING_ENABLED` (`false`), and `STORY_REPOST` (`true`). Optional WhatsApp review alerts use `WHATSAPP_NOTIFICATIONS_ENABLED=false`
until Meta setup is complete. Keep `PUBLISHING_ENABLED=false` for review-only operation. Never paste
keys in chat or commit `.env`.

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
| `agents/best_time/` | Executable best-time scoring agent ([README](agents/best_time/README.md)) |\n| `docs/AGENT_TEAM.md` | Team Lead, specialist roster, handoffs and recovery boundaries |\n| `docs/WHATSAPP_SETUP.md` | Meta WhatsApp Cloud API setup for ready-for-review alerts |
| `.claude/agents/` | Team Lead + specialist sub-agents (research, fact-check, writing, editing, visuals, QA, Pipeline Engineer, Reel prep, performance, best-time) |
| `content/posts/<id>/` | `post.json`, `slide_NN.png`, `story.png`, `caption.txt` |
| `content/videos/<id>/` | `story.json` (+ renders in the `shorts-media` / `video-media` releases) |
| `content/queue.csv`, `content/shorts/queue.csv`, `content/videos/long_queue.csv` | Approval queues (mirrored in the Sheet) |
| `pipeline/` | trends, library, render, storyframe, storyteller, editor, voice, music, musicgen, publish, youtube, sheet, analytics… |
| `run.py` | CLI for everything (`python run.py -h`) |
| `.github/workflows/` | ingest, render, sheet-sync, daily-publish, weekly-analytics, sheet-setup, weekly-plan (backup writer) |

Try locally without keys: `python run.py demo` (carousel), `python run.py story-demo short --offline`.

## Costs

OpenAI and Anthropic API usage is billed separately from ChatGPT and Claude subscriptions. GitHub
Actions: free (public repo). Gemini TTS, YouTube API, Instagram API, generated music: free.
Optional: ElevenLabs Starter ~$6/month.
The free Gemini voice quota covers a few videos a day, so a full week may take 2–3 days to render.

## Rules

- Official Instagram and YouTube APIs only; no bots, bought views or Instagram scraping.
- Only your own media, licensed stock (credited automatically) or labelled AI.
- AI clips disclosed; YouTube "altered or synthetic content" is set when needed.
- Every Short carries real information; no reworded copies of other creators.
- No banned words (hidden gem, paradise, breathtaking, bucket list, wanderlust, vibes); no emojis on slides.

## Known limits / next steps

- No automatic publishing: `publish`, `short-publish` and `long-publish` commands fail closed unless `PUBLISHING_ENABLED=true` is explicitly set.
- Instagram's official API cannot create a native in-app Draft or hold a Reel for a future time; the pipeline prepares a repository review pack instead.
- The morning render is scheduled for 07:45 IST (after the 06:00 media-ingest window), with a 13:50 IST quota-reset catch-up; GitHub can start scheduled runs late.
- Planned: comment-reply drafts, fact-checker and Hinglish-editor sub-agents.
