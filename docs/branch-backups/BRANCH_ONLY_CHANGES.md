# Branch-only changes archived before branch cleanup

Archived on 2026-12-30 (Asia/Kolkata). The remote branches listed below were deleted after comparing them with main. Their unique diffs are recorded here so the cleanup does not discard the only copy of their intent.

Base main before cleanup: c6cb5b0fd8c8d648605062433b61f5490da5baaa.

## gemini-35

- Tip commit: 1a6319cc9b4bc8fab6a19815998d454439870c00
- Unique commit: 1
- Message: Daily publish: off-peak minutes (:07/:37); GitHub skipped the :00/:30 runs
- The change moved the schedule to minute 07 and 37 rather than minute 00 and 30.

```diff
--- a/.github/workflows/daily-publish.yml
+++ b/.github/workflows/daily-publish.yml
@@
-    - cron: "*/30 1-18 * * *"
+    - cron: "7,37 1-18 * * *"   # :07/:37 instead of :00/:30 -- GitHub drops fewer runs off the hour
```

## hindi-videos

- Tip commit: 9bc4e8681814523bf51ba2ef478b5a03797f2515
- Unique commits: 2
- Messages:
  - Writer: Gemini 3.5 models (2.5 retired; fixes the Sunday stats summary)
  - writer default models -> 3.5
- The branch updated the default Gemini text models from 2.5 to 3.5.

```diff
--- a/config/brand.yaml
+++ b/config/brand.yaml
@@
-  gemini_models: ["gemini-2.5-flash", "gemini-2.5-flash-lite"]   # first available is used; check AI Studio for newer free models
+  gemini_models: ["gemini-3.5-flash", "gemini-3.5-flash-lite"]   # first available is used; check AI Studio for newer free models

--- a/pipeline/writer.py
+++ b/pipeline/writer.py
@@
-DEFAULT_GEMINI_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
+DEFAULT_GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
```

## mac-n8n-setup

- Tip commit: 69fc62e71e01a428184e6ba78437f8c6ed7982e6
- Unique commits: 1
- Message: Free Hinglish voice-over with Google Gemini TTS
- Files changed: .env.example, .github/workflows/content-render.yml, config/brand.yaml, docs/SETUP.md, pipeline/voice.py.
- The branch added a Gemini TTS voice provider fallback, daily retry render schedule, setup instructions, and voice-provider documentation.

### .env.example

```diff
+# ---- Voice: free Google Gemini TTS uses GEMINI_API_KEY (below). ElevenLabs (your cloned voice) wins when set ----
+# VOICE_PROVIDER=auto   # auto | gemini | elevenlabs
```

### .github/workflows/content-render.yml

```diff
@@
   push:
     branches: [main]
     paths: ["content/posts/*/post.json", "content/shorts/*/short.json", "content/videos/*/story.json"]
+  schedule:
+    - cron: "20 1 * * *"   # 06:50 IST daily: renders anything left over (e.g. free voice quota ran out)
   workflow_dispatch:
```

### config/brand.yaml

```diff
@@
   voice:
-    model: eleven_multilingual_v2   # reads Roman-script Hinglish and Indian place names well
+    # auto = ElevenLabs (your cloned voice) if its keys are set, else free Google Gemini TTS
+    provider: auto
+    gemini:
+      models: ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
+      voice: Kore
+      style: >-
+        Read this in natural Hinglish, like a warm, upbeat young Indian travel vlogger talking to a
+        friend: Indian accent, conversational pace, clear numbers and place names. Read only the text below.
+    model: eleven_multilingual_v2   # ElevenLabs: reads Roman-script Hinglish and Indian place names well
@@
-    synthetic_media: true      # cloned voice -> YouTube asks you to disclose it
+    synthetic_media: true      # AI voice (Gemini TTS / cloned voice) -> YouTube asks you to disclose it
```

### docs/SETUP.md

```diff
@@
-GitHub's free servers do all the work on a schedule: writing scripts, Hinglish voice-over,
+GitHub's free servers (and a weekly Claude task) do all the work on a schedule: writing scripts, Hinglish voice-over,
@@
-## Step 4: Your voice (ElevenLabs Starter, ~$6/month)
+## Step 4: The voice (free Google TTS now, your own voice later)
@@
-1. Record 2-3 minutes of yourself speaking Hinglish naturally (quiet room, phone close).
-2. elevenlabs.io → Starter → Voices → **Instant Voice Clone** → upload → test a Hinglish line.
-3. Secrets: ELEVENLABS_API_KEY (profile → API keys), ELEVENLABS_VOICE_ID (your voice's page).
+**Now, free:** aistudio.google.com → sign in → Get API key → Create API key (no card needed).
+Add it as the secret GEMINI_API_KEY. Videos are narrated in Hinglish by Google's Gemini voice
+"Kore". To hear other voices, try AI Studio's speech page; the voice name goes in
+config/brand.yaml → shorts.voice.gemini.voice. The free tier has daily limits: anything not
+voiced in time is picked up by the next morning's render.
+
+**Later, your own voice (ElevenLabs Starter, about $6/month):** record 2-3 minutes of yourself
+speaking Hinglish, elevenlabs.io → Voices → Instant Voice Clone, then add the secrets
+ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID. From then on your cloned voice is used
+automatically.
@@
-YT_REFRESH_TOKEN, ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID, IG_USER_ID, IG_ACCESS_TOKEN,
-PEXELS_API_KEY, PIXABAY_API_KEY (+ optional TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID).
+YT_REFRESH_TOKEN, GEMINI_API_KEY, IG_USER_ID, IG_ACCESS_TOKEN,
+PEXELS_API_KEY, PIXABAY_API_KEY (+ later ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID; optional TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID).
```

### pipeline/voice.py

The branch added:
- provider(): resolves elevenlabs, gemini, or no provider; auto prefers ElevenLabs when its two secrets are set, otherwise Gemini when GEMINI_API_KEY exists.
- gemini_tts(): calls Gemini audio generation, decodes PCM, converts to mono 44.1 kHz WAV, trims leading/trailing silence, retries transient quota/server errors, and tries configured models in order.
- synthesize() and synthesize_timed(): route to ElevenLabs or Gemini and estimate word timings for Gemini output.

The unique code changes are summarized rather than duplicated in full here; the original commit SHA above remains the identifier to use when inspecting Git object history.

## Cleanup result

- Only main remains as a remote branch.
- The unique branch changes from all three divergent branches are described above.
- The current main implementation was not overwritten by these branch changes.


## Full file snapshots

In addition to the diffs above, complete branch-tip copies of every changed file are preserved under:

- gemini-35: [daily-publish.yml snapshot](snapshots/gemini-35/dotgithub__workflows__daily-publish.yml.txt)
- hindi-videos: [brand.yaml snapshot](snapshots/hindi-videos/config__brand.yaml.txt), [writer.py snapshot](snapshots/hindi-videos/pipeline__writer.py.txt)
- mac-n8n-setup: [environment example](snapshots/mac-n8n-setup/dotenv.example.txt), [content-render workflow](snapshots/mac-n8n-setup/dotgithub__workflows__content-render.yml.txt), [brand config](snapshots/mac-n8n-setup/config__brand.yaml.txt), [setup guide](snapshots/mac-n8n-setup/docs__SETUP.md.txt), [voice pipeline source](snapshots/mac-n8n-setup/pipeline__voice.py.txt)

These are archival snapshots, not active runtime files. They preserve the exact versions from the deleted branch tips and are not imported into the live pipeline.
