"""Comprehensive unit tests for send-to-agent MCP server."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from send_to_agent.db import KnowledgeDatabase
from send_to_agent.mobile_export import build_android_http_shortcuts_json
from send_to_agent.platforms import extract_media_url


def test_extract_media_url_all_platforms() -> None:
    cases = [
        (
            "Check this out https://www.instagram.com/reel/IgCode_123/?igsh=xyz",
            "instagram",
            "IgCode_123",
            "https://www.instagram.com/reel/IgCode_123/",
        ),
        (
            "https://youtube.com/shorts/YtShort9999?feature=share",
            "youtube",
            "YtShort9999",
            "https://www.youtube.com/shorts/YtShort9999",
        ),
        (
            "https://youtu.be/AbCdEf12345?t=12",
            "youtube",
            "AbCdEf12345",
            "https://www.youtube.com/watch?v=AbCdEf12345",
        ),
        (
            "https://www.tiktok.com/@dev/video/7400011223344?is_from_webapp=1",
            "tiktok",
            "7400011223344",
            "https://www.tiktok.com/@dev/video/7400011223344",
        ),
        (
            "https://x.com/builder/status/1900000000000000001?s=20",
            "x",
            "1900000000000000001",
            "https://x.com/builder/status/1900000000000000001",
        ),
        (
            "https://www.linkedin.com/posts/dev_ai-agents-activity-7200001-abcd?utm_source=share",
            "linkedin",
            "dev_ai-agents-activity-7200001-abcd",
            "https://www.linkedin.com/posts/dev_ai-agents-activity-7200001-abcd",
        ),
    ]
    for raw, platform, media_id, canonical in cases:
        parsed = extract_media_url(raw)
        assert parsed.platform == platform
        assert parsed.media_id == media_id
        assert parsed.canonical_url == canonical


def test_extract_media_url_rejects_plain_text() -> None:
    with pytest.raises(ValueError):
        extract_media_url("just plain text without a link")


def test_knowledge_db_multi_agent_and_search(tmp_path: Path) -> None:
    db = KnowledgeDatabase(tmp_path / "knowledge.db")

    codex_item = db.upsert_item(
        url="https://www.instagram.com/reel/Codex01/",
        platform="instagram",
        media_id="Codex01",
        inbox_id="in-1",
        target_agent="codex",
        intent="apply",
        uploader="ai_tips",
        caption="Use structured prompts for faster PR reviews",
        transcript="[00:00] Always run focused diffs before asking Codex to refactor.",
        keyframes=[str(tmp_path / "f1.jpg")],
    )
    db.upsert_item(
        url="https://youtube.com/shorts/Anti02",
        platform="youtube",
        media_id="Anti02",
        inbox_id="in-2",
        target_agent="antigravity",
        intent="learn",
        uploader="yt_dev",
        caption="Cloudflare D1 indexing tips",
    )
    db.upsert_item(
        url="https://x.com/dev/status/999",
        platform="x",
        media_id="999",
        inbox_id="in-3",
        target_agent="all",
        intent="idea",
        uploader="x_dev",
        caption="General AI agent design pattern",
    )

    assert db.count_items() == 3

    codex_visible = db.list_items(agent="codex")
    assert len(codex_visible) == 2
    assert {i["target_agent"] for i in codex_visible} == {"codex", "all"}

    updated = db.save_analysis(
        codex_item["id"],
        summary="PR review prompt technique",
        tags="codex, pr-review",
        key_points="- Focus diff first",
        project_applicability="Add to our CI workflow",
    )
    assert updated is not None
    assert updated["status"] == "processed"

    hits = db.search_items("refactor", agent="codex")
    assert len(hits) == 1
    assert hits[0]["id"] == codex_item["id"]


def test_android_http_shortcuts_export_schema() -> None:
    doc = build_android_http_shortcuts_json(
        inbox_url="https://send-to-agent-inbox.example.workers.dev",
        inbox_token="secret123",
        language="tr",
        mode="picker",
    )
    assert doc["version"] == 92
    assert doc["compatibilityVersion"] == 90
    assert len(doc["variables"]) == 2
    assert doc["variables"][0]["isShareText"] is True
    assert doc["variables"][1]["type"] == "select"
    select_data = json.loads(doc["variables"][1]["data"])
    assert "codex" in select_data["values"]
    assert "antigravity" in select_data["values"]

    shortcut = doc["categories"][0]["shortcuts"][0]
    assert shortcut["name"] == "Ajanına Yolla"
    assert shortcut["headers"] == [{"key": "Authorization", "value": "Bearer secret123"}]
    assert shortcut["requestBodyType"] == "custom_text"
    assert shortcut["responseHandling"]["uiType"] == "toast"

    sep_doc = build_android_http_shortcuts_json(
        inbox_url="https://send-to-agent-inbox.example.workers.dev",
        inbox_token="secret123",
        language="en",
        mode="separate",
        agents=["antigravity", "codex"],
    )
    assert len(sep_doc["categories"][0]["shortcuts"]) == 2
    assert sep_doc["categories"][0]["shortcuts"][0]["name"] == "Send to Antigravity"
    assert sep_doc["categories"][0]["shortcuts"][1]["name"] == "Send to Codex"


@pytest.mark.asyncio
async def test_mcp_server_registers_all_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from send_to_agent import server

    monkeypatch.setenv("SEND_TO_AGENT_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_URL", raising=False)
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_TOKEN", raising=False)

    tools = await server.mcp.list_tools()
    names = {t.name for t in tools}
    assert {
        "get_setup_status",
        "list_inbox",
        "ingest_inbox_item",
        "fetch_media",
        "extract_media_context",
        "save_item_analysis",
        "search_knowledge",
        "list_saved_items",
        "export_android_shortcut",
        "mark_inbox_status",
        "delete_inbox_item",
    }.issubset(names)

    status = json.loads(await server.get_setup_status())
    assert status["saved_items_count"] == 0
    assert status["cloud_inbox"]["configured"] is False


def test_extract_worker_url_from_cf_deploy_output() -> None:
    from send_to_agent.setup_wizard import extract_worker_url_from_output

    sample = (
        "  Uploaded send-to-agent-inbox (3.12 sec)\n"
        "  Deployed send-to-agent-inbox triggers (1.41 sec)\n"
        "    https://send-to-agent-inbox.demo-user.workers.dev\n"
        "  Current Version ID: 11111111-2222-3333-4444-555555555555\n"
    )
    assert (
        extract_worker_url_from_output(sample)
        == "https://send-to-agent-inbox.demo-user.workers.dev"
    )
    assert extract_worker_url_from_output("no url here") == ""
