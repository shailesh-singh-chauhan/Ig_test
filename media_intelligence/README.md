# CHALAIN GHOOMNE Media Intelligence

Rights-aware discovery and registry for authentic travel photos and videos.

## Phases delivered in this branch
1. Destination and media metadata model; SQLite registry and usage/issue audit tables.
2. Official API connectors: Unsplash, Pixabay, Pexels (optional key), Wikimedia Commons.
3. Technical quality checks, duplicate fingerprints, authenticity evidence and conservative licence review.
4. MCP tools for search, asset details, rights checks, ranking, attribution, media-pack manifests, usage and issue reporting.
5. FastAPI endpoints, CLI, pilot destination list and scheduled GitHub Actions test workflow.

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r media_intelligence/requirements.txt
cp media_intelligence/.env.example .env
uvicorn media_intelligence.api.app:app --host 127.0.0.1 --port 8000
```
Run MCP over stdio with `python -m media_intelligence.mcp.server`.
Run tests with `pytest media_intelligence/tests -q`.
CLI: `python -m media_intelligence.cli search --query "Lake Brienz Switzerland"`.

## Safety and licensing
Search results default to rights status `review`; provider identity is not proof of reuse permission. Human review must verify both the asset licence and provider API terms. Only approved assets with sufficient authenticity evidence are returned to production tools. Do not scrape Google Images, Instagram or arbitrary websites. Do not commit media binaries or API keys.

Unsplash API results preserve hotlinked URLs and the returned download-tracking endpoint; call that endpoint when an image is selected for use. Do not bulk-download Unsplash results. Pexels access depends on API-key availability. Wikimedia results require per-file licence and creator checks. Nominatim requests use a configurable User-Agent and must comply with its usage policy.

Metadata is stored locally; binary downloads are deliberately not automatic. This avoids accidental violation of provider terms. The service uses SQLite by default and can later be migrated to PostgreSQL and object storage. GitHub Actions is for tests and smoke checks, not permanent media storage.

See .env.example for configuration. Provider keys are optional; unconfigured providers return no results. Geographic authenticity and AI manipulation cannot be proven from image pixels alone; the system records evidence and avoids unsupported claims.
