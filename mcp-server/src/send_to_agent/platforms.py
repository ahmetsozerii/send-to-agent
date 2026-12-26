"""Multi-platform social video URL extraction and canonicalization."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

INSTAGRAM_RE = re.compile(
    r"https?://(?:www\.|m\.)?(?:instagram\.com|instagr\.am)/(?:(?:[\w.-]+/)?(?:reel|reels|p|tv)/([A-Za-z0-9_-]+))/?[^\s]*",
    re.IGNORECASE,
)
YOUTUBE_SHORTS_RE = re.compile(
    r"https?://(?:www\.|m\.)?youtube\.com/shorts/([A-Za-z0-9_-]{6,20})[^\s]*",
    re.IGNORECASE,
)
YOUTUBE_WATCH_RE = re.compile(
    r"https?://(?:www\.|m\.)?youtube\.com/watch\?[^\s]*\bv=([A-Za-z0-9_-]{6,20})[^\s]*",
    re.IGNORECASE,
)
YOUTU_BE_RE = re.compile(
    r"https?://(?:www\.)?youtu\.be/([A-Za-z0-9_-]{6,20})[^\s]*",
    re.IGNORECASE,
)
TIKTOK_FULL_RE = re.compile(
    r"https?://(?:www\.|m\.)?tiktok\.com/(?:@[\w.-]+/(?:video|photo)/|v/)(\d+)[^\s]*",
    re.IGNORECASE,
)
TIKTOK_SHORT_RE = re.compile(
    r"https?://(?:vm|vt)\.tiktok\.com/([A-Za-z0-9_-]+)/?[^\s]*",
    re.IGNORECASE,
)
X_STATUS_RE = re.compile(
    r"https?://(?:www\.|mobile\.)?(?:x\.com|twitter\.com)/([A-Za-z0-9_]{1,30})/status/(\d+)[^\s]*",
    re.IGNORECASE,
)
LINKEDIN_RE = re.compile(
    r"https?://(?:www\.|m\.)?linkedin\.com/(?:posts/([^\s/?#]+)|feed/update/(urn:li:[^\s/?#]+))[^\s]*",
    re.IGNORECASE,
)
GENERIC_HTTP_RE = re.compile(r"https?://[^\s<>\"{}|\\^`\[\]]+", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedMediaUrl:
    canonical_url: str
    platform: str
    media_id: str
    remaining_text: str

    @property
    def file_stem(self) -> str:
        safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", self.media_id)[:64]
        return f"{self.platform}_{safe_id}"


def extract_media_url(text: str) -> ParsedMediaUrl:
    """Extract and canonicalize a video/post URL from raw share text."""
    trimmed = text.strip()

    if m := INSTAGRAM_RE.search(trimmed):
        matched = m.group(0)
        code = m.group(1)
        lower = matched.lower()
        kind = "p" if "/p/" in lower else "tv" if "/tv/" in lower else "reel"
        return ParsedMediaUrl(
            canonical_url=f"https://www.instagram.com/{kind}/{code}/",
            platform="instagram",
            media_id=code,
            remaining_text=trimmed.replace(matched, "").strip(),
        )

    if m := YOUTUBE_SHORTS_RE.search(trimmed):
        return ParsedMediaUrl(
            canonical_url=f"https://www.youtube.com/shorts/{m.group(1)}",
            platform="youtube",
            media_id=m.group(1),
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := YOUTUBE_WATCH_RE.search(trimmed):
        return ParsedMediaUrl(
            canonical_url=f"https://www.youtube.com/watch?v={m.group(1)}",
            platform="youtube",
            media_id=m.group(1),
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := YOUTU_BE_RE.search(trimmed):
        return ParsedMediaUrl(
            canonical_url=f"https://www.youtube.com/watch?v={m.group(1)}",
            platform="youtube",
            media_id=m.group(1),
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := TIKTOK_FULL_RE.search(trimmed):
        clean = m.group(0).split("?")[0]
        return ParsedMediaUrl(
            canonical_url=clean,
            platform="tiktok",
            media_id=m.group(1),
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := TIKTOK_SHORT_RE.search(trimmed):
        clean = m.group(0).split("?")[0]
        return ParsedMediaUrl(
            canonical_url=clean,
            platform="tiktok",
            media_id=m.group(1),
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := X_STATUS_RE.search(trimmed):
        return ParsedMediaUrl(
            canonical_url=f"https://x.com/{m.group(1)}/status/{m.group(2)}",
            platform="x",
            media_id=m.group(2),
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := LINKEDIN_RE.search(trimmed):
        clean = m.group(0).split("?")[0]
        raw_id = m.group(1) or m.group(2) or hashlib.sha256(clean.encode()).hexdigest()[:12]
        return ParsedMediaUrl(
            canonical_url=clean,
            platform="linkedin",
            media_id=raw_id,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := GENERIC_HTTP_RE.search(trimmed):
        url = m.group(0)
        digest = hashlib.sha256(url.encode()).hexdigest()[:12]
        return ParsedMediaUrl(
            canonical_url=url,
            platform="other",
            media_id=digest,
            remaining_text=trimmed.replace(url, "").strip(),
        )

    raise ValueError(
        "No valid URL found. Supported platforms: Instagram Reels/Posts, "
        "YouTube Shorts/Videos, TikTok, X (Twitter), LinkedIn."
    )
