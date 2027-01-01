"""Multi-platform social video URL extraction and canonicalization."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

INSTAGRAM_SHARE_RE = re.compile(
    r"https?://(?:www\.|m\.)?(?:instagram\.com|instagr\.am)/share/(?:(reel|p|tv)/)?([A-Za-z0-9_-]+)/?[^\s]*",
    re.IGNORECASE,
)
INSTAGRAM_RE = re.compile(
    r"https?://(?:www\.|m\.)?(?:instagram\.com|instagr\.am)/(?:(?:[\w.-]+/)?(?:reel|reels|p|tv)/([A-Za-z0-9_-]+))/?[^\s]*",
    re.IGNORECASE,
)
YOUTUBE_SHORTS_RE = re.compile(
    r"https?://(?:www\.|m\.)?youtube\.com/shorts/([A-Za-z0-9_-]{6,20})[^\s]*",
    re.IGNORECASE,
)
YOUTUBE_WATCH_RE = re.compile(
    r"https?://(?:www\.|m\.|music\.)?youtube\.com/watch\?[^\s]*\bv=([A-Za-z0-9_-]{6,20})[^\s]*",
    re.IGNORECASE,
)
YOUTUBE_ALT_RE = re.compile(
    r"https?://(?:www\.|m\.)?youtube\.com/(?:live|embed)/([A-Za-z0-9_-]{6,20})[^\s]*",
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
    r"https?://(?:(?:vm|vt)\.tiktok\.com|www\.tiktok\.com/t|tiktok\.com/t)/([A-Za-z0-9_-]+)/?[^\s]*",
    re.IGNORECASE,
)
X_STATUS_RE = re.compile(
    r"https?://(?:www\.|mobile\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com|fixupx\.com|fixvx\.com)/([A-Za-z0-9_]{1,30})/status/(\d+)[^\s]*",
    re.IGNORECASE,
)
LINKEDIN_RE = re.compile(
    r"https?://(?:www\.|m\.)?linkedin\.com/(?:posts/([^\s/?#]+)|feed/update/(urn:li:[^\s/?#]+))[^\s]*",
    re.IGNORECASE,
)
LINKEDIN_SHORT_RE = re.compile(
    r"https?://(?:www\.)?lnkd\.in/([A-Za-z0-9_-]+)[^\s]*",
    re.IGNORECASE,
)
THREADS_RE = re.compile(
    r"https?://(?:www\.|m\.)?threads\.(?:net|com)/@([\w.-]+)/post/([A-Za-z0-9_-]+)/?[^\s]*",
    re.IGNORECASE,
)
REDDIT_FULL_RE = re.compile(
    r"https?://(?:www\.|old\.|m\.)?reddit\.com/r/([A-Za-z0-9_]+)/(?:comments|s)/([A-Za-z0-9_-]+)[^\s]*",
    re.IGNORECASE,
)
REDDIT_SHORT_RE = re.compile(
    r"https?://(?:www\.)?redd\.it/([A-Za-z0-9_-]+)[^\s]*",
    re.IGNORECASE,
)
GITHUB_REPO_RE = re.compile(
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:[/?#][^\s]*)?",
    re.IGNORECASE,
)
GENERIC_HTTP_RE = re.compile(r"https?://[^\s<>\"{}|\\^`\[\]]+", re.IGNORECASE)

SUPPORTED_PLATFORMS: tuple[str, ...] = (
    "instagram",
    "youtube",
    "tiktok",
    "x",
    "linkedin",
    "threads",
    "reddit",
    "github",
    "article",
)

_TRAILING_PUNCT = ".,;:!?)]}>\"'"


def _strip_url_punct(url: str) -> str:
    return url.rstrip(_TRAILING_PUNCT)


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

    if m := INSTAGRAM_SHARE_RE.search(trimmed):
        matched = m.group(0)
        kind = (m.group(1) or "").lower()
        code = _strip_url_punct(m.group(2))
        canonical = (
            f"https://www.instagram.com/share/{kind}/{code}/"
            if kind
            else f"https://www.instagram.com/share/{code}/"
        )
        return ParsedMediaUrl(
            canonical_url=canonical,
            platform="instagram",
            media_id=code,
            remaining_text=trimmed.replace(matched, "").strip(),
        )

    if m := INSTAGRAM_RE.search(trimmed):
        matched = m.group(0)
        code = _strip_url_punct(m.group(1))
        lower = matched.lower()
        kind = "p" if "/p/" in lower else "tv" if "/tv/" in lower else "reel"
        return ParsedMediaUrl(
            canonical_url=f"https://www.instagram.com/{kind}/{code}/",
            platform="instagram",
            media_id=code,
            remaining_text=trimmed.replace(matched, "").strip(),
        )

    if m := YOUTUBE_SHORTS_RE.search(trimmed):
        vid = _strip_url_punct(m.group(1))
        return ParsedMediaUrl(
            canonical_url=f"https://www.youtube.com/shorts/{vid}",
            platform="youtube",
            media_id=vid,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := YOUTUBE_WATCH_RE.search(trimmed):
        vid = _strip_url_punct(m.group(1))
        return ParsedMediaUrl(
            canonical_url=f"https://www.youtube.com/watch?v={vid}",
            platform="youtube",
            media_id=vid,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := YOUTUBE_ALT_RE.search(trimmed):
        vid = _strip_url_punct(m.group(1))
        return ParsedMediaUrl(
            canonical_url=f"https://www.youtube.com/watch?v={vid}",
            platform="youtube",
            media_id=vid,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := YOUTU_BE_RE.search(trimmed):
        vid = _strip_url_punct(m.group(1))
        return ParsedMediaUrl(
            canonical_url=f"https://www.youtube.com/watch?v={vid}",
            platform="youtube",
            media_id=vid,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := TIKTOK_FULL_RE.search(trimmed):
        clean = _strip_url_punct(m.group(0).split("?")[0])
        return ParsedMediaUrl(
            canonical_url=clean,
            platform="tiktok",
            media_id=m.group(1),
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := TIKTOK_SHORT_RE.search(trimmed):
        clean = _strip_url_punct(m.group(0).split("?")[0])
        return ParsedMediaUrl(
            canonical_url=clean,
            platform="tiktok",
            media_id=_strip_url_punct(m.group(1)),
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
        clean = _strip_url_punct(m.group(0).split("?")[0])
        raw_id = _strip_url_punct(
            m.group(1) or m.group(2) or hashlib.sha256(clean.encode()).hexdigest()[:12]
        )
        return ParsedMediaUrl(
            canonical_url=clean,
            platform="linkedin",
            media_id=raw_id,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := LINKEDIN_SHORT_RE.search(trimmed):
        code = _strip_url_punct(m.group(1))
        return ParsedMediaUrl(
            canonical_url=f"https://lnkd.in/{code}",
            platform="linkedin",
            media_id=code,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := THREADS_RE.search(trimmed):
        user = m.group(1)
        code = _strip_url_punct(m.group(2))
        return ParsedMediaUrl(
            canonical_url=f"https://www.threads.net/@{user}/post/{code}",
            platform="threads",
            media_id=code,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := REDDIT_FULL_RE.search(trimmed):
        clean = _strip_url_punct(m.group(0).split("?")[0])
        rid = _strip_url_punct(m.group(2))
        return ParsedMediaUrl(
            canonical_url=clean,
            platform="reddit",
            media_id=rid,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := REDDIT_SHORT_RE.search(trimmed):
        rid = _strip_url_punct(m.group(1))
        return ParsedMediaUrl(
            canonical_url=f"https://redd.it/{rid}",
            platform="reddit",
            media_id=rid,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    if m := GITHUB_REPO_RE.search(trimmed):
        owner = _strip_url_punct(m.group(1))
        repo = _strip_url_punct(m.group(2)).removesuffix(".git")
        if owner.lower() not in {"topics", "search", "explore", "settings", "orgs", "features", "marketplace", "sponsors"}:
            return ParsedMediaUrl(
                canonical_url=f"https://github.com/{owner}/{repo}",
                platform="github",
                media_id=f"{owner}_{repo}",
                remaining_text=trimmed.replace(m.group(0), "").strip(),
            )

    if m := GENERIC_HTTP_RE.search(trimmed):
        url = _strip_url_punct(m.group(0))
        digest = hashlib.sha256(url.encode()).hexdigest()[:12]
        return ParsedMediaUrl(
            canonical_url=url,
            platform="article",
            media_id=digest,
            remaining_text=trimmed.replace(m.group(0), "").strip(),
        )

    raise ValueError(
        "No valid URL found. Supported: Instagram, YouTube, TikTok, X, LinkedIn, "
        "Threads, Reddit, GitHub repositories, and web articles."
    )
