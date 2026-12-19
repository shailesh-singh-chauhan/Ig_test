# Chalain Ghoomne on your Mac: setup guide

Everything runs on your Intel Mac inside Docker: **n8n** (the scheduler you see in the browser) and
**studio** (the part that writes, voices, edits and publishes the videos). Both start by themselves
whenever Docker Desktop starts, so keep the Mac on, plugged in, with the lid open.

Do the parts in order. Each one ends with a check, so you know it worked.

---

## Part 1: Docker Desktop (about 15 minutes)

1. docker.com → Products → Docker Desktop → **Download for Mac – Intel Chip**.
2. Open `Docker.dmg`, drag **Docker** into **Applications**, open it, accept the terms.
   Skip signing in.
3. Docker → Settings (gear):
   - **General**: tick **Start Docker Desktop when you sign in**.
   - **Resources**: Memory **4 GB**, CPUs **2-4** → **Apply & restart**.
4. Mac → System Settings → Battery → Options → turn on
   **Prevent automatic sleeping on power adapter when the display is off**.

**Check:** open Terminal (Cmd + Space, type Terminal) and run `docker run hello-world`.
You should see **Hello from Docker!**

## Part 2: Get the project onto your Mac (5 minutes)

In Terminal:

```bash
cd ~
git clone https://github.com/shailesh-singh-chauhan/Ig_test.git
cd Ig_test
```

(If the Mac asks to install "command line developer tools", click Install, wait, then run the
commands again.)

## Part 3: Start everything (one command, 5-15 minutes the first time)

```bash
bash scripts/mac_setup.sh
```

It checks Docker, creates your settings file `.env`, and builds and starts n8n + studio.

**Check:** open **http://localhost:5678** in your browser. You should see n8n asking you to
create an owner account. Do that (email + password; it stays on your Mac).

## Part 4: Your keys (fill in as you get them)

All keys go into the file `.env` in the `Ig_test` folder (open it with TextEdit:
`open -a TextEdit .env`). Never send these keys in a chat or put them anywhere else.
After changing `.env`, run `docker compose up -d` so the studio picks them up.

| What | Where to get it | Lines in `.env` |
|---|---|---|
| GitHub token (to save content) | github.com → Settings → Developer settings → Fine-grained tokens → only **Ig_test**, Contents: Read and write | `GH_TOKEN` |
| ElevenLabs (your voice) | elevenlabs.io → Starter plan → Voices → Instant Voice Clone; API key in your profile | `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` |
| Instagram | README → "Instagram setup" (Meta developer app, `python run.py ig-token-setup`) | `IG_USER_ID`, `IG_ACCESS_TOKEN` |
| YouTube + Google Drive | README → "YouTube" (Google Cloud project, Desktop OAuth client) | `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` |
| Drive folders | the last part of each folder's URL | `DRIVE_FOLDER_ID` (Inbox), `DRIVE_AI_CLIPS_FOLDER_ID` (AI clips) |
| Free stock footage | pexels.com/api, pixabay.com/api | `PEXELS_API_KEY`, `PIXABAY_API_KEY` |

## Part 5: Google Drive folders

Make these in Google Drive:

- `Chalain Ghoomne / Inbox`: your own photos and videos from trips
- `Chalain Ghoomne / AI clips`: clips you make in Kling (see below)
- `Chalain Ghoomne / Music`: royalty-free tracks (YouTube Audio Library, Pixabay Music)

## Making AI clips in Kling (free daily credits)

1. klingai.com → **Image to Video** → upload a photo (yours, or a free one from pexels.com).
2. Prompt, for example: *Slow cinematic drone push-in, soft morning mist drifting, gentle movement
   in clouds and water, natural colours, no people, smooth camera.*
3. Ratio **9:16**, length **5 s** → Generate → Download.
4. Put the file in **Drive → Chalain Ghoomne / AI clips**. Name it after the place if you can
   (`spiti-kaza-mist.mp4`).

The pipeline marks every file from that folder as AI-generated, uses them for hooks and scenery
only, and adds the AI disclosure to captions and descriptions by itself.

## Everyday commands (Terminal, inside the Ig_test folder)

```bash
docker compose ps                 # are n8n and studio running?
docker compose logs -f studio     # what the studio is doing right now (Ctrl+C to stop watching)
docker compose restart            # restart both
docker compose down               # stop both
docker compose up -d --build      # start again after an update (git pull first)
```

## Test the studio by hand

```bash
TOKEN=$(grep '^STUDIO_TOKEN=' .env | cut -d= -f2)
curl -s -H "X-Studio-Token: $TOKEN" -X POST http://127.0.0.1:8765/jobs \
     -d '{"command": "story-demo", "args": ["short", "--offline"]}'
# then, with the id it printed:
curl -s -H "X-Studio-Token: $TOKEN" http://127.0.0.1:8765/jobs/<id>
```

When the job says `done`, the demo video is in `content/videos/demo-spiti-story/`.
