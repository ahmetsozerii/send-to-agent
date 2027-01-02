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
from send_to_agent.content_extract import extract_resources_from_text
from send_to_agent.db import KnowledgeDatabase
from send_to_agent.downloader import DownloadedMedia, download_media
from send_to_agent.inbox_client import InboxClient
from send_to_agent.media_extract import extract_media_context as run_media_extract
from send_to_agent.mobile_export import write_android_import_file
from send_to_agent.platforms import SUPPORTED_PLATFORMS
from send_to_agent.project_matcher import inspect_project_profile, match_items_to_project
from send_to_agent.skill_generator import write_skill_for_project

logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("send_to_agent.server")

mcp = MCPServer(
    "send-to-agent",
    instructions=(
        "Multi-platform social video, GitHub repository, and web article inbox (Instagram Reels/Share, "
        "YouTube Shorts/Videos/Live, TikTok, X, LinkedIn, Threads, Reddit, GitHub, Web Articles) and "
        "local AI-agent knowledge base. Pull links sent from the user's phone via list_inbox + "
        "ingest_inbox_item (or ingest_next_unread for 1-step pull, or fetch_media for direct links). "
        "Use get_video_overview to show ALL shared videos/articles and their key highlights in one "
        "unified view (filterable by starred_only or collection). While developing in a project, "
        "proactively call check_project_matches(project_dir=...) to find shared items whose skills, "
        "repos, or tactics fit the active project and offer to install/apply them — or call "
        "generate_skill_from_video to turn a video directly into a reusable SKILL.md / .mdc rule; "
        "record applied or skipped items with mark_applied_to_project. Existing platform subtitles "
        "and GitHub/article texts are extracted instantly at $0; otherwise pass extract_keyframes=True "
        "and transcribe_audio=True."
    ),
)

_DB_CACHE: dict[Path, KnowledgeDatabase] = {}
_INBOX_CACHE: dict[tuple[str, str], InboxClient] = {}


def _runtime() -> tuple[Settings, KnowledgeDatabase, InboxClient]:
    settings = load_settings()
    db_key = settings.db_path.resolve()
    db = _DB_CACHE.get(db_key)
    if db is None:
        db = KnowledgeDatabase(settings.db_path)
        _DB_CACHE[db_key] = db

    inbox_key = (settings.inbox_url, settings.inbox_token)
    inbox = _INBOX_CACHE.get(inbox_key)
    if inbox is None:
        inbox = InboxClient(settings.inbox_url, settings.inbox_token)
        _INBOX_CACHE[inbox_key] = inbox

    return settings, db, inbox


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


async def _download_and_extract(
    url: str,
    settings: Settings,
    *,
    download_video: bool = True,
    extract_keyframes: bool = False,
    transcribe_audio: bool = False,
    max_frames: int = 6,
    force_redownload: bool = False,
) -> tuple[DownloadedMedia, str, list[str], dict[str, Any]]:
    downloaded = await asyncio.to_thread(
        download_media,
        url,
        settings.videos_dir,
        download_video=download_video,
        cookies_from_browser=settings.cookies_from_browser,
        cookies_file=settings.cookies_file,
        max_height=settings.max_video_height,
        force_redownload=force_redownload,
        extract_subtitles=True,
        subtitle_langs=settings.subtitle_langs,
    )

    extraction_notes: dict[str, Any] = {
        "cached_video": downloaded.cached,
        "subtitles": downloaded.subtitle_note,
    }
    keyframes: list[str] = []
    transcript = downloaded.subtitle_transcript

    if downloaded.video_path and (extract_keyframes or transcribe_audio):
        extracted = await asyncio.to_thread(
            run_media_extract,
            Path(downloaded.video_path),
            settings.frames_dir,
            do_keyframes=extract_keyframes,
            do_transcribe=transcribe_audio,
            max_frames=max_frames,
            whisper_model=settings.whisper_model,
            existing_transcript=transcript,
        )
        keyframes = extracted.keyframes
        transcript = extracted.transcript or transcript
        extraction_notes["keyframes"] = extracted.keyframe_note
        extraction_notes["transcript"] = extracted.transcript_note

    return downloaded, transcript, keyframes, extraction_notes


async def _ingest_single_inbox_item(
    inbox_item: dict[str, Any],
    settings: Settings,
    db: KnowledgeDatabase,
    inbox: InboxClient,
    *,
    download_video: bool = True,
    extract_keyframes: bool = False,
    transcribe_audio: bool = False,
    max_frames: int = 6,
    force_redownload: bool = False,
) -> dict[str, Any]:
    inbox_id = str(inbox_item["id"])
    downloaded, transcript, keyframes, extraction_notes = await _download_and_extract(
        str(inbox_item["url"]),
        settings,
        download_video=download_video,
        extract_keyframes=extract_keyframes,
        transcribe_audio=transcribe_audio,
        max_frames=max_frames,
        force_redownload=force_redownload,
    )

    merged_resources = extract_resources_from_text(
        downloaded.title,
        downloaded.caption,
        transcript,
        str(inbox_item.get("note") or ""),
    )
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
        extracted_resources=merged_resources,
        starred=bool(inbox_item.get("starred", False)),
        collection=str(inbox_item.get("collection") or ""),
        user_note=str(inbox_item.get("note") or ""),
        status="downloaded",
    )

    try:
        await inbox.update_item(
            inbox_id,
            status="downloaded",
            uploader=downloaded.uploader,
            caption=downloaded.caption[:2000],
            extracted_resources=merged_resources,
        )
    except Exception as exc:
        logger.warning("Failed to update cloud inbox item %s: %s", inbox_id, exc)

    return {
        "item": saved,
        "extraction": extraction_notes,
    }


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

    stats = db.get_stats(videos_dir=settings.videos_dir, frames_dir=settings.frames_dir)
    return _json(
        {
            "data_dir": str(settings.data_dir),
            "db_path": str(settings.db_path),
            "videos_dir": str(settings.videos_dir),
            "default_agent": settings.default_agent,
            "saved_items_count": stats["total_items"],
            "storage_mb": stats["storage"]["total_mb"],
            "yt_dlp_version": yt_dlp.version.__version__,
            "ffmpeg_available": bool(shutil.which("ffmpeg")),
            "local_whisper_available": importlib.util.find_spec("faster_whisper") is not None,
            "whisper_model": settings.whisper_model,
            "max_video_height": settings.max_video_height,
            "subtitle_langs": list(settings.subtitle_langs),
            "supported_platforms": list(SUPPORTED_PLATFORMS),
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
    q: str = "",
    starred_only: bool = False,
    collection: str = "",
    limit: int = 20,
) -> str:
    """List videos, GitHub repos, and articles sent from the user's phone to their personal Cloudflare inbox.

    Args:
        status: 'unread', 'downloaded', 'processed', 'archived', or 'all'.
        agent: Target agent filter (e.g. 'antigravity', 'codex', 'claude', 'cursor', or 'all').
               Defaults to SEND_TO_AGENT_DEFAULT_AGENT. Non-exact mode includes 'all' items.
        agent_exact: If True, excludes 'all' items and returns only exact agent matches.
        platform: Optional filter ('instagram', 'youtube', 'tiktok', 'x', 'linkedin', 'threads', 'reddit', 'github', 'article', 'all').
        q: Optional search filter matching url, note, uploader, summary, or tags.
        starred_only: If True, return only starred/favorite items.
        collection: Optional collection/project group filter (e.g. 'backend', 'ai-skills').
        limit: Max items (1-100).
    """
    settings, _, inbox = _runtime()
    effective_agent = agent.strip().lower() or settings.default_agent
    items = await inbox.list_items(
        status=status,
        agent=effective_agent,
        agent_exact=agent_exact,
        platform=platform,
        q=q,
        starred_only=starred_only,
        collection=collection,
        limit=limit,
    )
    return _json(
        {
            "count": len(items),
            "status_filter": status,
            "agent_filter": effective_agent,
            "platform_filter": platform,
            "starred_only": starred_only,
            "collection_filter": collection,
            "query": q,
            "items": items,
        }
    )


@mcp.tool()
async def push_to_inbox(
    url: str,
    note: str = "",
    agent: str = "",
    intent: str = "apply",
    collection: str = "",
    starred: bool = False,
) -> str:
    """Enqueue a video, GitHub repo, or article link into the user's personal Cloudflare inbox.

    Args:
        url: Video, GitHub repository, or web article URL.
        note: Optional instruction or context for the receiving agent.
        agent: Target agent ('all', 'antigravity', 'codex', 'claude', 'cursor'). Defaults to SEND_TO_AGENT_DEFAULT_AGENT.
        intent: 'apply', 'learn', 'skill', or 'idea'.
        collection: Optional collection/project group name.
        starred: Mark as favorite immediately (default False).
    """
    settings, _, inbox = _runtime()
    target_agent = agent.strip().lower() or settings.default_agent
    item = await inbox.push_item(
        url=url,
        note=note,
        target_agent=target_agent,
        intent=intent,
        source="mcp",
        collection=collection,
        starred=starred,
    )
    return _json({"enqueued": True, "item": item})


@mcp.tool()
async def ingest_inbox_item(
    inbox_id: str,
    download_video: bool = True,
    extract_keyframes: bool = False,
    transcribe_audio: bool = False,
    max_frames: int = 6,
    force_redownload: bool = False,
) -> str:
    """Download a video from the cloud inbox, archive locally, and return video/transcript/keyframes.

    Tip for agents:
    - Platform subtitles (YouTube/TikTok captions) are automatically fetched at $0 when available.
    - If your runtime supports native video inspection (e.g. Antigravity), read `item.video_path` directly.
    - If your runtime only supports text + images (e.g. Codex, Claude Code, Cursor), set
      `extract_keyframes=True` and `transcribe_audio=True` (100% free local ffmpeg + faster-whisper fallback).

    Args:
        inbox_id: Inbox item ID from list_inbox.
        download_video: Download the .mp4 video locally (default True; reuses local cache unless force_redownload=True).
        extract_keyframes: Extract representative .jpg screenshots via local ffmpeg ($0).
        transcribe_audio: Run local faster-whisper speech-to-text ($0) if platform subtitles were unavailable.
        max_frames: Number of keyframes to extract when extract_keyframes=True (1-12).
        force_redownload: Bypass local disk video cache and download fresh copy.
    """
    settings, db, inbox = _runtime()
    inbox_item = await inbox.get_item(inbox_id)
    result = await _ingest_single_inbox_item(
        inbox_item,
        settings,
        db,
        inbox,
        download_video=download_video,
        extract_keyframes=extract_keyframes,
        transcribe_audio=transcribe_audio,
        max_frames=max_frames,
        force_redownload=force_redownload,
    )

    return _json(
        {
            **result,
            "next_step": (
                "Inspect item.video_path natively if your agent supports video, OR inspect "
                "item.transcript and item.keyframes (call extract_media_context if not extracted yet). "
                "Then analyze how to apply the video's tactic to the user's current project and save "
                "notes via save_item_analysis."
            ),
        }
    )


@mcp.tool()
async def ingest_next_unread(
    agent: str = "",
    platform: str = "all",
    count: int = 1,
    download_video: bool = True,
    extract_keyframes: bool = False,
    transcribe_audio: bool = False,
    max_frames: int = 6,
) -> str:
    """Pull and ingest the latest 1 to 5 unread videos from the cloud inbox in a single step.

    Args:
        agent: Target agent filter (defaults to SEND_TO_AGENT_DEFAULT_AGENT).
        platform: Optional platform filter ('all', 'instagram', 'youtube', 'tiktok', 'x', 'linkedin', 'threads', 'reddit').
        count: Number of unread items to ingest (1-5, default 1).
        download_video: Download .mp4 files locally (default True).
        extract_keyframes: Extract representative .jpg screenshots via local ffmpeg ($0).
        transcribe_audio: Run local faster-whisper fallback when subtitles are absent ($0).
        max_frames: Number of keyframes per video (1-12).
    """
    settings, db, inbox = _runtime()
    effective_agent = agent.strip().lower() or settings.default_agent
    batch_size = max(1, min(count, 5))
    pending = await inbox.list_items(
        status="unread",
        agent=effective_agent,
        platform=platform,
        limit=batch_size,
    )
    if not pending:
        return _json(
            {
                "ingested_count": 0,
                "agent_filter": effective_agent,
                "platform_filter": platform,
                "items": [],
                "message": "No unread items waiting in your cloud inbox.",
            }
        )

    ingested: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for inbox_item in pending:
        try:
            res = await _ingest_single_inbox_item(
                inbox_item,
                settings,
                db,
                inbox,
                download_video=download_video,
                extract_keyframes=extract_keyframes,
                transcribe_audio=transcribe_audio,
                max_frames=max_frames,
            )
            ingested.append(res)
        except Exception as exc:
            errors.append({"inbox_id": str(inbox_item.get("id", "")), "error": str(exc)})

    return _json(
        {
            "ingested_count": len(ingested),
            "error_count": len(errors),
            "agent_filter": effective_agent,
            "platform_filter": platform,
            "results": ingested,
            "errors": errors,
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
    force_redownload: bool = False,
) -> str:
    """Directly download and archive a video from Instagram, YouTube, TikTok, X, LinkedIn, Threads, or Reddit.

    Works even without a Cloudflare inbox configured. Automatically extracts platform subtitles ($0)
    when available and reuses cached local videos unless force_redownload=True.
    """
    settings, db, _ = _runtime()
    target_agent = agent.strip().lower() or settings.default_agent
    downloaded, transcript, keyframes, extraction_notes = await _download_and_extract(
        url,
        settings,
        download_video=download_video,
        extract_keyframes=extract_keyframes,
        transcribe_audio=transcribe_audio,
        max_frames=max_frames,
        force_redownload=force_redownload,
    )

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
        extracted_resources=extract_resources_from_text(
            downloaded.title, downloaded.caption, transcript, note
        ),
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
    force_whisper: bool = False,
) -> str:
    """Extract local keyframes (.jpg via ffmpeg) and/or speech transcript (local faster-whisper, $0).

    Use this whenever an AI agent cannot watch .mp4 video files directly (Codex, Claude Code, Cursor).
    Skips Whisper automatically if platform subtitles / transcript already exist unless force_whisper=True.
    """
    settings, db, _ = _runtime()
    item = db.get_item(item_id)
    if item is None:
        return _json({"error": f"Item not found: {item_id}"})
    video_path = str(item.get("video_path") or "")
    if not video_path:
        return _json({"error": "No local video_path stored for this item."})

    existing_transcript = str(item.get("transcript") or "")
    extracted = await asyncio.to_thread(
        run_media_extract,
        Path(video_path),
        settings.frames_dir,
        do_keyframes=extract_keyframes,
        do_transcribe=transcribe_audio,
        max_frames=max_frames,
        whisper_model=settings.whisper_model,
        existing_transcript=existing_transcript,
        force_whisper=force_whisper,
    )
    mined = (
        extract_resources_from_text(extracted.transcript)
        if extracted.transcript
        else None
    )
    updated = db.update_media_context(
        item["id"],
        transcript=extracted.transcript if transcribe_audio else None,
        keyframes=extracted.keyframes if extract_keyframes else None,
        extracted_resources=mined,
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
    mined = extract_resources_from_text(summary, key_points, project_applicability)
    updated = db.save_analysis(
        item_id,
        summary=summary,
        tags=tags,
        key_points=key_points,
        project_applicability=project_applicability,
        extracted_resources=mined,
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
                key_points=key_points[:4000],
                project_applicability=project_applicability[:4000],
                tags=tags[:500],
                extracted_resources=updated.get("extracted_resources") or {},
            )
            cloud_synced = True
        except Exception as exc:
            logger.warning("Failed to sync analysis to cloud inbox: %s", exc)

    return _json({"saved": True, "cloud_synced": cloud_synced, "item": updated})


@mcp.tool()
async def generate_skill_from_video(
    item_id: str,
    project_dir: str = "",
    skill_name: str = "",
    target_format: str = "agents",
    custom_instructions: str = "",
    overwrite: bool = False,
) -> str:
    """Generate and install a reusable AI agent skill/rule file directly from an analyzed video or article.

    Args:
        item_id: Saved item ID, inbox_id, or media_id.
        project_dir: Target project root directory (defaults to current working directory).
        skill_name: Optional kebab-case slug for the skill (auto-derived from title/summary if omitted).
        target_format: 'agents' (<project>/.agents/skills/<slug>/SKILL.md — universal Antigravity/Codex),
                       'claude' (<project>/.claude/skills/<slug>/SKILL.md), or
                       'cursor' (<project>/.cursor/rules/<slug>.mdc).
        custom_instructions: Optional extra project-specific rules to append into the generated skill.
        overwrite: Replace an existing skill file with the same name (default False).
    """
    _, db, _ = _runtime()
    item = db.get_item(item_id)
    if item is None:
        return _json({"created": False, "error": f"Item not found: {item_id}"})

    target_root = Path(project_dir).expanduser() if project_dir.strip() else Path.cwd()
    try:
        written_path, _ = await asyncio.to_thread(
            write_skill_for_project,
            item,
            project_dir=target_root,
            skill_name=skill_name,
            target_format=target_format,
            custom_instructions=custom_instructions,
            overwrite=overwrite,
        )
    except FileExistsError as exc:
        return _json({"created": False, "error": str(exc)})

    db.mark_applied_to_project(
        item["id"],
        target_root.resolve().name,
        note=f"Generated skill at {written_path.relative_to(target_root.resolve())}",
        decision="applied",
    )
    return _json(
        {
            "created": True,
            "file_path": str(written_path),
            "target_format": target_format,
            "project": target_root.resolve().name,
        }
    )


@mcp.tool()
async def toggle_saved_star(item_id: str, starred: bool = True) -> str:
    """Star or unstar a saved video/article locally and sync to the personal cloud inbox."""
    _, db, inbox = _runtime()
    updated = db.set_starred(item_id, starred)
    if updated is None:
        return _json({"updated": False, "error": f"Item not found: {item_id}"})
    cloud_synced = False
    if updated.get("inbox_id") and inbox.is_configured:
        try:
            await inbox.update_item(str(updated["inbox_id"]), starred=starred)
            cloud_synced = True
        except Exception as exc:
            logger.warning("Failed to sync star to cloud inbox: %s", exc)
    return _json({"updated": True, "cloud_synced": cloud_synced, "item": updated})


@mcp.tool()
async def set_saved_collection(item_id: str, collection: str) -> str:
    """Assign a saved video/article to a collection/project group (e.g. 'backend', 'ai-skills') and sync to cloud."""
    _, db, inbox = _runtime()
    updated = db.set_collection(item_id, collection)
    if updated is None:
        return _json({"updated": False, "error": f"Item not found: {item_id}"})
    cloud_synced = False
    if updated.get("inbox_id") and inbox.is_configured:
        try:
            await inbox.update_item(str(updated["inbox_id"]), collection=collection.strip()[:64])
            cloud_synced = True
        except Exception as exc:
            logger.warning("Failed to sync collection to cloud inbox: %s", exc)
    return _json({"updated": True, "cloud_synced": cloud_synced, "item": updated})


@mcp.tool()
async def get_video_overview(
    include_cloud: bool = True,
    status: str = "",
    platform: str = "all",
    agent: str = "all",
    starred_only: bool = False,
    collection: str = "",
    limit: int = 50,
    output_format: str = "json",
) -> str:
    """Return ALL shared videos/articles and their key highlights/summaries in a single unified view.

    Merges locally archived items with any cloud-only inbox items (deduplicated by inbox_id) so the
    user can see every item, its status, star/collection, key takeaways, and project applicability in one place.

    Args:
        include_cloud: Also include items waiting in the personal Cloudflare inbox (default True).
        status: Optional filter ('unread', 'downloaded', 'processed', 'archived', or ''/'all').
        platform: Platform filter or 'all'.
        agent: Target agent filter or 'all'.
        starred_only: If True, return only starred/favorite items.
        collection: Optional collection/project group filter.
        limit: Max items to return (1-200).
        output_format: 'json' (structured) or 'markdown' (ready-to-read single-page digest).
    """
    _, db, inbox = _runtime()
    local_entries = db.get_overview(
        limit=limit,
        status=status,
        platform=platform,
        agent=agent,
        starred_only=starred_only,
        collection=collection,
    )
    seen_inbox_ids = {
        str(e["inbox_id"]) for e in local_entries if e.get("inbox_id")
    }

    cloud_only: list[dict[str, Any]] = []
    cloud_error = ""
    if include_cloud and inbox.is_configured:
        try:
            cloud_items = await inbox.list_items(
                status=status or "all",
                agent=agent or "all",
                platform=platform,
                starred_only=starred_only,
                collection=collection,
                limit=min(limit, 100),
            )
            for ci in cloud_items:
                cid = str(ci.get("id") or "")
                if cid and cid in seen_inbox_ids:
                    continue
                raw_kp = str(ci.get("key_points") or "")
                highlights = [
                    ln.strip().lstrip("-*•").strip()
                    for ln in raw_kp.splitlines()
                    if ln.strip().lstrip("-*•").strip()
                ]
                summary = str(ci.get("summary") or "").strip()
                title = (
                    (summary.splitlines()[0] if summary else "")
                    or str(ci.get("note") or "").strip()
                    or str(ci.get("url") or "")
                )
                raw_res = ci.get("extracted_resources")
                if isinstance(raw_res, str) and raw_res.strip():
                    try:
                        parsed_res = json.loads(raw_res)
                    except Exception:
                        parsed_res = {}
                elif isinstance(raw_res, dict):
                    parsed_res = raw_res
                else:
                    parsed_res = {}
                cloud_only.append(
                    {
                        "id": cid,
                        "inbox_id": cid,
                        "source": "cloud_inbox",
                        "title": title[:140],
                        "url": ci.get("url"),
                        "platform": ci.get("platform"),
                        "target_agent": ci.get("target_agent"),
                        "intent": ci.get("intent"),
                        "status": ci.get("status"),
                        "starred": bool(ci.get("starred", False)),
                        "collection": str(ci.get("collection") or ""),
                        "uploader": ci.get("uploader") or "",
                        "summary": summary,
                        "highlights": highlights[:8],
                        "project_applicability": str(ci.get("project_applicability") or "").strip(),
                        "extracted_resources": parsed_res,
                        "tags": ci.get("tags") or "",
                        "applied_projects": [],
                        "updated_at": ci.get("updated_at") or ci.get("created_at"),
                    }
                )
        except Exception as exc:
            cloud_error = str(exc)

    combined = sorted(
        [*cloud_only, *local_entries],
        key=lambda x: (1 if x.get("starred") else 0, str(x.get("updated_at") or "")),
        reverse=True,
    )[: max(1, min(limit, 200))]

    if output_format.strip().lower() == "markdown":
        lines = [
            f"# Tüm Videolar & Önemli Özetler ({len(combined)} kayıt)",
            "",
        ]
        for idx, entry in enumerate(combined, start=1):
            star_prefix = "★ " if entry.get("starred") else ""
            col_suffix = f" • `#{entry['collection']}`" if entry.get("collection") else ""
            lines.append(
                f"## {idx}. {star_prefix}[{entry['platform']}] {entry['title']} (`{entry['status']}` • `@{entry['target_agent']}`{col_suffix})"
            )
            lines.append(f"- **Link:** {entry['url']}")
            if entry.get("tags"):
                lines.append(f"- **Etiketler:** {entry['tags']}")
            if entry.get("summary"):
                lines.append(f"- **Özet:** {entry['summary']}")
            if entry.get("highlights"):
                lines.append("- **Önemli Kısımlar:**")
                for h in entry["highlights"]:
                    lines.append(f"  - {h}")
            if entry.get("project_applicability"):
                lines.append(f"- **Projeye Uyarlama:** {entry['project_applicability']}")
            lines.append("")
        return "\n".join(lines).strip() + "\n"

    payload: dict[str, Any] = {
        "total_count": len(combined),
        "local_count": len(local_entries),
        "cloud_only_count": len(cloud_only),
        "items": combined,
    }
    if cloud_error:
        payload["cloud_error"] = cloud_error
    return _json(payload)


@mcp.tool()
async def check_project_matches(
    project_dir: str = "",
    include_unread_inbox: bool = True,
    limit: int = 5,
) -> str:
    """Proactively match saved & newly shared videos against the active project's stack.

    Use this during development sessions so the agent can automatically discover a relevant skill,
    library, or workflow from the user's shared videos and proactively ask whether to install/apply
    it — saving the user from having to manually prompt about every shared video.

    Args:
        project_dir: Path to the active project workspace (defaults to current working directory).
        include_unread_inbox: Also check for uninspected unread videos in the cloud inbox (default True).
        limit: Max matched recommendations to return (1-20, default 5).
    """
    settings, db, inbox = _runtime()
    target_dir = Path(project_dir).expanduser() if project_dir.strip() else Path.cwd()
    profile = await asyncio.to_thread(inspect_project_profile, target_dir)
    saved_items = db.list_items(limit=200)
    matches = match_items_to_project(profile, saved_items, limit=limit)

    unread_items: list[dict[str, Any]] = []
    cloud_error = ""
    if include_unread_inbox and inbox.is_configured:
        try:
            unread_items = await inbox.list_items(
                status="unread",
                agent=settings.default_agent,
                limit=10,
            )
        except Exception as exc:
            cloud_error = str(exc)

    result: dict[str, Any] = {
        "project": {
            "name": profile.name,
            "root_dir": profile.root_dir,
            "languages": list(profile.languages),
            "frameworks": list(profile.frameworks),
            "has_agent_skills": profile.has_agent_skills,
        },
        "matched_count": len(matches),
        "matches": matches,
        "unread_inbox_count": len(unread_items),
        "unread_inbox_items": unread_items,
        "proactive_guidance": (
            "If unread_inbox_count > 0, you may ingest & inspect them first to see if they match "
            "this project. If matches is non-empty, proactively present the top recommendation using "
            "suggested_question_tr / suggested_question_en and ask the user whether to install/apply it. "
            "Once applied or declined, call mark_applied_to_project so it is not suggested again here."
        ),
    }
    if cloud_error:
        result["cloud_error"] = cloud_error
    return _json(result)


@mcp.tool()
async def mark_applied_to_project(
    item_id: str,
    project_name: str,
    note: str = "",
    decision: str = "applied",
) -> str:
    """Record that a video tactic/skill was applied (or skipped) for a specific project so it won't be re-suggested.

    Args:
        item_id: Local item ID, inbox_id, or media_id.
        project_name: Name of the project (e.g. repository folder name).
        note: Short note on what was installed/applied or why it was skipped.
        decision: 'applied' (default) or 'skipped'.
    """
    _, db, _ = _runtime()
    updated = db.mark_applied_to_project(
        item_id,
        project_name,
        note=note,
        decision=decision,
    )
    if updated is None:
        return _json({"updated": False, "error": f"Item not found: {item_id}"})
    return _json({"updated": True, "item": updated})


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
    starred_only: bool = False,
    collection: str = "",
) -> str:
    """List locally archived videos, GitHub repos, articles, and analyses."""
    _, db, _ = _runtime()
    results = db.list_items(
        limit=limit,
        status=status,
        platform=platform,
        agent=agent,
        tag=tag,
        starred_only=starred_only,
        collection=collection,
    )
    return _json({"count": len(results), "results": results})


@mcp.tool()
async def get_knowledge_stats(include_cloud: bool = False) -> str:
    """Return local knowledge base statistics (platforms, agents, top tags, disk usage) and optional cloud inbox counts."""
    settings, db, inbox = _runtime()
    local_stats = db.get_stats(
        videos_dir=settings.videos_dir,
        frames_dir=settings.frames_dir,
    )
    payload: dict[str, Any] = {"local": local_stats}
    if include_cloud and inbox.is_configured:
        try:
            payload["cloud"] = await inbox.get_stats()
        except Exception as exc:
            payload["cloud_error"] = str(exc)
    return _json(payload)


@mcp.tool()
async def cleanup_media_files(
    older_than_days: int = 30,
    only_processed: bool = True,
    dry_run: bool = True,
) -> str:
    """Free local disk space by deleting old .mp4/.jpg files while preserving all SQLite notes, transcripts, and tags.

    Args:
        older_than_days: Only clean items older than this many days (default 30; 0 = all matching items).
        only_processed: When True (default), only cleans 'processed'/'archived' items so unread/downloaded videos stay intact.
        dry_run: When True (default), previews files and MB to be freed without deleting anything. Pass dry_run=False to execute.
    """
    _, db, _ = _runtime()
    result = db.cleanup_media_files(
        older_than_days=older_than_days,
        only_processed=only_processed,
        dry_run=dry_run,
    )
    return _json(result)


@mcp.tool()
async def purge_all_videos(
    delete_records: bool = False,
    include_cloud: bool = False,
    dry_run: bool = True,
) -> str:
    """Clear ALL downloaded videos, keyframes, and cache files to reclaim disk space (optionally resetting records & cloud inbox).

    Always call with dry_run=True first to preview how many files and MB will be freed, confirm with the user,
    then call with dry_run=False to execute.

    Args:
        delete_records: When False (default), keeps SQLite summaries/notes while deleting all .mp4/.jpg media files.
                        When True, also deletes all local SQLite records and runs VACUUM.
        include_cloud: When True (and dry_run=False), also clears all items from the personal Cloudflare inbox.
        dry_run: When True (default), previews without deleting anything. Pass dry_run=False to execute.
    """
    settings, db, inbox = _runtime()
    local_res = db.purge_all_media(
        videos_dir=settings.videos_dir,
        frames_dir=settings.frames_dir,
        delete_records=delete_records,
        dry_run=dry_run,
    )
    payload: dict[str, Any] = {"local": local_res}
    if include_cloud and inbox.is_configured:
        if dry_run:
            try:
                cloud_stats = await inbox.get_stats()
                payload["cloud_preview"] = {"would_delete_count": cloud_stats.get("total", 0)}
            except Exception as exc:
                payload["cloud_error"] = str(exc)
        else:
            try:
                deleted_cloud = await inbox.clear_items()
                payload["cloud_cleared"] = {"deleted_count": deleted_cloud}
            except Exception as exc:
                payload["cloud_error"] = str(exc)
    return _json(payload)


@mcp.tool()
async def delete_saved_item(
    item_id: str,
    delete_files: bool = False,
) -> str:
    """Delete a saved item from the local SQLite knowledge base (and optionally remove its local video/keyframe files)."""
    _, db, _ = _runtime()
    res = db.delete_item(item_id, delete_files=delete_files)
    if res is None:
        return _json({"deleted": False, "error": f"Item not found: {item_id}"})
    return _json(res)


@mcp.tool()
async def export_knowledge_markdown(
    output_path: str = "",
    platform: str = "all",
    agent: str = "all",
    status: str = "",
    tag: str = "",
    include_transcript: bool = False,
    overwrite: bool = False,
    limit: int = 200,
) -> str:
    """Export saved video analyses to a clean Obsidian/Notion-compatible Markdown digest.

    Args:
        output_path: Optional destination .md/.markdown file path inside the data dir or workspace. If omitted, returns the Markdown text directly.
        platform: Filter by platform or 'all'.
        agent: Filter by target agent or 'all'.
        status: Optional status filter ('downloaded', 'processed', 'archived').
        tag: Optional tag substring filter.
        include_transcript: Include collapsible transcript blocks (default False).
        overwrite: Allow overwriting an existing file (default False).
        limit: Max items to include (1-500).
    """
    settings, db, _ = _runtime()
    markdown = db.export_markdown(
        platform=platform,
        agent=agent,
        status=status,
        tag=tag,
        limit=limit,
        include_transcript=include_transcript,
    )
    if output_path.strip():
        target = Path(output_path).expanduser().resolve()
        if target.suffix.lower() not in {".md", ".markdown"}:
            return _json(
                {
                    "exported": False,
                    "error": "output_path must end with .md or .markdown.",
                }
            )
        allowed_roots = (settings.data_dir.resolve(), Path.cwd().resolve())
        if not any(target.is_relative_to(root) for root in allowed_roots):
            return _json(
                {
                    "exported": False,
                    "error": "output_path must be inside your active workspace or ~/.send-to-agent.",
                }
            )
        if target.exists() and not overwrite:
            return _json(
                {
                    "exported": False,
                    "error": f"File already exists: {target}. Pass overwrite=True to replace it.",
                }
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(markdown, encoding="utf-8")
        return _json(
            {
                "exported": True,
                "file_path": str(target),
                "bytes": len(markdown.encode("utf-8")),
            }
        )
    return markdown


@mcp.tool()
async def export_android_shortcut(
    output_path: str = "",
    language: str = "tr",
    mode: str = "picker",
    agents: str = "all,antigravity,codex,claude,cursor",
) -> str:
    """Generate a ready-to-import Android HTTP Shortcuts JSON file inside ~/.send-to-agent (0600 permissions).

    Args:
        output_path: Optional filename inside ~/.send-to-agent (path traversal outside data_dir is blocked).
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
    data_root = settings.data_dir.expanduser().resolve()
    if output_path.strip():
        cand = Path(output_path).expanduser()
        target = (cand if cand.is_absolute() else (data_root / cand)).resolve()
        if not target.is_relative_to(data_root) or target.suffix.lower() != ".json":
            return _json(
                {
                    "exported": False,
                    "error": f"For secret safety, Android shortcut JSON must stay inside {data_root} and end with .json.",
                }
            )
    else:
        target = (data_root / default_name).resolve()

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
