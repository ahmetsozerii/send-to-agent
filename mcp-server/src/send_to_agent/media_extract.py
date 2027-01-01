"""Zero-cost local media extraction (ffmpeg keyframes + optional faster-whisper transcript).

Enables AI coding agents that cannot natively read .mp4 video files (such as Codex,
Claude Code, and Cursor) to understand both spoken narration and on-screen visuals
with $0 API cost.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger("send_to_agent.media_extract")

_WHISPER_CACHE: dict[tuple[str, str, str], Any] = {}
_WHISPER_LOCK = threading.Lock()


@dataclass(frozen=True)
class MediaExtractionResult:
    keyframes: list[str]
    transcript: str
    keyframe_note: str
    transcript_note: str


def _get_whisper_model(model_size: str, device: str = "cpu", compute_type: str = "int8") -> Any:
    key = (model_size, device, compute_type)
    with _WHISPER_LOCK:
        cached = _WHISPER_CACHE.get(key)
        if cached is not None:
            return cached
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]

        model = WhisperModel(model_size, device=device, compute_type=compute_type)
        _WHISPER_CACHE[key] = model
        return model


def _probe_duration(video_path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        raw = proc.stdout.strip()
        return float(raw) if raw else None
    except Exception:
        return None


def extract_keyframes(
    video_path: Path,
    frames_root: Path,
    *,
    max_frames: int = 6,
) -> tuple[list[str], str]:
    """Extract evenly spaced representative JPG keyframes using local ffmpeg ($0)."""
    if not video_path.is_file():
        return [], f"Video file not found: {video_path}"

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return (
            [],
            "ffmpeg not found on PATH. Install ffmpeg (free) to enable keyframe extraction.",
        )

    max_frames = max(1, min(max_frames, 12))
    out_dir = frames_root / video_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("frame_*.jpg"):
        old.unlink(missing_ok=True)

    duration = _probe_duration(video_path)
    if duration and duration > 0.5:
        fps_expr = f"fps={max_frames / duration:.4f}"
    else:
        fps_expr = "fps=0.5"

    out_pattern = str(out_dir / "frame_%02d.jpg")
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video_path),
        "-vf",
        f"{fps_expr},scale='min(960,iw)':-2",
        "-frames:v",
        str(max_frames),
        "-q:v",
        "3",
        out_pattern,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0:
        return [], f"ffmpeg failed: {proc.stderr.strip()}"

    frames = [str(p.resolve()) for p in sorted(out_dir.glob("frame_*.jpg"))]
    return frames, f"Extracted {len(frames)} keyframes via local ffmpeg ($0)."


def transcribe_audio_local(
    video_path: Path,
    *,
    model_size: str = "small",
) -> tuple[str, str]:
    """Transcribe speech locally using open-source faster-whisper ($0, offline, cached model)."""
    if not video_path.is_file():
        return "", f"Video file not found: {video_path}"

    try:
        model = _get_whisper_model(model_size)
    except ImportError:
        return (
            "",
            "Local transcription extra is not installed. Run `uv sync --extra transcribe` "
            "(or `pip install faster-whisper`) for free 100% offline audio transcripts ($0).",
        )
    except Exception as exc:
        logger.warning("Local whisper model init failed: %s", exc)
        return "", f"Local transcription error: {exc}"

    try:
        segments, info = model.transcribe(str(video_path), vad_filter=True)
        lines: list[str] = []
        for seg in segments:
            text = seg.text.strip()
            if text:
                mm = int(seg.start // 60)
                ss = int(seg.start % 60)
                lines.append(f"[{mm:02d}:{ss:02d}] {text}")
        transcript = "\n".join(lines).strip()
        lang = getattr(info, "language", "unknown")
        return transcript, f"Transcribed locally with faster-whisper ({model_size}, lang={lang}, $0)."
    except Exception as exc:
        logger.warning("Local whisper transcription failed: %s", exc)
        return "", f"Local transcription error: {exc}"


def extract_media_context(
    video_path: Path,
    frames_root: Path,
    *,
    do_keyframes: bool = True,
    do_transcribe: bool = True,
    max_frames: int = 6,
    whisper_model: str = "small",
    existing_transcript: str = "",
    force_whisper: bool = False,
) -> MediaExtractionResult:
    """Run local keyframe extraction and/or local Whisper audio transcription (parallelized)."""
    keyframes: list[str] = []
    kf_note = "Skipped keyframes."
    transcript = existing_transcript.strip()
    tr_note = "Skipped audio transcription."

    need_whisper = do_transcribe and (force_whisper or not transcript)
    if do_transcribe and transcript and not force_whisper:
        tr_note = "Reused existing platform subtitles / transcript ($0, instant)."

    if do_keyframes and need_whisper:
        with ThreadPoolExecutor(max_workers=2) as pool:
            kf_future = pool.submit(
                extract_keyframes, video_path, frames_root, max_frames=max_frames
            )
            tr_future = pool.submit(
                transcribe_audio_local, video_path, model_size=whisper_model
            )
            keyframes, kf_note = kf_future.result()
            transcript, tr_note = tr_future.result()
    else:
        if do_keyframes:
            keyframes, kf_note = extract_keyframes(
                video_path, frames_root, max_frames=max_frames
            )
        if need_whisper:
            transcript, tr_note = transcribe_audio_local(
                video_path, model_size=whisper_model
            )

    return MediaExtractionResult(
        keyframes=keyframes,
        transcript=transcript,
        keyframe_note=kf_note,
        transcript_note=tr_note,
    )
