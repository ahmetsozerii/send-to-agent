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
        "push_to_inbox",
        "ingest_inbox_item",
        "ingest_next_unread",
        "fetch_media",
        "extract_media_context",
        "save_item_analysis",
        "generate_skill_from_video",
        "toggle_saved_star",
        "set_saved_collection",
        "get_video_overview",
        "check_project_matches",
        "mark_applied_to_project",
        "search_knowledge",
        "list_saved_items",
        "get_knowledge_stats",
        "cleanup_media_files",
        "delete_saved_item",
        "export_knowledge_markdown",
        "export_android_shortcut",
        "mark_inbox_status",
        "delete_inbox_item",
    }.issubset(names)

    status = json.loads(await server.get_setup_status())
    assert status["saved_items_count"] == 0
    assert status["cloud_inbox"]["configured"] is False
    assert status["max_video_height"] == 720
    assert "threads" in status["supported_platforms"]
    assert "reddit" in status["supported_platforms"]
    assert "github" in status["supported_platforms"]
    assert "article" in status["supported_platforms"]


def test_extract_media_url_expanded_platforms_and_punctuation() -> None:
    cases = [
        (
            "Şuna bak: https://www.instagram.com/share/reel/BA_xyz99/?igsh=123.",
            "instagram",
            "BA_xyz99",
            "https://www.instagram.com/share/reel/BA_xyz99/",
        ),
        (
            "https://www.instagram.com/share/ShareToken77/",
            "instagram",
            "ShareToken77",
            "https://www.instagram.com/share/ShareToken77/",
        ),
        (
            "(https://www.youtube.com/live/LiveId12345?si=abc)",
            "youtube",
            "LiveId12345",
            "https://www.youtube.com/watch?v=LiveId12345",
        ),
        (
            "https://www.youtube.com/embed/EmbId99999",
            "youtube",
            "EmbId99999",
            "https://www.youtube.com/watch?v=EmbId99999",
        ),
        (
            "https://www.tiktok.com/t/ZT8AbCdEf/",
            "tiktok",
            "ZT8AbCdEf",
            "https://www.tiktok.com/t/ZT8AbCdEf/",
        ),
        (
            "https://fxtwitter.com/dev/status/1911111111111111111?s=46!",
            "x",
            "1911111111111111111",
            "https://x.com/dev/status/1911111111111111111",
        ),
        (
            "https://lnkd.in/gAbCd123",
            "linkedin",
            "gAbCd123",
            "https://lnkd.in/gAbCd123",
        ),
        (
            "https://www.threads.com/@builder/post/C9AbCdEf123?xmt=1",
            "threads",
            "C9AbCdEf123",
            "https://www.threads.net/@builder/post/C9AbCdEf123",
        ),
        (
            "https://www.reddit.com/r/LocalLLaMA/comments/1abc2de/cool_mcp_tool/?utm_source=share",
            "reddit",
            "1abc2de",
            "https://www.reddit.com/r/LocalLLaMA/comments/1abc2de/cool_mcp_tool/",
        ),
        (
            "https://redd.it/1xyz999.",
            "reddit",
            "1xyz999",
            "https://redd.it/1xyz999",
        ),
        (
            "Great MCP repo: https://github.com/modelcontextprotocol/python-sdk?tab=readme-ov-file",
            "github",
            "modelcontextprotocol_python-sdk",
            "https://github.com/modelcontextprotocol/python-sdk",
        ),
        (
            "Read this guide https://developers.cloudflare.com/workers/runtime-apis/fetch/",
            "article",
            None,
            "https://developers.cloudflare.com/workers/runtime-apis/fetch/",
        ),
    ]
    for raw, platform, media_id, canonical in cases:
        parsed = extract_media_url(raw)
        assert parsed.platform == platform
        if media_id is not None:
            assert parsed.media_id == media_id
        assert parsed.canonical_url == canonical


def test_parse_vtt_or_srt_deduplicates_rolling_captions() -> None:
    from send_to_agent.downloader import parse_vtt_or_srt

    vtt = """WEBVTT
Kind: captions
Language: tr

00:00:01.000 --> 00:00:03.000
<c>Merhaba</c> arkadaşlar &amp; geliştiriciler

00:00:03.000 --> 00:00:05.000
Merhaba arkadaşlar &amp; geliştiriciler bugün MCP kuruyoruz

00:00:05.000 --> 00:00:07.000
bugün MCP kuruyoruz
"""
    parsed = parse_vtt_or_srt(vtt)
    assert "[00:01] Merhaba arkadaşlar & geliştiriciler" in parsed
    assert "[00:03] bugün MCP kuruyoruz" in parsed
    assert parsed.count("bugün MCP kuruyoruz") == 1


def test_extract_media_context_reuses_existing_transcript(tmp_path: Path) -> None:
    from send_to_agent.media_extract import extract_media_context

    fake_video = tmp_path / "demo.mp4"
    fake_video.write_bytes(b"fake")
    result = extract_media_context(
        fake_video,
        tmp_path / "frames",
        do_keyframes=False,
        do_transcribe=True,
        existing_transcript="[00:00] Instant platform caption",
    )
    assert result.transcript == "[00:00] Instant platform caption"
    assert "Reused existing platform subtitles" in result.transcript_note


def test_fts5_special_chars_cleanup_stats_export_and_overview(tmp_path: Path) -> None:
    db = KnowledgeDatabase(tmp_path / "knowledge.db")
    videos_dir = tmp_path / "videos"
    frames_dir = tmp_path / "frames"
    videos_dir.mkdir()
    frames_dir.mkdir()

    vfile = videos_dir / "youtube_Next01.mp4"
    vfile.write_bytes(b"0" * 4096)
    kdir = frames_dir / "youtube_Next01"
    kdir.mkdir()
    kfile = kdir / "frame_01.jpg"
    kfile.write_bytes(b"1" * 1024)

    item = db.upsert_item(
        url="https://www.youtube.com/shorts/Next01",
        platform="youtube",
        media_id="Next01",
        target_agent="antigravity",
        intent="skill",
        title="Next.js & MCP-Server caching trick",
        video_path=str(vfile),
        keyframes=[str(kfile)],
        transcript="[00:00] Use next.js caching with mcp-server",
    )
    db.save_analysis(
        item["id"],
        summary="Next.js + MCP caching architecture",
        tags="next.js, mcp-server, caching",
        key_points="- Cache D1 schema per isolate\n- Reuse httpx connection pool",
        project_applicability="Apply directly to worker/src/index.ts",
    )

    # FTS5 queries with hyphens and dots should not fail or negate tokens
    assert len(db.search_items("mcp-server")) == 1
    assert len(db.search_items("next.js")) == 1
    assert len(db.search_items("cach")) == 1

    # Stats check
    stats = db.get_stats(videos_dir=videos_dir, frames_dir=frames_dir)
    assert stats["total_items"] == 1
    assert stats["by_platform"]["youtube"] == 1
    assert stats["storage"]["videos_bytes"] == 4096
    assert stats["storage"]["frames_bytes"] == 1024

    # Overview check
    overview = db.get_overview()
    assert len(overview) == 1
    assert overview[0]["highlights"] == [
        "Cache D1 schema per isolate",
        "Reuse httpx connection pool",
    ]

    # Markdown export check
    md = db.export_markdown(include_transcript=True)
    assert "Next.js & MCP-Server caching trick" in md
    assert "Cache D1 schema per isolate" in md
    assert "<details><summary>Transcript</summary>" in md

    # Cleanup dry_run should NOT delete files
    dry = db.cleanup_media_files(older_than_days=0, only_processed=True, dry_run=True)
    assert dry["files_removed"] == 2
    assert vfile.exists()

    # Actual cleanup deletes files while preserving SQLite knowledge notes
    cleaned = db.cleanup_media_files(older_than_days=0, only_processed=True, dry_run=False)
    assert cleaned["files_removed"] == 2
    assert not vfile.exists()
    preserved = db.get_item(item["id"])
    assert preserved is not None
    assert preserved["summary"] == "Next.js + MCP caching architecture"
    assert preserved["video_path"] == ""

    # Delete item cleanly removes row
    deleted = db.delete_item(item["id"])
    assert deleted is not None and deleted["deleted"] is True
    assert db.count_items() == 0


@pytest.mark.asyncio
async def test_proactive_project_matcher_and_overview_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from send_to_agent import server

    data_dir = tmp_path / "data"
    proj_dir = tmp_path / "demo-cloudflare-mcp"
    proj_dir.mkdir()
    (proj_dir / "skills").mkdir()
    (proj_dir / "package.json").write_text(
        json.dumps({"devDependencies": {"typescript": "^5.0.0", "vitest": "^2.0.0"}}),
        encoding="utf-8",
    )
    (proj_dir / "cloudflare.config.ts").write_text("export default {};", encoding="utf-8")
    (proj_dir / "pyproject.toml").write_text(
        '[project]\ndependencies = ["mcp>=2.0.0", "httpx>=0.28.0"]\n',
        encoding="utf-8",
    )

    monkeypatch.setenv("SEND_TO_AGENT_DATA_DIR", str(data_dir))
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_URL", raising=False)
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_TOKEN", raising=False)

    _, db, _ = server._runtime()
    saved = db.upsert_item(
        url="https://www.instagram.com/reel/SkillCf01/",
        platform="instagram",
        media_id="SkillCf01",
        target_agent="antigravity",
        intent="skill",
        title="Cloudflare D1 + MCP Skill automation",
    )
    db.save_analysis(
        saved["id"],
        summary="Build a Cloudflare Workers D1 caching skill for MCP agents",
        tags="cloudflare, d1, mcp, skill",
        key_points="- Auto-cache schema in Workers\n- Add proactive project skill",
        project_applicability="Fits Cloudflare + Python MCP repositories",
    )

    # 1. check_project_matches finds the skill video and crafts a TR/EN suggestion question
    match_res = json.loads(
        await server.check_project_matches(
            project_dir=str(proj_dir), include_unread_inbox=False
        )
    )
    assert match_res["matched_count"] == 1
    top = match_res["matches"][0]
    assert top["item_id"] == saved["id"]
    assert top["recommendation_type"] == "skill"
    assert "cloudflare" in top["matched_keywords"]
    assert "projenize uygun" in top["suggested_question_tr"]

    # 2. get_video_overview returns all videos & highlights in one call (markdown & json)
    overview_json = json.loads(await server.get_video_overview(include_cloud=False))
    assert overview_json["total_count"] == 1
    assert len(overview_json["items"][0]["highlights"]) == 2

    overview_md = await server.get_video_overview(
        include_cloud=False, output_format="markdown"
    )
    assert "Tüm Videolar & Önemli Özetler" in overview_md
    assert "Auto-cache schema in Workers" in overview_md

    # 3. mark_applied_to_project prevents duplicate suggestion in the same project
    marked = json.loads(
        await server.mark_applied_to_project(
            saved["id"], proj_dir.name, note="Installed skill", decision="applied"
        )
    )
    assert marked["updated"] is True

    after_res = json.loads(
        await server.check_project_matches(
            project_dir=str(proj_dir), include_unread_inbox=False
        )
    )
    assert after_res["matched_count"] == 0


def test_content_resource_mining_and_html_reader() -> None:
    from send_to_agent.content_extract import extract_resources_from_text, html_to_clean_text

    res = extract_resources_from_text(
        "Check https://github.com/astral-sh/uv and run `uv add httpx` or `npm install @cloudflare/workers-types`",
        "Also install faster-whisper via `pip install faster-whisper`.",
    )
    assert "https://github.com/astral-sh/uv" in res["repos"]
    assert "httpx" in res["packages"]
    assert "@cloudflare/workers-types" in res["packages"]
    assert "faster-whisper" in res["packages"]
    assert any("uv add httpx" in cmd for cmd in res["commands"])

    html = """
    <html><head><title>Edge Caching Guide</title><meta name="description" content="D1 tips"><style>body{color:red}</style></head>
    <body><script>alert(1)</script><article><h1>Fast D1 Queries</h1><p>Cache schema once per isolate.</p></article></body></html>
    """
    title, description, body = html_to_clean_text(html)
    assert title == "Edge Caching Guide"
    assert description == "D1 tips"
    assert "Fast D1 Queries" in body
    assert "Cache schema once per isolate." in body
    assert "alert(1)" not in body


@pytest.mark.asyncio
async def test_skill_generator_stars_and_collections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from send_to_agent import server

    data_dir = tmp_path / "data"
    proj_dir = tmp_path / "my-app"
    proj_dir.mkdir()

    monkeypatch.setenv("SEND_TO_AGENT_DATA_DIR", str(data_dir))
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_URL", raising=False)
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_TOKEN", raising=False)

    _, db, _ = server._runtime()
    item = db.upsert_item(
        url="https://github.com/ahmetsozerii/send-to-agent",
        platform="github",
        media_id="ahmetsozerii_send-to-agent",
        target_agent="antigravity",
        intent="skill",
        title="Send to Agent Workflow",
    )
    await server.save_item_analysis(
        item["id"],
        summary="Automate mobile-to-IDE video research with `uv add mcp` and https://github.com/modelcontextprotocol/python-sdk",
        tags="mcp, workflow, automation",
        key_points="- Pull unread items automatically\n- Generate project skills",
        project_applicability="Use inside any coding repository",
    )

    # Toggle star & assign collection
    star_res = json.loads(await server.toggle_saved_star(item["id"], starred=True))
    assert star_res["updated"] is True
    assert star_res["item"]["starred"] is True

    col_res = json.loads(await server.set_saved_collection(item["id"], "ai-skills"))
    assert col_res["updated"] is True
    assert col_res["item"]["collection"] == "ai-skills"

    filtered = json.loads(
        await server.list_saved_items(starred_only=True, collection="ai-skills")
    )
    assert filtered["count"] == 1
    assert (
        "https://github.com/modelcontextprotocol/python-sdk"
        in filtered["results"][0]["extracted_resources"]["repos"]
    )

    filtered_empty = json.loads(
        await server.list_saved_items(starred_only=True, collection="other")
    )
    assert filtered_empty["count"] == 0

    ov = json.loads(
        await server.get_video_overview(
            include_cloud=False, starred_only=True, collection="ai-skills"
        )
    )
    assert ov["total_count"] == 1
    assert ov["items"][0]["starred"] is True
    assert ov["items"][0]["collection"] == "ai-skills"

    # Generate universal .agents/skills/<slug>/SKILL.md
    gen_agents = json.loads(
        await server.generate_skill_from_video(
            item["id"],
            project_dir=str(proj_dir),
            skill_name="mobile-video-tactics",
            target_format="agents",
        )
    )
    assert gen_agents["created"] is True
    skill_file = Path(gen_agents["file_path"])
    assert skill_file.exists()
    content = skill_file.read_text(encoding="utf-8")
    assert "name: mobile-video-tactics" in content
    assert "Pull unread items automatically" in content
    assert "modelcontextprotocol/python-sdk" in content

    # Generate Cursor .cursor/rules/<slug>.mdc
    gen_cursor = json.loads(
        await server.generate_skill_from_video(
            item["id"],
            project_dir=str(proj_dir),
            skill_name="mobile-video-tactics",
            target_format="cursor",
        )
    )
    assert gen_cursor["created"] is True
    cursor_file = Path(gen_cursor["file_path"])
    assert cursor_file.suffix == ".mdc"
    assert cursor_file.exists()


def test_pure_python_qr_terminal_renderer() -> None:
    from send_to_agent.qr_terminal import encode_qr_matrix, render_qr_terminal

    url = "https://send-to-agent-inbox.demo.workers.dev/#token=abcdef0123456789abcdef0123456789"
    matrix = encode_qr_matrix(url)
    size = len(matrix)
    assert size >= 29
    assert all(len(row) == size for row in matrix)
    # Verify top-left 7x7 finder pattern outer ring is dark (True)
    assert all(matrix[0][c] for c in range(7))
    assert all(matrix[6][c] for c in range(7))
    assert all(matrix[r][0] for r in range(7))
    assert all(matrix[r][6] for r in range(7))

    rendered = render_qr_terminal(url)
    assert len(rendered.splitlines()) >= (size // 2)
    assert any(ch in rendered for ch in ("█", "▀", "▄"))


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


def test_uninstall_targets_and_keep_data_guardrails(tmp_path: Path) -> None:
    from send_to_agent.setup_wizard import collect_uninstall_targets, run_uninstall

    fake_home = tmp_path / "home"
    data_dir = fake_home / ".send-to-agent"
    skill_dir = fake_home / ".gemini" / "config" / "skills" / "send-to-agent"
    codex_skill = fake_home / ".codex" / "skills" / "send-to-agent"
    repo_dir = data_dir / "repo"

    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("demo", encoding="utf-8")
    codex_skill.mkdir(parents=True)
    (codex_skill / "SKILL.md").write_text("demo", encoding="utf-8")
    repo_dir.mkdir(parents=True)
    (repo_dir / "README.md").write_text("repo", encoding="utf-8")
    (data_dir / ".env").write_text("SEND_TO_AGENT_DEFAULT_AGENT=all\n", encoding="utf-8")
    (data_dir / "knowledge.db").write_text("sqlite-data", encoding="utf-8")

    # Guardrail: passing fake_home as data_dir must never include fake_home itself
    guarded = collect_uninstall_targets(fake_home, fake_home, keep_data=False)
    assert fake_home not in guarded

    # Dry run must not delete anything
    dry = run_uninstall(home_dir=fake_home, data_dir=data_dir, keep_data=False, dry_run=True)
    assert len(dry["targets"]) == 3
    assert skill_dir.exists() and data_dir.exists()

    # keep_data=True removes skill folders, repo, and .env while preserving knowledge.db
    partial = run_uninstall(home_dir=fake_home, data_dir=data_dir, keep_data=True, dry_run=False)
    assert not partial["failed"]
    assert not skill_dir.exists()
    assert not codex_skill.exists()
    assert not repo_dir.exists()
    assert not (data_dir / ".env").exists()
    assert (data_dir / "knowledge.db").exists()

    # Full uninstall removes remaining data_dir cleanly
    full = run_uninstall(home_dir=fake_home, data_dir=data_dir, keep_data=False, dry_run=False)
    assert not full["failed"]
    assert not data_dir.exists()


@pytest.mark.asyncio
async def test_purge_all_videos_and_lifecycle_upgrade_and_mcp_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from send_to_agent import server
    from send_to_agent.lifecycle import (
        backup_user_data,
        migrate_knowledge_database,
        overlay_bundled_upgrade,
        remove_mcp_config_entries,
        sync_agent_skills,
    )

    fake_home = tmp_path / "home"
    data_dir = fake_home / ".send-to-agent"
    videos_dir = data_dir / "videos"
    frames_dir = data_dir / "frames" / "vid1"
    videos_dir.mkdir(parents=True)
    frames_dir.mkdir(parents=True)

    monkeypatch.setenv("SEND_TO_AGENT_DATA_DIR", str(data_dir))
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_URL", raising=False)
    monkeypatch.delenv("SEND_TO_AGENT_INBOX_TOKEN", raising=False)

    # Verify purge_all_videos is registered in MCP tools
    tools = await server.mcp.list_tools()
    assert "purge_all_videos" in {t.name for t in tools}

    # Create cached video, frame, orphan cache file, and DB record
    vfile = videos_dir / "vid1.mp4"
    vfile.write_bytes(b"v" * 4096)
    orphan = videos_dir / "orphan.part"
    orphan.write_bytes(b"x" * 1024)
    kfile = frames_dir / "f1.jpg"
    kfile.write_bytes(b"k" * 2048)

    _, db, _ = server._runtime()
    item = db.upsert_item(
        url="https://www.youtube.com/shorts/Purge01",
        platform="youtube",
        media_id="Purge01",
        title="Cache purge test",
        video_path=str(vfile),
        keyframes=[str(kfile)],
    )
    db.save_analysis(item["id"], summary="Important note to keep")

    # 1. Data-preserving upgrade backup + DB migration + skill sync + overlay
    (data_dir / ".env").write_text("SEND_TO_AGENT_DEFAULT_AGENT=antigravity\n", encoding="utf-8")
    bdir = backup_user_data(data_dir)
    assert bdir is not None and (bdir / "knowledge.db").is_file() and (bdir / ".env").is_file()

    mig = migrate_knowledge_database(data_dir / "knowledge.db")
    assert mig["preserved_items"] == 1

    (fake_home / ".codex").mkdir(parents=True)
    bundle_src = tmp_path / "bundle_v5"
    (bundle_src / "mcp-server").mkdir(parents=True)
    (bundle_src / "mcp-server" / "marker.txt").write_text("v5", encoding="utf-8")
    (bundle_src / "SKILL.md").write_text("# v5 skill", encoding="utf-8")
    parts = overlay_bundled_upgrade(bundle_src, data_dir / "repo")
    assert "mcp-server" in parts and "SKILL.md" in parts
    synced = sync_agent_skills(data_dir / "repo" / "skills" / "send-to-agent" / "SKILL.md", fake_home)
    assert any(p.name == "SKILL.md" for p in synced)

    # 2. purge_all_videos dry_run -> preserves files, reports exact count
    dry = json.loads(await server.purge_all_videos(delete_records=False, dry_run=True))
    assert dry["local"]["files_removed"] == 3
    assert vfile.exists() and orphan.exists() and kfile.exists()

    # 3. purge_all_videos media-only -> removes all media files, preserves SQLite summary
    media_only = json.loads(await server.purge_all_videos(delete_records=False, dry_run=False))
    assert media_only["local"]["files_removed"] == 3
    assert media_only["local"]["records_preserved"] == 1
    assert not vfile.exists() and not orphan.exists() and not kfile.exists()
    assert db.get_item(item["id"]) is not None

    # 4. purge_all_videos delete_records=True -> deletes all records + VACUUM
    reset = json.loads(await server.purge_all_videos(delete_records=True, dry_run=False))
    assert reset["local"]["records_deleted"] == 1
    assert reset["local"]["vacuumed"] is True
    assert db.count_items() == 0

    # 5. Safe MCP config cleanup removes ONLY send-to-agent and preserves other servers
    ag_cfg = fake_home / ".gemini" / "antigravity" / "mcp_config.json"
    ag_cfg.parent.mkdir(parents=True)
    ag_cfg.write_text(
        json.dumps({"mcpServers": {"send-to-agent": {"command": "uv"}, "other-mcp": {"command": "node"}}}),
        encoding="utf-8",
    )
    codex_cfg = fake_home / ".codex" / "config.toml"
    codex_cfg.write_text(
        '[mcp_servers.other]\ncommand = "node"\n\n[mcp_servers.send-to-agent]\ncommand = "uv"\n\n[mcp_servers.send-to-agent.env]\nFOO = "1"\n\n[mcp_servers.keep]\ncommand = "python"\n',
        encoding="utf-8",
    )
    mcp_res = remove_mcp_config_entries(fake_home, dry_run=False)
    assert len(mcp_res["cleaned"]) == 2
    assert not mcp_res["errors"]
    ag_after = json.loads(ag_cfg.read_text(encoding="utf-8"))
    assert "send-to-agent" not in ag_after["mcpServers"]
    assert "other-mcp" in ag_after["mcpServers"]
    assert (ag_cfg.with_suffix(".json.bak")).is_file()
    codex_after = codex_cfg.read_text(encoding="utf-8")
    assert "send-to-agent" not in codex_after
    assert "[mcp_servers.other]" in codex_after and "[mcp_servers.keep]" in codex_after


@pytest.mark.asyncio
async def test_security_audit_regressions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from send_to_agent import server
    from send_to_agent.content_extract import is_github_repo_url, validate_public_http_url
    from send_to_agent.inbox_client import InboxClient
    from send_to_agent.lifecycle import remove_mcp_config_entries
    from send_to_agent.skill_generator import render_skill_markdown

    # 1. SSRF guard blocks loopback, private IPs, metadata IPs, and non-HTTP schemes
    for bad_url in (
        "http://127.0.0.1:8080/admin",
        "http://localhost:3000/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/secret",
        "http://192.168.1.1/",
        "file:///etc/passwd",
    ):
        with pytest.raises(ValueError):
            validate_public_http_url(bad_url)

    # 2. GitHub path-traversal repo segments rejected
    assert is_github_repo_url("https://github.com/owner/..") is None
    assert is_github_repo_url("https://github.com/../repo") is None

    # 3. InboxClient rejects query/path injection in inbox_id (would otherwise hit DELETE /inbox/?confirm=true)
    client = InboxClient("https://example.workers.dev", "secret-token")
    for bad_id in ("?confirm=true", "../inbox?confirm=true", "id/extra", ""):
        with pytest.raises(ValueError):
            await client.delete_item(bad_id)

    # 4. TOML cleanup preserves inline-commented sections and [[array]] tables
    fake_home = tmp_path / "sec_home"
    codex_cfg = fake_home / ".codex" / "config.toml"
    codex_cfg.parent.mkdir(parents=True)
    codex_cfg.write_text(
        '[mcp_servers.send-to-agent]\ncommand = "uv"\n\n'
        '[mcp_servers.work] # personal comment\ncommand = "node"\n\n'
        '[[projects]]\nname = "keep-me"\n',
        encoding="utf-8",
    )
    res_mcp = remove_mcp_config_entries(fake_home, dry_run=False)
    assert len(res_mcp["cleaned"]) == 1
    assert not res_mcp["errors"]
    updated_toml = codex_cfg.read_text(encoding="utf-8")
    assert "send-to-agent" not in updated_toml
    assert "[mcp_servers.work] # personal comment" in updated_toml
    assert '[[projects]]' in updated_toml and 'name = "keep-me"' in updated_toml

    # 5. YAML frontmatter escapes quotes and newlines safely
    md = render_skill_markdown(
        {"title": 'Evil "title"\ninjected: true', "summary": "Line 1\nLine 2", "platform": "article"},
        skill_name="safe-skill",
    )
    frontmatter_lines = md.splitlines()[1:3]
    assert frontmatter_lines[0] == "name: safe-skill"
    assert "\n" not in frontmatter_lines[1]
    assert frontmatter_lines[1].startswith('description: "')

    # 6. MCP export tools block arbitrary path traversal and non-.md overwrites
    data_dir = fake_home / ".send-to-agent"
    data_dir.mkdir(parents=True)
    monkeypatch.setenv("SEND_TO_AGENT_DATA_DIR", str(data_dir))
    monkeypatch.setenv("SEND_TO_AGENT_INBOX_URL", "https://example.workers.dev")
    monkeypatch.setenv("SEND_TO_AGENT_INBOX_TOKEN", "secret-token")

    bad_android = json.loads(
        await server.export_android_shortcut(output_path=str(tmp_path / "escaped.json"))
    )
    assert bad_android["exported"] is False

    bad_md_ext = json.loads(
        await server.export_knowledge_markdown(output_path=str(data_dir / "evil.sh"))
    )
    assert bad_md_ext["exported"] is False

    # 7. DB delete_item refuses to delete files outside data_dir
    outside_file = tmp_path / "do_not_delete.txt"
    outside_file.write_text("keep", encoding="utf-8")
    _, db, _ = server._runtime()
    row = db.upsert_item(
        url="https://example.com/a",
        platform="article",
        media_id="a1",
        video_path=str(outside_file),
    )
    db.delete_item(row["id"], delete_files=True)
    assert outside_file.exists()


def test_upgrade_never_runs_remote_git_and_version_is_1_9_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import argparse
    import inspect
    import subprocess

    import send_to_agent
    from send_to_agent import setup_wizard

    # 1. Version references match 1.9.0
    assert send_to_agent.__version__ == "1.9.0"

    # 2. setup_wizard contains zero subprocess git calls or remote-reset tokens
    import re

    wizard_src = inspect.getsource(setup_wizard)
    assert not re.search(r'["\']git["\']', wizard_src)
    assert ("origin" + "/main") not in wizard_src
    upgrade_src = inspect.getsource(setup_wizard.cmd_upgrade)
    for token in ("fetch", "pull", "clone", "reset"):
        assert token not in upgrade_src

    # 3. Running cmd_upgrade even with a .git directory never invokes git
    fake_home = tmp_path / "up_home"
    data_dir = fake_home / ".send-to-agent"
    repo_dir = data_dir / "repo"
    (repo_dir / ".git").mkdir(parents=True)
    (repo_dir / "SKILL.md").write_text("# skill v1.9", encoding="utf-8")
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / ".env").write_text("SEND_TO_AGENT_DEFAULT_AGENT=all\n", encoding="utf-8")

    monkeypatch.setenv("SEND_TO_AGENT_DATA_DIR", str(data_dir))
    monkeypatch.setattr(setup_wizard, "_repo_root", lambda: repo_dir)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    called_cmds: list[list[str]] = []

    def fake_run(cmd: list[str], *args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        called_cmds.append([str(c) for c in cmd])
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    ns = argparse.Namespace(
        source_dir="",
        deploy_cloudflare=False,
        with_transcribe=False,
        no_transcribe=False,
        skip_git=False,
        skip_sync=True,
        skip_backup=False,
        yes=True,
        lang="en",
    )
    rc = setup_wizard.cmd_upgrade(ns)
    assert rc == 0
    assert not any(cmd and Path(cmd[0]).name == "git" for cmd in called_cmds)

