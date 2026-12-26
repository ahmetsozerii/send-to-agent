"""Multi-platform video & metadata downloader powered by yt-dlp."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yt_dlp

from send_to_agent.platforms import extract_media_url

logger = logging.getLogger("send_to_agent.downloader")


@dataclass(frozen=True)
class DownloadedMedia:
    canonical_url: str
    platform: str
    media_id: str
    file_stem: str
    uploader: str
    uploader_id: str
    title: str
    caption: str
    duration_sec: float | None
    upload_date: str
    view_count: int | None
    like_count: int | None
    video_path: str
    thumbnail_path: str


class _StderrYtDlpLogger:
    """Keep stdout 100% clean for stdio MCP JSON-RPC traffic."""

    def debug(self, msg: str) -> None:
        if msg and not msg.startswith("[debug]"):
            logger.debug("yt-dlp: %s", msg)

    def info(self, msg: str) -> None:
        logger.info("yt-dlp: %s", msg)

    def warning(self, msg: str) -> None:
        logger.warning("yt-dlp: %s", msg)

    def error(self, msg: str) -> None:
        logger.error("yt-dlp: %s", msg)


def _find_downloaded_file(
    videos_dir: Path, stem: str, extensions: tuple[str, ...]
) -> str:
    for ext in extensions:
        direct = videos_dir / f"{stem}.{ext}"
        if direct.is_file():
            return str(direct.resolve())
    for path in sorted(videos_dir.glob(f"{stem}.*")):
        if path.suffix.lstrip(".").lower() in extensions and path.is_file():
            return str(path.resolve())
    return ""


def download_media(
    raw_input: str,
    videos_dir: Path,
    *,
    download_video: bool = True,
    cookies_from_browser: str = "",
    cookies_file: str = "",
) -> DownloadedMedia:
    """Fetch metadata and optionally download .mp4 video locally from any supported platform."""
    parsed = extract_media_url(raw_input)
    videos_dir.mkdir(parents=True, exist_ok=True)

    outtmpl = str(videos_dir / f"{parsed.file_stem}.%(ext)s")
    ydl_opts: dict[str, Any] = {
        "outtmpl": outtmpl,
        "format": "best[ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
        "merge_output_format": "mp4",
        "writethumbnail": download_video,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "logger": _StderrYtDlpLogger(),
        "retries": 2,
    }

    if cookies_file:
        ydl_opts["cookiefile"] = cookies_file
    elif cookies_from_browser:
        ydl_opts["cookiesfrombrowser"] = (cookies_from_browser,)

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(parsed.canonical_url, download=download_video)
    except yt_dlp.utils.DownloadError as exc:
        err_text = str(exc)
        hint = ""
        if any(k in err_text.lower() for k in ("login", "cookie", "rate-limit", "401", "403")):
            hint = (
                " Tip: This post may require login cookies. Set "
                "SEND_TO_AGENT_COOKIES_FROM_BROWSER=chrome (or firefox/edge) "
                "or SEND_TO_AGENT_COOKIES_FILE in your .env file."
            )
        raise RuntimeError(
            f"Download failed for {parsed.platform} ({parsed.canonical_url}): {err_text}{hint}"
        ) from exc

    if not isinstance(info, dict):
        raise RuntimeError(f"yt-dlp returned invalid metadata for {parsed.canonical_url}")

    video_path = ""
    if download_video:
        requested = info.get("requested_downloads")
        if isinstance(requested, list) and requested:
            filepath = requested[0].get("filepath")
            if filepath and Path(filepath).is_file():
                video_path = str(Path(filepath).resolve())
        if not video_path:
            video_path = _find_downloaded_file(
                videos_dir, parsed.file_stem, ("mp4", "mkv", "webm", "mov")
            )

    thumbnail_path = (
        _find_downloaded_file(
            videos_dir, parsed.file_stem, ("jpg", "jpeg", "png", "webp")
        )
        if download_video
        else ""
    )

    duration = info.get("duration")
    duration_sec = float(duration) if isinstance(duration, (int, float)) else None
    view_count = info.get("view_count")
    like_count = info.get("like_count")

    return DownloadedMedia(
        canonical_url=parsed.canonical_url,
        platform=parsed.platform,
        media_id=parsed.media_id,
        file_stem=parsed.file_stem,
        uploader=str(info.get("uploader") or info.get("channel") or ""),
        uploader_id=str(info.get("uploader_id") or info.get("channel_id") or ""),
        title=str(info.get("title") or ""),
        caption=str(info.get("description") or ""),
        duration_sec=duration_sec,
        upload_date=str(info.get("upload_date") or ""),
        view_count=int(view_count) if isinstance(view_count, int) else None,
        like_count=int(like_count) if isinstance(like_count, int) else None,
        video_path=video_path,
        thumbnail_path=thumbnail_path,
    )
