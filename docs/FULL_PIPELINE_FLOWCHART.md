# Chalain Ghoomne — full automation flow

This diagram describes the workflows currently present on `main`. It separates AI writing, media rendering, review/approval, platform reconciliation and the optional publishing boundary.

## End-to-end flow

```mermaid
flowchart TD
    A["Signals & media inputs"] --> B["Trend collection<br/>trends-collect.yml"]
    A --> C["Media inbox<br/>media-ingest.yml"]
    B --> D["Weekly plan + write<br/>weekly-plan.yml"]
    D --> E["Writer check<br/>OpenAI / Claude / Gemini API"]
    E --> F["Season calendar refresh"]
    F --> G["Trend research + weekly plan"]
    G --> H["Carousel copy + slides JSON"]
    H --> I["Shorts + long-video scripts"]
    I --> J["Commit content to main"]

    C --> C1["Ingest and catalogue media"]
    C1 --> C2["Upload original media release"]
    C2 --> J

    J --> K["Content render<br/>content-render.yml"]
    K --> L["Carousel PNG rendering"]
    K --> M["Shorts / Reels rendering"]
    K --> N["Story video rendering"]
    L --> O["Review packs + queue"]
    M --> P["Video releases"]
    N --> P
    P --> O
    O --> Q["Google approval Sheet"]
    Q --> R["Sheet sync<br/>sheet-sync.yml"]
    R --> S["Queue CSVs on main"]
    S --> O

    T["Weekly analytics<br/>weekly-analytics.yml"] --> U["Collect IG / YouTube insights"]
    U --> V["AI summary when writer key exists<br/>otherwise collect-only"]
    V --> W["Best-time scoring"]
    W --> X["Posting schedule on main"]

    Y["Manual review refresh<br/>daily-publish.yml"] --> Q
    Z["Platform reconciliation<br/>platform-reconcile.yml"] --> Z1["Fetch live Instagram + YouTube inventory"]
    Z1 --> Z2["Archive old Queue tab"]
    Z2 --> Z3["Keep verified published IDs<br/>remove stale queue entries"]
    Z3 --> Q

    AA["Manual full-pipeline trigger<br/>start-full-pipeline.yml"] --> D
    AB["Pull request / code change"] --> AC["Python checks<br/>python-checks.yml"]

    Q --> AD["Human approval"]
    AD --> AE["Publishing boundary"]
    AE --> AF["Publishing is separately gated<br/>PUBLISHING_ENABLED=true"]
    AF --> AG["Instagram / YouTube platform"]
```

## Workflow triggers and responsibilities

| Workflow | Trigger | What it does |
|---|---|---|
| `weekly-plan.yml` | Monday schedule, manual dispatch, resume trigger | Checks configured writer, refreshes the seasonal calendar, researches topics, generates carousel and video scripts, commits content, then dispatches rendering. |
| `content-render.yml` | New content JSON on `main`, daily schedule, manual | Renders carousels and story videos, prepares Reel review packs, updates the Google Sheet and commits rendered assets/queues. It does not publish. |
| `trends-collect.yml` | Sunday schedule, manual | Collects public trend/search/YouTube signals and commits trend data. |
| `media-ingest.yml` | Media inbox push, daily schedule, manual | Imports and catalogues media from the repository inbox; uploads original video assets to the media release. |
| `sheet-sync.yml` | Every 3 hours, manual | Applies Sheet approvals/date/notes to queue CSVs and refreshes the Sheet. |
| `weekly-analytics.yml` | Sunday schedule, manual | Collects platform insights, writes a summary if the API writer is available (otherwise collect-only), and updates best posting times. |
| `daily-publish.yml` | Manual only | Despite the filename, the current workflow is named **Review queue (no publishing)**. It syncs approvals and refreshes Reel review packs; it does not upload posts. |
| `platform-reconcile.yml` | Manual, reconciliation trigger file push | Compares current Instagram/YouTube inventory with queue records, archives the old Queue tab and keeps verified published content. |
| `start-full-pipeline.yml` | Manual, start trigger file push | Starts `weekly-plan.yml`. |
| `sheet-setup.yml` | Manual one-time | Creates/configures the Google approval Sheet. |
| `python-checks.yml` | Relevant Python push, pull request | Compiles code and runs provider/schema/reconciliation checks. |
| `whatsapp-test.yml` | Manual, marked workflow-file push | Sends one explicitly labelled WhatsApp test message. |

## Commands commonly involved

- `python run.py trends` — collect trend signals.
- `python run.py context` — print planning context for a human/agent writer.
- `python run.py week` — API-writer weekly plan and carousel generation.
- `python run.py stories` — API-writer Shorts and long-video scripts.
- `python run.py enqueue` — render carousel JSON files not yet rendered.
- `python run.py short-render all` — render Short/Reel content.
- `python run.py story-render all` — render story videos.
- `python run.py reel-drafts` — prepare caption/time review packs only.
- `python run.py sheet-sync` — sync the Sheet and queue CSVs.
- `python run.py sheet-reconcile` — reconcile platform inventory against queues.
- `python run.py status --notify` — report pending queue items.

## Important boundaries

- The weekly writer currently uses the configured API provider. A signed-in ChatGPT or Claude web session is not automatically available inside GitHub Actions.
- Rendering can still use separate credentials for stock media, AI imagery and voice. A no-LLM-token render may therefore be partial or silent depending on which media/voice secrets are configured.
- The Google Sheet is the review/approval surface. Approval is not the same as publishing.
- Publishing commands fail closed unless `PUBLISHING_ENABLED=true`; the current `daily-publish.yml` is a review-only workflow.
- GitHub Actions workflow history is separate from repository source files and branches. Deleting run history does not remove workflow definitions or content.


<!-- Final maintenance sweep trigger: keep the flowchart aligned with the current workflow inventory. -->
