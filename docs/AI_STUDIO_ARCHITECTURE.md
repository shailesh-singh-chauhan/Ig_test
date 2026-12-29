# Chalain Ghoomne AI Studio v2

## Operating contract

- Autonomy: autonomous production workflow within explicit policy limits.
- Control plane: chat commands plus a web dashboard (dashboard is a later UI adapter).
- Channels: Instagram Reels, YouTube Shorts, YouTube long-form and Facebook Reels.
- Language: Hindi + English; scripts and metadata may be localized per platform.
- Publishing: no automatic public publishing in the foundation release. Publishing requires a future explicit owner-controlled enablement, passing quality checks and an approval record.
- Paid generation: disabled by default. A provider adapter must check an approved per-run budget and a hard maximum before any paid call.

## Architecture decisions

1. **Keep the current production engine.** The existing `pipeline/` modules already handle media ingest, story planning, rendering, voice, captions, music, queues and platform integrations. v2 orchestrates these capabilities through adapters rather than replacing them in one rewrite.
2. **Separate orchestration from execution.** `studio/` owns run state, task dependencies, policy and provider interfaces. Existing pipeline commands remain the initial execution adapters.
3. **Use a dependency graph.** Tasks declare dependencies; the orchestrator validates unique IDs, unknown dependencies and cycles before a run is created.
4. **Provider-neutral agents.** Research, writing, visual, motion, editing and QA agents are logical roles. They can use different model or media providers without changing workflow contracts.
5. **Fail closed on cost and publishing.** Missing budgets, disabled switches, failed QA or missing owner approval block the relevant action.
6. **Keep durable run records.** Each run has a JSON manifest under `studio/runs/`. A database-backed store can replace this for multi-user or always-on deployment without changing agent contracts.

## Production graph

`Strategy brief → Research → Fact check → Bilingual scripts → Visual plan → Media assets → Motion plan/generation → Edit → Platform thumbnails → Quality review → Delivery pack → Analytics plan`

Editing waits for both scripts, assets and motion outputs. The analytics plan is created from the delivery pack and later joined to platform performance after publication.

## Agent roles

- Strategy: topic selection, audience and content angle.
- Research: destination facts, travel logistics, sources and freshness.
- Fact checker: evidence quality, uncertainty and corrections.
- Scriptwriter: Hindi/English narration, hooks, CTA and platform variants.
- Visual director: shot list, framing, asset brief and continuity.
- Media producer: owner media, licensed stock and generated assets.
- Motion designer: identify suitable motion treatments and write prompts.
- Higgsfield executor: provider-specific paid job submission, polling and artifact retrieval; always policy-gated.
- Editor: assemble vertical and landscape variants, narration, music and captions.
- Thumbnail designer: vertical cover and 16:9 YouTube thumbnail.
- Quality reviewer: factual, visual, audio, rights, disclosure and technical checks.
- Publisher coordinator: metadata and delivery packs; not an implicit publisher.
- Analyst: collect post-publication metrics and feed learnings into future briefs.

## Execution engine contract\n\n- Agent handlers implement `run(context)` and return a validated `AgentResult` object.\n- The registry maps logical agent names to handlers; unregistered agents are blocked, never silently simulated.\n- A task runs only after every dependency succeeds. Failed or blocked prerequisites block downstream tasks.\n- Retry is opt-in: only `RetryableAgentError` is retried. Unknown errors are not retried because a remote provider may have accepted a request before the connection failed. Retries retain the same task idempotency key.\n- Paid tasks require an enabled paid-generation switch, an explicit approved budget and a handler-provided cost estimate. External provider execution is independently disabled by default.\n- Run manifests are written atomically after state transitions.\n- The engine currently executes ready tasks sequentially; parallel scheduling, database-backed leases and distributed workers are later hardening work.\n\n## Runtime plan

- Phase 1: graph, run manifest, policy gates, CLI and tests. No API calls or spending. Implemented on the studio-v2-foundation branch.
- Phase 2: provider-neutral agent contracts, registry, dependency-aware runner, durable task transitions, bounded safe retries and idempotency keys. Implemented as an execution foundation; real specialist adapters and artifact lineage are still pending.
- Phase 3: model/provider adapters for research and bilingual scripts, with source citations and schema validation.
- Phase 4: media and motion adapters (including Higgsfield), with cost quotes, budgets, and explicit execution switches.
- Phase 5: editing, thumbnail generation and automated QA adapters.
- Phase 6: dashboard and chat interface, durable database/queue and notifications.
- Phase 7: platform analytics and controlled publishing integration.

## Deployment shape

- GitHub Actions: scheduled and event-driven batch jobs, CI and lightweight tasks.
- Cloud worker: long-running orchestration, provider callbacks, queues and dashboard backend.
- Chat: natural-language intake and status/approval interface.
- Dashboard: run status, artifacts, cost ledger, agent logs, retry and policy settings.

## Secrets and safety

- Keep API credentials in GitHub Actions secrets or a cloud secret manager; never in source, manifests or logs.
- Paid media generation remains off until provider keys are configured and spend limits are explicitly chosen.
- Do not send identifiable people to face/motion/lip-sync tools without the necessary permission.
- Generated or materially altered assets must be recorded for disclosure and provenance.
- Public publishing is a separate capability and remains disabled by default.
