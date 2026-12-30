# Media Intelligence integration

## What is connected
The project-root `.mcp.json` registers the local `chalain-media-intelligence` stdio server. Claude Code starts it with:

```bash
pip install -r media_intelligence/requirements.txt
python -m media_intelligence.mcp.server
```

The Visual Director has access to the discovery, asset-detail, rights-check, attribution, approved-ranking, media-pack and destination-search tools. The Team Lead owns the handoff and must verify the Visual Director's report.

## First-time setup
1. Use Python 3.11+ in the repository environment.
2. Install `media_intelligence/requirements.txt`.
3. Set any desired provider keys in the local environment: `UNSPLASH_ACCESS_KEY`, `PIXABAY_API_KEY`, `PEXELS_API_KEY`. No key is required for Wikimedia Commons discovery. Never paste keys into tracked files.
4. Open the repository in Claude Code and approve/trust the project MCP server when prompted. Restart/reload MCP servers if the configuration was added while the project was already open.
5. Confirm the server is available and run a low-volume query such as `search_media("Lake Brienz Switzerland", "both", 3)`.

## Safe operating contract
- Search results enter the registry with rights status `review` and authenticity status `unverified`.
- Provider identity or a licence label is not sufficient for clearance. Human review must check the exact asset's licence, creator/attribution, provider API terms and destination authenticity.
- Only an authorised human reviewer may call `verify_asset` to set rights and authenticity decisions, with supporting evidence.
- `rank_media` and `prepare_media_pack` expose only assets passing the approval gates.
- `prepare_media_pack` is a metadata manifest, not a download operation.
- The MCP service does not download binaries, copy external assets into `media/library`, or modify the existing production stock cache.
- Existing `pipeline/stock.py` is a separate source path. The Visual Director may list MCP candidates in a visual plan, but must not give a remote URL to the renderer as a local media file.
- If no local, terms-cleared import is available, continue with owner media or the existing vetted stock workflow; never block a render on an unimported candidate.
- The local SQLite database defaults to `data/media_intelligence/media.db`. Keep the data directory out of version control.

## Tool handoff
| MCP tool | Purpose | Gate |
|---|---|---|
| `search_media` | Discover official provider results | Automatically review-only |
| `get_asset_details` | Inspect source, creator, licence and technical fields | Read-only |
| `check_asset_rights` | Explain rights/authenticity gate | Read-only |
| `get_attribution` | Produce creator/licence credit details | Read-only |
| `rank_media` | Return production-eligible approved results | Human approval required first |
| `prepare_media_pack` | Return an approved metadata manifest | Does not download |
| `search_destinations` | Find OSM/Wikidata destination candidates | Verify destination before claiming |

## Current integration boundary
This is an agent-level discovery and governance integration, not yet a renderer adapter. A future adapter should be implemented separately with provider-specific download tracking, licence/terms validation, local-file verification, attribution propagation and tests before any MCP asset can flow into a render automatically.
