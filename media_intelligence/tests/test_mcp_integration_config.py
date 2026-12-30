import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_project_mcp_server_is_configured():
    config = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
    server = config["mcpServers"]["chalain-media-intelligence"]
    assert server["command"] == "python"
    assert server["args"] == ["-m", "media_intelligence.mcp.server"]
    assert server["env"]["MEDIA_DATA_DIR"] == "./data/media_intelligence"
    assert "${UNSPLASH_ACCESS_KEY}" in server["env"]["UNSPLASH_ACCESS_KEY"]


def test_visual_director_has_read_only_discovery_tools():
    agent = (ROOT / ".claude/agents/visual-director.md").read_text(encoding="utf-8")
    for tool in (
        "search_media",
        "get_asset_details",
        "rank_media",
        "get_attribution",
        "check_asset_rights",
        "prepare_media_pack",
        "search_destinations",
    ):
        assert f"mcp__chalain-media-intelligence__{tool}" in agent
    assert "Never call `verify_asset` to self-approve" in agent
    assert "does not download" in agent
