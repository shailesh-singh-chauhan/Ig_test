# Thumbnail and AI motion operations

This document defines the cover and motion workflow. Rendering and media preparation do not publish content.

## 1. Video covers

| Format | Output | Source image | Where it is used |
|---|---|---|---|
| YouTube Short | 1080x1920 portrait JPG | Real frame + brand overlay | Manually select in YouTube Studio, where available |
| Instagram Reel | 1080x1920 portrait JPG | Real frame + brand overlay | Manually select through Instagram Edit cover |
| Long YouTube video | 1280x720 landscape JPG | Real frame + brand overlay | YouTube thumbnail |

The renderers create the JPG, but platform selection and publishing remain manual.

## 2. Who commands Higgsfield?

The Team Lead coordinates the specialists; it does not approve spend.
1. Visual Director selects the exact source shot and explains why movement helps.
2. Motion Designer chooses the lightest effect and writes the prompt.
3. Team Lead checks the plan and asks for owner-only decisions.
4. Higgsfield Executor runs only the repository's owner-approved API workflow.
5. Content Quality Reviewer checks geography, people, anatomy, signage, motion artifacts, audio and disclosure.
6. The owner chooses whether to apply the clip and always manually publishes.

Claude Code agent profiles do not inherit ChatGPT's connected Higgsfield MCP connection. The repo executor uses separate server-side Higgsfield API credentials and prepaid USD balance. Website subscription/MCP credits are not API funds.

## 3. Implemented API operations

| Operation | API route | Inputs | Purpose |
|---|---|---|---|
| Still animation / simulated camera move | `kling-video/v4.5-preview/image-to-video` | One still URL, prompt, duration, resolution | Generate motion from a still. Drone-style movement is simulated, not authentic aerial footage. |
| Person/subject motion transfer | `higgsfield/genjutsu/motion-transfer/v1.0` | One source MP4, 1-8 reference image URLs, prompt, resolution | Transfer movement from a driving clip to the reference subject. |

The executor uses Higgsfield's presigned upload endpoint for local files. The API key is not sent to the presigned storage URL. Completed videos are downloaded, registered as AI-generated in the existing media library and queued to the `media-library` GitHub Release.

## 4. Commands and approvals

First create the local plan. This command costs nothing and uploads nothing:

```bash
python run.py story-plan <story-id>
python run.py motion-plan <story-id> [--max-jobs 2]
```

The plan is created at `content/videos/<story-id>/motion_plan.json`. By default it selects up to two owned still images already chosen by the Story EDL.

For Genjutsu motion transfer, supply a source MP4 and 1-8 references:

```bash
python run.py motion-add-genjutsu <story-id> \
  --video media/cache/driving-clip.mp4 \
  --reference-image media/library/photos/m_subject.jpg \
  --target-media-id m_subject \
  --prompt "Transfer the natural gesture; preserve the reference subject's appearance."
```

Then follow this sequence:

```bash
# Sends selected local media to Higgsfield's temporary storage; no video generation.
python run.py motion-prepare <story-id> --confirm-upload
# For identifiable people, also append --confirm-likeness-rights only with their permission.

# Gets the current account-specific USD quote; no generation.
python run.py motion-quote <story-id>

# The owner approves each job's maximum spend after reviewing the quote.
python run.py motion-approve <story-id> --job i2v-m_subject --max-usd 1.00

# The owner enables HIGGSFIELD_MOTION_EXECUTION_ENABLED and manually runs
# Actions -> Higgsfield motion. The action runs only approved jobs.

# Inspect and then, only after reviewing the output:
python run.py motion-status <story-id>
python run.py motion-apply <story-id> --job i2v-m_subject
python run.py story-plan <story-id>
python run.py story-render <story-id>
```

The executor re-estimates immediately before submission and requires the amount to be under both the owner's per-job ceiling and existing global USD/generation caps. A stable idempotency key is saved before submission. If a run is interrupted after acceptance, rerunning the same job resumes polling rather than intentionally creating another generation.

## 5. Required GitHub configuration

These settings are optional and must be configured by the owner only when ready:

- Variable `HIGGSFIELD_MOTION_API_ENABLED=true` allows the motion workflow to upload media and request quotes. It does not turn on the older illustration fallback.
- Variable `HIGGSFIELD_MOTION_EXECUTION_ENABLED=true` is a separate paid-generation kill switch. Leave it false until an approved job is ready to execute.
- Keep `HIGGSFIELD_ENABLED=false` unless you separately want the legacy illustration/video fallback in the normal render pipeline.
- Secrets `HF_API_KEY_ID` and `HF_API_KEY_SECRET` are Higgsfield API keys.
- The API account needs a funded USD balance; a Higgsfield website subscription is separate.
- Existing global caps remain in force: `HIGGSFIELD_MAX_USD_PER_ASSET`, `HIGGSFIELD_MAX_USD_PER_RUN`, and `HIGGSFIELD_MAX_GENERATIONS_PER_RUN`. They are not increased by this change.

The new `.github/workflows/higgsfield-motion.yml` is `workflow_dispatch` only. It requires a committed plan, API secrets, both variables and an owner-approved job. It is not called by the regular render workflow or any schedule.

## 6. Not automated in this repo executor

| Effect | Current status | Route |
|---|---|---|
| Kling still-to-video / simulated aerial-style movement | Implemented | Repository executor |
| Genjutsu motion transfer | Implemented | Repository executor |
| Existing-video camera move through Editing Room | Not implemented in this API executor | Use Higgsfield Editing Room UI/MCP manually |
| Intone / lip-sync | Not implemented in this executor | Use the supported UI/MCP flow with actual supplied audio and likeness/voice permission |
| Text behind a moving person | Not implemented | Needs a separate rotoscope/matte, tracking and compositing stage |

A lip-sync script is not a voice recording. A prompt alone does not produce a controllable alpha matte. Do not describe either unsupported effect as automated.

## 7. Quality and publishing

- Use owned or properly licensed media, and only transform assets the project has rights to use.
- Do not present generated movement from a still as authentic drone footage.
- Do not fabricate destination conditions, road access, wildlife, events or landmarks.
- Obtain permission before uploading/animating an identifiable person's likeness.
- Reject distorted faces/hands, altered signs/landmarks, flicker, watermarks or unwanted audio.
- All generated clips are marked AI-generated and must be reviewed before application.
- No motion command approves, schedules or publishes any post. The owner retains final selection and manual publishing.
