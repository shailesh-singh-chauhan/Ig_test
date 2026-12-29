# Chalain Ghoomne AI Studio v2

## Operating contract

- Autonomy: autonomous workflow execution within explicit policy limits.
- Control plane: CLI first; token-protected HTTP job service is available for a dashboard/n8n adapter.
- Channels: Instagram Reels, YouTube Shorts, YouTube long-form and Facebook Reels.
- Language: Hindi + English.
- Default model: local Ollama. No cloud API key or per-request provider charge is required.
- Higgsfield: optional. The default path does not require a Higgsfield key. Higgsfield-specific image-to-video and motion-transfer jobs remain unavailable until API credentials are configured.
- Paid generation: disabled by default. A configured key is not approval to spend.
- Publishing: public upload remains behind existing approval queues and owner approval.

## Production graph

Strategy brief → Research → Fact check → Bilingual scripts → Visual plan → Media assets → Motion plan → Edit → Platform thumbnails → Quality review → Delivery pack → Analytics plan.

## Agent roles

Strategy, research, fact checker, scriptwriter, visual director, media producer, motion designer, editor, thumbnail designer, quality reviewer, publisher coordinator and analyst are registered as distinct specialist roles.

## Provider strategy

1. **Local model (default):** `studio run-local` uses Ollama at `http://127.0.0.1:11434/api/chat`. Set `STUDIO_LOCAL_MODEL` or pass `--model`. It does not call cloud APIs and reports zero provider cost.
2. **Existing pipeline providers:** The legacy pipeline retains its configured writer, voice and licensed-stock integrations. Those are separate from the Studio local adapter and may require their own credentials.
3. **Higgsfield:** optional paid adapter. The existing integration requires API key ID/secret and its explicit enable switch. A web subscription or ChatGPT connector is not interchangeable with API credentials.
4. **Fallback:** if Ollama is unavailable, the local workflow fails closed with setup guidance. It never silently switches to a paid cloud provider.

## Phases and acceptance criteria

- Phase 1 — workflow graph, manifest, policy and CI: implemented.
- Phase 2 — dependency runner, safe retries, idempotency and durable state: implemented.
- Phase 3 — local specialist registry and zero-cost Ollama adapter: implemented in this branch. A model response alone is not evidence; research claims still require source verification.
- Phase 4 — media and motion planning: workflow roles are present. Actual Higgsfield generation is optional and unavailable without API credentials. Use owner media and configured licensed-stock sources through the existing pipeline where supported.
- Phase 5 — editing and thumbnails: reuse existing `pipeline/storyteller.py`, `pipeline/editor.py` and render templates. A Studio task manifest is not itself a rendered MP4; final rendering still requires the legacy story schema and its local dependencies.
- Phase 6 — HTTP job service: existing `studio/server.py` is the token-protected local job API. A polished browser dashboard and durable multi-user queue are not included in this milestone.
- Phase 7 — analytics and controlled publishing: existing analytics and approval queues remain authoritative. Studio does not enable public uploads.

## Run locally

1. Install Ollama and start its local service.
2. Pull a model, for example: `ollama pull qwen2.5:7b`.
3. Run:
   ```bash
   python -m studio.cli plan --topic "Rajasthan hidden gems"
   python -m studio.cli run-local --topic "Rajasthan hidden gems"
   ```
4. Review `studio/runs/<run-id>.json`. Verify factual claims and sources before publishing.

## Safety and credentials

- Never put keys in Git or run manifests.
- Never enable paid generation without an explicit approved budget.
- Never publish without owner approval.
- Do not send identifiable people to face/motion/lip-sync tools without the necessary permission.
- Keep provenance and AI disclosure metadata with generated assets.
