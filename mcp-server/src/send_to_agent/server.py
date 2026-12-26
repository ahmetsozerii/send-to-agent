"""FastMCP / MCPServer (mcp 2.x) for send-to-agent."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Any

import yt_dlp
from mcp.server.mcpserver import MCPServer

from send_to_agent.config import Settings, load_settings
from send_to_agent.db import KnowledgeDatabase
from send_to_agent.downloader import download_media
from send_to_agent.inbox_client import InboxClient
from send_to_agent.media_extract import extract_media_context as run_media_extract
from send_to_agent.mobile_export import write_android_import_file

logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("send_to_agent.server")

mcp = MCPServer(
    "send-to-agent",
    instructions=(
        "Multi-platform social video inbox (Instagram Reels, YouTube Shorts, TikTok, X, LinkedIn) "
        "and local AI-agent knowledge base. Pull videos sent from the user's phone via list_inbox "
        "and ingest_inbox_item (or direct links via fetch_media). If you can read .mp4 files natively, "
        "inspect video_path directly; otherwise pass extract_keyframes=True and transcribe_audio=True "
        "(or call extract_media_context) for 100% free local speech transcripts + keyframe images. "
        "Always inspect the user's current project when intent='apply' to explain how to apply the "
        "video's tactic directly to their codebase, then save structured notes with save_item_analysis."
    ),
)


def _runtime() -> tuple[Settings, KnowledgeDatabase, InboxClient]:
    settings = load_settings()
    db = KnowledgeDatabase(settings.db_path)
    inbox = InboxClient(settings.inbox_url, settings.inbox_token)
    return settings, db, inbox


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


@mcp.tool()
async def get_setup_status() -> str:
    """Check local storage, yt-dlp, ffmpeg, faster-whisper, and personal Cloudflare inbox status."""
    settings, db, inbox = _runtime()
    cloud_status: dict[str, Any] = {
        "configured": inbox.is_configured,
        "inbox_url": settings.inbox_url or "(not set)",
    }
    if settings.inbox_url:
        try:
            cloud_status["health"] = await inbox.health()
        except Exception as exc:
            cloud_status["health_error"] = str(exc)

    return _json(
        {
            "data_dir": str(settings.data_dir),
            "db_path": str(settings.db_path),
            "videos_dir": str(settings.videos_dir),
            "default_agent": settings.default_agent,
            "saved_items_count": db.count_items(),
            "yt_dlp_version": yt_dlp.version.__version__,
            "ffmpeg_available": bool(shutil.which("ffmpeg")),
            "local_whisper_available": importlib.util.find_spec("faster_whisper") is not None,
            "whisper_model": settings.whisper_model,
            "cookies_from_browser": settings.cookies_from_browser or "(not set)",
            "cloud_inbox": cloud_status,
        }
    )


@mcp.tool()
async def list_inbox(
    status: str = "unread",
    agent: str = "",
    agent_exact: bool = False,
    platform: str = "all",
    limit: int = 20,
) -> str:
    """List videos sent from the user's phone to their personal Cloudflare inbox.

    Args:
        status: 'unread', 'downloaded', 'processed', 'archived', or 'all'.
        agent: Target agent filter (e.g. 'antigravity', 'codex', 'claude', 'cursor', or 'all').
               Defaults to SEND_TO_AGENT_DEFAULT_AGENT. Non-exact mode includes 'all' items.
        agent_exact: If True, excludes 'all' items and returns only exact agent matches.
        platform: Optional filter ('instagram', 'youtube', 'tiktok', 'x', 'linkedin', 'all').
        limit: Max items (1-100).
    """
    settings, _, inbox = _runtime()
    effective_agent = agent.strip().lower() or settings.default_agent
    items = await inbox.list_items(
        status=status,
        agent=effective_agent,
        agent_exact=agent_exact,
        platform=platform,
        limit=limit,
    )
    return _json(
        {
            "count": len(items),
            "status_filter": status,
            "agent_filter": effective_agent,
            "platform_filter": platform,
            "items": items,
        }
    )


@mcp.tool()
async def ingest_inbox_item(
    inbox_id: str,
    download_video: bool = True,
    extract_keyframes: bool = False,
    transcribe_audio: bool = False,
    max_frames: int = 6,
) -> str:
    """Download a video from the cloud inbox, archive locally, and return video/transcript/keyframes.

    Tip for agents:
    - If your runtime supports native video inspection (e.g. Antigravity), read `item.video_path` directly.
    - If your runtime only supports text + images (e.g. Codex, Claude Code, Cursor), set
      `extract_keyframes=True` and `transcribe_audio=True` (100% free local ffmpeg + faster-whisper).

    Args:
        inbox_id: Inbox item ID from list_inbox.
        download_video: Download the .mp4 video locally (default True).
        extract_keyframes: Extract representative .jpg screenshots via local ffmpeg ($0).
        transcribe_audio: Run local faster-whisper speech-to-text ($0).
        max_frames: Number of keyframes to extract when extract_keyframes=True (1-12).
    """
    settings, db, inbox = _runtime()
    inbox_item = await inbox.get_item(inbox_id)
    downloaded = await asyncio.to_thread(
        download_media,
        str(inbox_item["url"]),
        settings.videos_dir,
        download_video=download_video,
        cookies_from_browser=settings.cookies_from_browser,
        cookies_file=settings.cookies_file,
    )

    extraction_notes: dict[str, str] = {}
    keyframes: list[str] = []
    transcript = ""
    if downloaded.video_path and (extract_keyframes or transcribe_audio):
        extracted = await asyncio.to_thread(
            run_media_extract,
            Path(downloaded.video_path),
            settings.frames_dir,
            do_keyframes=extract_keyframes,
            do_transcribe=transcribe_audio,
            max_frames=max_frames,
            whisper_model=settings.whisper_model,
        )
        keyframes = extracted.keyframes
        transcript = extracted.transcript
        extraction_notes = {
            "keyframes": extracted.keyframe_note,
            "transcript": extracted.transcript_note,
        }

    saved = db.upsert_item(
        url=downloaded.canonical_url,
        platform=downloaded.platform,
        media_id=downloaded.media_id,
        inbox_id=inbox_id,
        target_agent=str(inbox_item.get("target_agent") or "all"),
        intent=str(inbox_item.get("intent") or "apply"),
        uploader=downloaded.uploader,
        uploader_id=downloaded.uploader_id,
        title=downloaded.title,
        caption=downloaded.caption,
        duration_sec=downloaded.duration_sec,
        upload_date=downloaded.upload_date,
        view_count=downloaded.view_count,
        like_count=downloaded.like_count,
        video_path=downloaded.video_path,
        thumbnail_path=downloaded.thumbnail_path,
        transcript=transcript,
        keyframes=keyframes,
        user_note=str(inbox_item.get("note") or ""),
        status="downloaded",
    )

    try:
        await inbox.update_item(
            inbox_id,
            status="downloaded",
            uploader=downloaded.uploader,
            caption=downloaded.caption[:2000],
        )
    except Exception as exc:
        logger.warning("Failed to update cloud inbox item %s: %s", inbox_id, exc)

    return _json(
        {
            "item": saved,
            "extraction": extraction_notes,
            "next_step": (
                "Inspect item.video_path natively if your agent supports video, OR inspect "
                "item.transcript and item.keyframes (call extract_media_context if not extracted yet). "
                "Then analyze how to apply the video's tactic to the user's current project and save "
                "notes via save_item_analysis."
            ),
        }
    )


@mcp.tool()
async def fetch_media(
    url: str,
    note: str = "",
    agent: str = "",
    intent: str = "apply",
    download_video: bool = True,
    extract_keyframes: bool = False,
    transcribe_audio: bool = False,
    max_frames: int = 6,
) -> str:
    """Directly download and archive a video from Instagram, YouTube, TikTok, X, or LinkedIn.

    Works even without a Cloudflare inbox configured.
    """
    settings, db, _ = _runtime()
    target_agent = agent.strip().lower() or settings.default_agent
    downloaded = await asyncio.to_thread(
        download_media,
        url,
        settings.videos_dir,
        download_video=download_video,
        cookies_from_browser=settings.cookies_from_browser,
        cookies_file=settings.cookies_file,
    )

    extraction_notes: dict[str, str] = {}
    keyframes: list[str] = []
    transcript = ""
    if downloaded.video_path and (extract_keyframes or transcribe_audio):
        extracted = await asyncio.to_thread(
            run_media_extract,
            Path(downloaded.video_path),
            settings.frames_dir,
            do_keyframes=extract_keyframes,
            do_transcribe=transcribe_audio,
            max_frames=max_frames,
            whisper_model=settings.whisper_model,
        )
        keyframes = extracted.keyframes
        transcript = extracted.transcript
        extraction_notes = {
            "keyframes": extracted.keyframe_note,
            "transcript": extracted.transcript_note,
        }

    saved = db.upsert_item(
        url=downloaded.canonical_url,
        platform=downloaded.platform,
        media_id=downloaded.media_id,
        target_agent=target_agent,
        intent=intent,
        uploader=downloaded.uploader,
        uploader_id=downloaded.uploader_id,
        title=downloaded.title,
        caption=downloaded.caption,
        duration_sec=downloaded.duration_sec,
        upload_date=downloaded.upload_date,
        view_count=downloaded.view_count,
        like_count=downloaded.like_count,
        video_path=downloaded.video_path,
        thumbnail_path=downloaded.thumbnail_path,
        transcript=transcript,
        keyframes=keyframes,
        user_note=note,
        status="downloaded",
    )
    return _json({"item": saved, "extraction": extraction_notes})


@mcp.tool()
async def extract_media_context(
    item_id: str,
    extract_keyframes: bool = True,
    transcribe_audio: bool = True,
    max_frames: int = 6,
) -> str:
    """Extract local keyframes (.jpg via ffmpeg) and/or speech transcript (local faster-whisper, $0).

    Use this whenever an AI agent cannot watch .mp4 video files directly (Codex, Claude Code, Cursor).
    """
    settings, db, _ = _runtime()
    item = db.get_item(item_id)
    if item is None:
        return _json({"error": f"Item not found: {item_id}"})
    video_path = str(item.get("video_path") or "")
    if not video_path:
        return _json({"error": "No local video_path stored for this item."})

    extracted = await asyncio.to_thread(
        run_media_extract,
        Path(video_path),
        settings.frames_dir,
        do_keyframes=extract_keyframes,
        do_transcribe=transcribe_audio,
        max_frames=max_frames,
        whisper_model=settings.whisper_model,
    )
    updated = db.update_media_context(
        item["id"],
        transcript=extracted.transcript if transcribe_audio else None,
        keyframes=extracted.keyframes if extract_keyframes else None,
    )
    return _json(
        {
            "item": updated,
            "keyframe_note": extracted.keyframe_note,
            "transcript_note": extracted.transcript_note,
        }
    )


@mcp.tool()
async def save_item_analysis(
    item_id: str,
    summary: str,
    tags: str = "",
    key_points: str = "",
    project_applicability: str = "",
) -> str:
    """Save the analyzed summary, key points, tags, and project-application plan to SQLite + cloud inbox."""
    _, db, inbox = _runtime()
    updated = db.save_analysis(
        item_id,
        summary=summary,
        tags=tags,
        key_points=key_points,
        project_applicability=project_applicability,
        status="processed",
    )
    if updated is None:
        return _json({"error": f"Item not found: {item_id}"})

    cloud_synced = False
    if updated.get("inbox_id") and inbox.is_configured:
        try:
            await inbox.update_item(
                str(updated["inbox_id"]),
                status="processed",
                summary=summary[:4000],
                tags=tags[:500],
            )
            cloud_synced = True
        except Exception as exc:
            logger.warning("Failed to sync analysis to cloud inbox: %s", exc)

    return _json({"saved": True, "cloud_synced": cloud_synced, "item": updated})


@mcp.tool()
async def search_knowledge(
    query: str,
    platform: str = "all",
    agent: str = "all",
    limit: int = 10,
) -> str:
    """Full-text search across all saved videos (captions, transcripts, summaries, project plans, tags)."""
    _, db, _ = _runtime()
    results = db.search_items(query, platform=platform, agent=agent, limit=limit)
    return _json({"query": query, "count": len(results), "results": results})


@mcp.tool()
async def list_saved_items(
    limit: int = 20,
    status: str = "",
    platform: str = "all",
    agent: str = "all",
    tag: str = "",
) -> str:
    """List locally archived videos and analyses."""
    _, db, _ = _runtime()
    results = db.list_items(
        limit=limit, status=status, platform=platform, agent=agent, tag=tag
    )
    return _json({"count": len(results), "results": results})


@mcp.tool()
async def export_android_shortcut(
    output_path: str = "",
    language: str = "tr",
    mode: str = "picker",
    agents: str = "all,antigravity,codex,claude,cursor",
) -> str:
    """Generate a ready-to-import Android HTTP Shortcuts JSON file for the user's phone.

    Args:
        output_path: Optional file path. Defaults to ~/.send-to-agent/ajanina-yolla-android.json (or EN).
        language: 'tr' ('Ajanına Yolla') or 'en' ('Send to Agent').
        mode: 'picker' (one shortcut with 1-tap agent chooser) or 'separate' (one shortcut per agent).
        agents: Comma-separated agent slugs to include.
    """
    settings, _, inbox = _runtime()
    if not inbox.is_configured:
        return _json(
            {
                "error": "Configure SEND_TO_AGENT_INBOX_URL and SEND_TO_AGENT_INBOX_TOKEN first."
            }
        )
    default_name = (
        "ajanina-yolla-android.json"
        if language.lower().startswith("tr")
        else "send-to-agent-android.json"
    )
    target = Path(output_path).expanduser() if output_path else (settings.data_dir / default_name)
    agent_list = [a.strip() for a in agents.split(",") if a.strip()]
    written = write_android_import_file(
        target,
        inbox_url=settings.inbox_url,
        inbox_token=settings.inbox_token,
        language=language,
        mode=mode,
        agents=agent_list,
    )
    return _json(
        {
            "exported": True,
            "file_path": str(written),
            "mode": mode,
            "language": language,
            "agents": agent_list,
            "instructions": (
                "Send this JSON file to your Android phone, open HTTP Shortcuts, tap Menu -> "
                "Import / Export -> Import from File, and pick this file. Keep the file private!"
            ),
        }
    )


@mcp.tool()
async def mark_inbox_status(inbox_id: str, status: str) -> str:
    """Update status of a cloud inbox item ('unread', 'downloaded', 'processed', 'archived')."""
    _, _, inbox = _runtime()
    item = await inbox.update_item(inbox_id, status=status)
    return _json({"updated": True, "item": item})


@mcp.tool()
async def delete_inbox_item(inbox_id: str) -> str:
    """Permanently delete an item from the cloud inbox."""
    _, _, inbox = _runtime()
    deleted = await inbox.delete_item(inbox_id)
    return _json({"deleted": deleted, "inbox_id": inbox_id})


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
