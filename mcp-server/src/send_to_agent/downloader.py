"""Multi-platform video & metadata downloader powered by yt-dlp."""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import yt_dlp

from send_to_agent.content_extract import (
    extract_resources_from_text,
    fetch_web_article_content,
)
from send_to_agent.platforms import extract_media_url

logger = logging.getLogger("send_to_agent.downloader")

_TIMESTAMP_LINE_RE = re.compile(
    r"^(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,]\d{3}\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,]\d{3}"
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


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
    subtitle_transcript: str = ""
    subtitle_note: str = ""
    cached: bool = False
    extracted_resources: dict[str, list[str]] = field(default_factory=dict)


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


def parse_vtt_or_srt(raw_text: str) -> str:
    """Parse WebVTT or SRT captions into clean, deduplicated '[MM:SS] text' lines."""
    if not raw_text or not raw_text.strip():
        return ""

    entries: list[tuple[str, str]] = []
    current_ts = ""
    current_lines: list[str] = []
    in_note = False

    def flush() -> None:
        nonlocal current_ts, current_lines
        if not current_lines:
            return
        cleaned = " ".join(current_lines).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        if cleaned:
            entries.append((current_ts or "00:00", cleaned))
        current_lines = []

    for raw_line in raw_text.replace("\r\n", "\n").splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            in_note = False
            continue
        if in_note:
            continue
        upper = line.upper()
        if upper.startswith("WEBVTT") or upper.startswith("KIND:") or upper.startswith("LANGUAGE:"):
            continue
        if upper.startswith("NOTE") or upper.startswith("STYLE"):
            in_note = True
            continue
        if line.isdigit() and not current_lines:
            continue

        ts_match = _TIMESTAMP_LINE_RE.match(line)
        if ts_match:
            flush()
            hours = int(ts_match.group(1) or 0)
            minutes = int(ts_match.group(2)) + hours * 60
            seconds = int(ts_match.group(3))
            current_ts = f"{minutes:02d}:{seconds:02d}"
            continue

        text = _HTML_TAG_RE.sub("", line)
        text = html.unescape(text).strip()
        if text:
            current_lines.append(text)

    flush()

    # Deduplicate rolling auto-caption overlaps (e.g. YouTube progressive cues)
    deduped: list[str] = []
    prev_text = ""
    for ts, text in entries:
        if text == prev_text:
            continue
        if prev_text and text.startswith(prev_text):
            delta = text[len(prev_text) :].strip()
            if not delta:
                continue
            prev_text = text
            deduped.append(f"[{ts}] {delta}")
            continue
        if prev_text and prev_text.endswith(text):
            continue
        prev_text = text
        deduped.append(f"[{ts}] {text}")

    return "\n".join(deduped).strip()


def _pick_subtitle_track(
    tracks: dict[str, Any],
    preferred_langs: tuple[str, ...],
) -> tuple[str, str] | None:
    if not isinstance(tracks, dict) or not tracks:
        return None

    lang_keys = list(tracks.keys())
    ordered_candidates: list[str] = []
    seen: set[str] = set()

    for pref in preferred_langs:
        pref_l = pref.lower()
        for key in lang_keys:
            key_l = key.lower()
            if key not in seen and (key_l == pref_l or key_l.startswith(f"{pref_l}-")):
                ordered_candidates.append(key)
                seen.add(key)

    for key in lang_keys:
        if key not in seen and key.lower() != "live_chat":
            ordered_candidates.append(key)
            seen.add(key)

    for lang_key in ordered_candidates:
        variants = tracks.get(lang_key)
        if not isinstance(variants, list):
            continue
        for ext_pref in ("vtt", "srt"):
            for item in variants:
                if (
                    isinstance(item, dict)
                    and str(item.get("ext", "")).lower() == ext_pref
                    and isinstance(item.get("url"), str)
                    and item["url"].startswith(("http://", "https://"))
                ):
                    return lang_key, str(item["url"])
    return None


def fetch_subtitle_transcript(
    info: dict[str, Any],
    *,
    preferred_langs: tuple[str, ...] = ("tr", "en"),
    timeout: float = 8.0,
) -> tuple[str, str]:
    """Fetch existing manual or automatic platform subtitles ($0, instant, zero CPU)."""
    video_lang = str(info.get("language") or "").strip().lower()
    langs = list(preferred_langs)
    if video_lang and video_lang not in langs:
        langs.insert(0, video_lang)
    lang_tuple = tuple(langs)

    sources = (
        ("manual", info.get("subtitles")),
        ("auto", info.get("automatic_captions")),
    )
    for kind, tracks in sources:
        picked = _pick_subtitle_track(tracks if isinstance(tracks, dict) else {}, lang_tuple)
        if not picked:
            continue
        lang_key, sub_url = picked
        try:
            from send_to_agent.content_extract import safe_http_get_text

            _, _, raw_sub = safe_http_get_text(
                sub_url,
                timeout=timeout,
                max_bytes=1024 * 1024,
            )
            parsed = parse_vtt_or_srt(raw_sub)
            if parsed:
                return (
                    parsed,
                    f"Extracted {kind} platform subtitles (lang={lang_key}, $0, instant).",
                )
        except Exception as exc:
            logger.debug("Subtitle fetch skipped (%s/%s): %s", kind, lang_key, exc)

    return "", "No platform subtitles available."


def _build_format_selector(max_height: int) -> str:
    if max_height > 0:
        return (
            f"best[height<={max_height}][ext=mp4]/"
            f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/"
            f"best[height<={max_height}]/best[ext=mp4]/best"
        )
    return "best[ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best"


def download_media(
    raw_input: str,
    videos_dir: Path,
    *,
    download_video: bool = True,
    cookies_from_browser: str = "",
    cookies_file: str = "",
    max_height: int = 720,
    force_redownload: bool = False,
    extract_subtitles: bool = True,
    subtitle_langs: tuple[str, ...] = ("tr", "en"),
) -> DownloadedMedia:
    """Fetch metadata, optional subtitles, and optionally download .mp4 video locally."""
    from send_to_agent.content_extract import validate_public_http_url

    parsed = extract_media_url(raw_input)
    validate_public_http_url(parsed.canonical_url)
    videos_dir.mkdir(parents=True, exist_ok=True)

    # Non-video sources (GitHub repositories & direct web articles) use lightweight text reader
    if parsed.platform in ("github", "article"):
        article = fetch_web_article_content(
            parsed.canonical_url,
            platform=parsed.platform,
            media_id=parsed.media_id,
        )
        resources = extract_resources_from_text(
            article.canonical_url,
            article.title,
            article.description,
            article.text_content,
        )
        return DownloadedMedia(
            canonical_url=article.canonical_url,
            platform=article.platform,
            media_id=article.media_id,
            file_stem=parsed.file_stem,
            uploader=article.uploader,
            uploader_id=article.uploader,
            title=article.title,
            caption=article.description[:4000],
            duration_sec=None,
            upload_date="",
            view_count=None,
            like_count=None,
            video_path="",
            thumbnail_path="",
            subtitle_transcript=article.text_content,
            subtitle_note=f"Fetched {article.platform} text/README content ($0, instant).",
            cached=False,
            extracted_resources=resources,
        )

    existing_video = (
        _find_downloaded_file(videos_dir, parsed.file_stem, ("mp4", "mkv", "webm", "mov"))
        if download_video and not force_redownload
        else ""
    )
    existing_thumb = (
        _find_downloaded_file(videos_dir, parsed.file_stem, ("jpg", "jpeg", "png", "webp"))
        if download_video and not force_redownload
        else ""
    )
    used_cache = bool(existing_video)
    should_download_binary = download_video and not used_cache

    outtmpl = str(videos_dir / f"{parsed.file_stem}.%(ext)s")
    ydl_opts: dict[str, Any] = {
        "outtmpl": outtmpl,
        "format": _build_format_selector(max_height),
        "merge_output_format": "mp4",
        "writethumbnail": should_download_binary,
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

    info: dict[str, Any] | None = None
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            extracted = ydl.extract_info(parsed.canonical_url, download=should_download_binary)
            if isinstance(extracted, dict):
                info = extracted
    except yt_dlp.utils.DownloadError as exc:
        if used_cache:
            logger.warning(
                "Metadata refresh failed for cached video %s; using local file: %s",
                parsed.canonical_url,
                exc,
            )
            return DownloadedMedia(
                canonical_url=parsed.canonical_url,
                platform=parsed.platform,
                media_id=parsed.media_id,
                file_stem=parsed.file_stem,
                uploader="",
                uploader_id="",
                title="",
                caption="",
                duration_sec=None,
                upload_date="",
                view_count=None,
                like_count=None,
                video_path=existing_video,
                thumbnail_path=existing_thumb,
                subtitle_transcript="",
                subtitle_note="Used cached local video (metadata refresh skipped).",
                cached=True,
                extracted_resources={},
            )
        err_text = str(exc)
        err_low = err_text.lower()
        # Text-only Reddit/X/article posts where yt-dlp finds no video fall back to article reader
        if any(
            marker in err_low
            for marker in ("unsupported url", "no video", "there is no video", "no media")
        ):
            try:
                article = fetch_web_article_content(
                    parsed.canonical_url,
                    platform=parsed.platform,
                    media_id=parsed.media_id,
                )
                resources = extract_resources_from_text(
                    article.canonical_url,
                    article.title,
                    article.description,
                    article.text_content,
                )
                return DownloadedMedia(
                    canonical_url=article.canonical_url,
                    platform=article.platform,
                    media_id=article.media_id,
                    file_stem=parsed.file_stem,
                    uploader=article.uploader,
                    uploader_id=article.uploader,
                    title=article.title,
                    caption=article.description[:4000],
                    duration_sec=None,
                    upload_date="",
                    view_count=None,
                    like_count=None,
                    video_path="",
                    thumbnail_path="",
                    subtitle_transcript=article.text_content,
                    subtitle_note=f"No video found; fetched text content via web reader ($0).",
                    cached=False,
                    extracted_resources=resources,
                )
            except Exception as fallback_exc:
                logger.debug("Text fallback failed for %s: %s", parsed.canonical_url, fallback_exc)

        hint = ""
        if any(k in err_low for k in ("login", "cookie", "rate-limit", "401", "403")):
            hint = (
                " Tip: This post may require login cookies. Set "
                "SEND_TO_AGENT_COOKIES_FROM_BROWSER=chrome (or firefox/edge) "
                "or SEND_TO_AGENT_COOKIES_FILE in your .env file."
            )
        raise RuntimeError(
            f"Download failed for {parsed.platform} ({parsed.canonical_url}): {err_text}{hint}"
        ) from exc

    if info is None:
        raise RuntimeError(f"yt-dlp returned invalid metadata for {parsed.canonical_url}")

    video_path = existing_video
    if should_download_binary:
        requested = info.get("requested_downloads")
        if isinstance(requested, list) and requested:
            filepath = requested[0].get("filepath")
            if filepath and Path(filepath).is_file():
                video_path = str(Path(filepath).resolve())
        if not video_path:
            video_path = _find_downloaded_file(
                videos_dir, parsed.file_stem, ("mp4", "mkv", "webm", "mov")
            )

    thumbnail_path = existing_thumb
    if download_video and not thumbnail_path:
        thumbnail_path = _find_downloaded_file(
            videos_dir, parsed.file_stem, ("jpg", "jpeg", "png", "webp")
        )

    subtitle_transcript = ""
    subtitle_note = ""
    if extract_subtitles:
        subtitle_transcript, subtitle_note = fetch_subtitle_transcript(
            info, preferred_langs=subtitle_langs
        )

    title_str = str(info.get("title") or "")
    caption_str = str(info.get("description") or "")
    resources = extract_resources_from_text(title_str, caption_str, subtitle_transcript)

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
        title=title_str,
        caption=caption_str,
        duration_sec=duration_sec,
        upload_date=str(info.get("upload_date") or ""),
        view_count=int(view_count) if isinstance(view_count, int) else None,
        like_count=int(like_count) if isinstance(like_count, int) else None,
        video_path=video_path,
        thumbnail_path=thumbnail_path,
        subtitle_transcript=subtitle_transcript,
        subtitle_note=subtitle_note,
        cached=used_cache,
        extracted_resources=resources,
    )
