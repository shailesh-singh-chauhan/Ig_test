# Chalain Ghoomne: setup (everything runs on GitHub, laptop can stay off)

GitHub's free servers (and a weekly Claude task) do all the work on a schedule: writing scripts, Hinglish voice-over,
editing, rendering and posting to YouTube and Instagram. You only:

1. drop photos/videos into Google Drive (your own trips, plus clips you make in Kling),
2. watch the previews and set **approved** in your Google Sheet (works on your phone).

Everything below is done in a web browser. No installing on your Mac.
Keys and passwords go only into **GitHub → Ig_test → Settings → Secrets and variables → Actions →
New repository secret**, never into a chat or a file.

---

## The weekly rhythm once it runs

| When (IST) | What happens | Your part |
|---|---|---|
| Every morning 06:00 | New files from your Drive folders are pulled in | Drop files any time |
| Monday | This week's topics, Hinglish scripts, voice-over and videos are made | – |
| After rendering | New items appear in the Sheet as **pending**, each with a preview link | Watch, set **approved** or **rejected**, add a note if you like |
| Every day 18:30 | The next approved item that is due is posted to YouTube + Instagram | – |
| Sunday | Stats are collected and next week's plan learns from them | – |

## Step 1: Google Drive folders

Create `Chalain Ghoomne` with three folders inside:

| Folder | What goes in | Secret (the last part of the folder's URL) |
|---|---|---|
| `Inbox` | your own trip photos and videos | `DRIVE_FOLDER_ID` |
| `AI clips` | clips you made in Kling (they get an AI label automatically) | `DRIVE_AI_CLIPS_FOLDER_ID` |
| `Music` | royalty-free tracks (YouTube Audio Library, Pixabay Music) | – (added to the repo later) |

## Step 2: The approval Sheet

1. Create a new Google Sheet named `Chalain Ghoomne – Content`.
2. Its id is the long part of the URL between `/d/` and `/edit`. Add it as the secret `SHEET_ID`.
3. After Step 3, run **Actions → Set up approval Sheet (run once) → Run workflow**. It creates the
   `Queue` tab with a Status dropdown.

In the Sheet you can change **Status** (pending / approved / rejected), **Post date**
(e.g. 25/12/2026) and **Your notes**. Changes are picked up every 3 hours and right before posting.

## Step 3: Google login (YouTube + Drive + Sheet), one time

1. console.cloud.google.com → create a project `chalain-ghoomne`.
2. APIs & Services → Library → enable **YouTube Data API v3**, **Google Drive API**,
   **Google Sheets API**.
3. OAuth consent screen → External → add your own Gmail as a test user → then **Publish app**
   (otherwise the login stops working after 7 days).
4. Credentials → Create OAuth client ID → **Web application** → Authorised redirect URI:
   `https://developers.google.com/oauthplayground` → copy the Client ID and Client secret.
5. Open developers.google.com/oauthplayground → gear icon → tick **Use your own OAuth credentials**
   → paste the ID and secret. In the box on the left paste these scopes, separated by spaces:
   ```
   https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/drive.readonly https://www.googleapis.com/auth/spreadsheets
   ```
   → **Authorize APIs** → sign in with the Google account that owns the YouTube channel →
   **Exchange authorization code for tokens** → copy the **Refresh token**.
6. Secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.
7. Until Google approves the YouTube API audit (README → YouTube → step 7), uploads arrive as
   private and you press Publish in YouTube Studio. After approval add the variable
   `YT_PRIVACY` = `public` (Settings → Secrets and variables → Actions → Variables).

### Step 3b: Your personal Google account for Drive + the Sheet (optional)

If your photos and the Sheet live in a different Google account from the YouTube channel, give
that account its own **read-only** login:

1. Same OAuth Playground, same Client ID/secret, but paste only these scopes:
   ```
   https://www.googleapis.com/auth/drive.readonly https://www.googleapis.com/auth/spreadsheets
   ```
2. **Authorize APIs** → sign in with your **personal** account. Google may say the app isn't
   verified: it's your own app, so click **Advanced → Go to chalain-ghoomne**.
3. Exchange for tokens → copy the **Refresh token** → secret `DRIVE_REFRESH_TOKEN`.

The pipeline then reads Drive and writes the Sheet as your personal account, and uploads to
YouTube as the channel account. Drive access is read-only: nothing in your Drive can be changed or
deleted, and only the two folders in `DRIVE_FOLDER_ID` / `DRIVE_AI_CLIPS_FOLDER_ID` are ever opened.
(The Sheet scope can edit Google Sheets in that account; the pipeline only touches `SHEET_ID`.)

## Keeping the accounts safe

- **2-Step Verification on everything:** both Google accounts, GitHub, Instagram/Facebook,
  ElevenLabs. (Google: myaccount.google.com → Security. GitHub: Settings → Password and authentication.)
- **Keys only in GitHub secrets.** They're encrypted, hidden in logs, and never in the code. Never
  paste them in chats, emails or files.
- **The repo is public, the secrets are not.** Nobody else can push to it or run its workflows
  with your secrets; don't add collaborators you don't fully trust.
- **Check and revoke access any time:** myaccount.google.com/permissions (Google logins),
  github.com/settings/installations (Claude GitHub app). If a key may have leaked, revoke it there
  and create a new one.
- **Watch for alerts:** Google emails you on new sign-ins and new app access. If you get one you
  didn't expect, revoke access first and ask questions later.

## Step 4: The voice (free Google TTS now, your own voice later)

**Now, free:** aistudio.google.com → sign in → **Get API key** → Create API key (no card needed).
Add it as the secret `GEMINI_API_KEY`. Videos are narrated in Hinglish by Google's Gemini voice
"Kore". To hear other voices, try AI Studio's speech page; the voice name goes in
`config/brand.yaml` → `shorts.voice.gemini.voice`. The free tier has daily limits: anything not
voiced in time is picked up by the next morning's render.

**Later, your own voice (ElevenLabs Starter, about $6/month):** record 2-3 minutes of yourself
speaking Hinglish, elevenlabs.io → Voices → Instant Voice Clone, then add the secrets
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`. From then on your cloned voice is used
automatically.

## Step 5: Instagram

Follow README → "Instagram setup" (Meta developer app, Graph API Explorer). Secrets:
`IG_USER_ID`, `IG_ACCESS_TOKEN` (use the Page token that does not expire).

## Step 6: Free stock footage (recommended)

pexels.com/api and pixabay.com/api → free keys → secrets `PEXELS_API_KEY`, `PIXABAY_API_KEY`.

## Step 7: Phone alerts (optional)

README → "Alerts on your phone": a Telegram bot. Secrets `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

## Making AI clips in Kling (free daily credits)

klingai.com → Image to Video → upload a photo (yours, or a free one from pexels.com) →
prompt like *"Slow cinematic drone push-in, soft morning mist drifting, gentle movement in
clouds and water, natural colours, no people, smooth camera"* → 9:16, 5 s → download → put it in
**Drive → Chalain Ghoomne → AI clips**, named after the place (`spiti-kaza-mist.mp4`).

## Checklist of secrets

`SHEET_ID`, `DRIVE_FOLDER_ID`, `DRIVE_AI_CLIPS_FOLDER_ID`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`,
`YT_REFRESH_TOKEN`, (`DRIVE_REFRESH_TOKEN` if Drive is another account), `GEMINI_API_KEY`, `IG_USER_ID`, `IG_ACCESS_TOKEN`,
`PEXELS_API_KEY`, `PIXABAY_API_KEY` (+ later `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`; optional `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`).

*(Running it on a computer with Docker instead is described in [SETUP_MAC.md](SETUP_MAC.md); it
needs macOS 14 or newer for current Docker Desktop, so it isn't used on the 2015 MacBook Air.)*
