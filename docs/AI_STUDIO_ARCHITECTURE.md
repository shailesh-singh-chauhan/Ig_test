# Chalain Ghoomne AI Studio v2

## Operating contract

- Autonomous workflow within explicit policy limits.
- Channels: Instagram Reels, YouTube Shorts, YouTube long-form and Facebook Reels.
- Language: Hindi + English, following the existing brand voice in `config/brand.yaml`.
- Default model: local Ollama. No cloud API key or per-request provider charge is required.
- Higgsfield is optional; image-to-video and motion-transfer calls remain unavailable until API credentials are configured.
- Paid generation and public publishing remain disabled unless separately approved.

## End-to-end paths

### GitHub-hosted cloud path (no local installation)

Run the manual workflow `.github/workflows/studio-cloud-produce.yml` from the repository Actions tab. A temporary GitHub-hosted Ubuntu runner installs Python dependencies, FFmpeg and eSpeak NG, starts Ollama, pulls the selected model, generates a schema-valid Story and runs the existing renderer. The video, script, captions and generated thumbnail assets are uploaded as a workflow artifact for 14 days. No paid media provider or publishing secret is needed for this path. Without stock credentials or user-supplied footage, the renderer can fall back to branded graphic backgrounds. The runner and downloaded model are ephemeral and are recreated for each run.

### Local path (optional)


1. Install Ollama and pull a model: `ollama pull qwen2.5:7b`.
2. Generate a production workflow manifest: `python -m studio.cli plan --topic "Rajasthan by train"`.
3. Execute the local specialist workflow: `python -m studio.cli run-local --topic "Rajasthan by train"`.
4. Create a script in the legacy pipeline's actual Pydantic Story schema: `python -m studio.cli write-story --topic "Rajasthan by train" --format short`.
5. Validate it: `python run.py story-validate <story-id>`.
6. Render a no-API silent preview: `python -m studio.cli render-preview --id <story-id>`. For a real render attempt using available local TTS and configured stock/owner media, run `python -m studio.cli produce --topic "Rajasthan by train" --format short`.
7. Review `content/videos/<story-id>/story.json`, `<story-id>.mp4` and `<story-id>_thumb.jpg`. This preview does not enter an approval queue and cannot publish.

The local story bridge uses Ollama structured JSON output and the repository's existing `pipeline.models.Story` schema, then validates with `pipeline.storyteller.validate`. It writes directly into `content/videos/`, so the existing EDL/editor/thumbnail pipeline can consume it.

## Production graph

Strategy → Research → Fact check → Bilingual scripts → Visual plan → Media assets → Motion plan → Edit → Platform thumbnails → Quality review → Delivery pack → Analytics plan.

## Provider strategy

- **Ollama local:** default for Studio agents and script writing. Set `STUDIO_LOCAL_MODEL` or pass `--model`.
- **Existing pipeline integrations:** stock sources, voice, media library and FFmpeg renderer are reused where their configured dependencies and credentials are available. For voice without cloud keys, set `VOICE_PROVIDER=local` and either configure `PIPER_MODEL` with a downloaded Piper voice, or use macOS built-in `say` (optional `STUDIO_SAY_VOICE`). GitHub-hosted Linux runs use eSpeak NG (`STUDIO_ESPEAK_VOICE`, default `hi`) when Piper is not configured.
- **No silent provider fallback:** if a local model or required renderer is unavailable, the command reports failure instead of invoking a paid service.
- **Higgsfield:** optional paid adapter. No key is required for script writing or offline previews.

## Phase status

- Phase 1 — workflow graph, manifest, policy and CI: implemented.
- Phase 2 — dependency runner, safe retries, idempotency and durable state: implemented.
- Phase 3 — local specialist registry and Ollama provider: implemented.
- Phase 4 — structured Story bridge into existing pipeline: implemented.
- Phase 5 — offline silent preview through existing renderer and thumbnail generator: wired; requires local rendering dependencies and may produce fallback title cards when no media is available.
- Phase 6 — media sourcing, local TTS, dashboard and GitHub-hosted cloud production workflow: initial integration implemented; visual asset quality and advanced motion-provider adapters remain. Existing media and rendering modules are reused; provider-specific paid calls are not enabled.
- Phase 7 — quality review, analytics and controlled publishing: existing approval queues remain authoritative. No automatic upload is enabled.

## Safety

- Never commit API keys or put them in run manifests.
- Never assume generated claims are true; independently verify destinations, prices, schedules, access and safety details.
- Do not auto-approve generated content or publish without owner approval.
- Do not send identifiable people to face/motion/lip-sync tools without appropriate permission.


## Browser dashboard

Start the token-protected local service with `STUDIO_TOKEN` set in `.env`, then open `http://localhost:8765/dashboard`. The dashboard can create workflow plans, run the 12-role local workflow, write a Story-schema video script, attempt a full render, and render a silent offline preview. `python -m studio.cli doctor` checks the local model, TTS and renderer readiness. Jobs execute on the machine hosting the service. For a no-local-install option, use the manual GitHub Actions cloud production workflow described in the README. Do not expose the local dashboard port publicly without a trusted reverse proxy and authentication.
