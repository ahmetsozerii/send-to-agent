"""Automatic repo/package/command extraction and non-video (GitHub / web article) content reader."""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

logger = logging.getLogger("send_to_agent.content_extract")

_GITHUB_REPO_RE = re.compile(
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?:[/?#][^\s)\"'>]*)?",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s<>\"'{}|\\^`\[\])]+", re.IGNORECASE)
_PKG_CMD_RE = re.compile(
    r"(?:^|[\s`\"'(])((?:npm\s+(?:i|install)|npx|pnpm\s+add|yarn\s+add|uv\s+(?:add|pip\s+install|tool\s+install)|pip3?\s+install|cargo\s+add|brew\s+install|go\s+get)\s+[^\n`\"';|&]{2,120})",
    re.IGNORECASE | re.MULTILINE,
)
_PKG_NAME_RE = re.compile(
    r"\b(?:npm\s+(?:i|install)|npx\s+-y|npx|pnpm\s+add|yarn\s+add|uv\s+(?:add|pip\s+install|tool\s+install)|pip3?\s+install)\s+(?:-[A-Za-z0-9-]+\s+)*(@?[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?)",
    re.IGNORECASE,
)
_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript|svg|header|footer|nav)\b[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_TITLE_RE = re.compile(r"<title\b[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_META_DESC_RE = re.compile(
    r"<meta\b[^>]*(?:name|property)=[\"'](?:description|og:description)[\"'][^>]*content=[\"']([^\"']+)[\"']",
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class WebArticleContent:
    canonical_url: str
    platform: str
    media_id: str
    title: str
    uploader: str
    text_content: str
    description: str


def extract_resources_from_text(*texts: str) -> dict[str, list[str]]:
    """Mine GitHub repositories, package names, CLI commands, and external links from text."""
    combined = "\n".join(t for t in texts if t)
    if not combined.strip():
        return {"repos": [], "packages": [], "commands": [], "links": []}

    repos: list[str] = []
    seen_repos: set[str] = set()
    for match in _GITHUB_REPO_RE.finditer(combined):
        slug = match.group(1).rstrip(".,;:!?/)").removesuffix(".git")
        parts = slug.split("/")
        if len(parts) == 2 and parts[0].lower() not in {"topics", "search", "explore", "settings", "orgs", "features"}:
            key = slug.lower()
            if key not in seen_repos:
                seen_repos.add(key)
                repos.append(f"https://github.com/{slug}")

    commands: list[str] = []
    seen_cmds: set[str] = set()
    for match in _PKG_CMD_RE.finditer(combined):
        cmd = re.sub(r"\s+", " ", match.group(1).strip().rstrip(".,;:)"))
        key = cmd.lower()
        if cmd and key not in seen_cmds:
            seen_cmds.add(key)
            commands.append(cmd)

    packages: list[str] = []
    seen_pkgs: set[str] = set()
    for match in _PKG_NAME_RE.finditer(combined):
        pkg = match.group(1).strip().rstrip(".,;:)")
        pkg = re.split(r"[=<>!~@](?=\d)", pkg)[0]
        if pkg and not pkg.startswith("-") and pkg.lower() not in seen_pkgs:
            seen_pkgs.add(pkg.lower())
            packages.append(pkg)

    links: list[str] = []
    seen_links: set[str] = set()
    for match in _URL_RE.finditer(combined):
        raw_url = match.group(0).rstrip(".,;:!?)]}>\"'")
        low = raw_url.lower()
        if low not in seen_links:
            seen_links.add(low)
            links.append(raw_url)

    return {
        "repos": repos[:20],
        "packages": packages[:25],
        "commands": commands[:20],
        "links": links[:25],
    }


def html_to_clean_text(raw_html: str, *, max_chars: int = 12000) -> tuple[str, str, str]:
    """Extract (title, meta_description, clean_body_text) from an HTML document."""
    title_match = _TITLE_RE.search(raw_html)
    title = html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip() if title_match else ""

    desc_match = _META_DESC_RE.search(raw_html)
    description = html.unescape(desc_match.group(1)).strip() if desc_match else ""

    stripped = _SCRIPT_STYLE_RE.sub(" ", raw_html)
    stripped = re.sub(r"</?(?:p|div|br|li|h[1-6]|tr|section|article|pre|blockquote)\b[^>]*>", "\n", stripped, flags=re.IGNORECASE)
    stripped = _TAG_RE.sub(" ", stripped)
    stripped = html.unescape(stripped)

    lines: list[str] = []
    for raw_line in stripped.splitlines():
        clean = re.sub(r"\s+", " ", raw_line).strip()
        if clean:
            lines.append(clean)
    body = "\n".join(lines)[:max_chars].strip()
    return title, description, body


import ipaddress
import json as _json
import socket
from urllib.parse import urljoin

_GH_IDENT_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
_MAX_HTTP_BYTES = 2 * 1024 * 1024  # 2 MB cap against OOM DoS


def validate_public_http_url(url: str) -> str:
    """Reject non-HTTP(S) schemes and private/loopback/link-local/metadata IP targets (SSRF guard)."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("URL is missing a hostname.")
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal")):
        raise ValueError(f"Blocked non-public host: {host}")

    # Direct IP literal check first (works even offline/without DNS)
    try:
        ip_obj = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if not ip_obj.is_global:
            raise ValueError(f"Blocked non-global IP address: {host}")
        return url.strip()

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve host '{host}': {exc}") from exc

    if not infos:
        raise ValueError(f"No IP addresses resolved for host '{host}'.")
    for _family, _socktype, _proto, _canon, sockaddr in infos:
        resolved_ip = ipaddress.ip_address(sockaddr[0])
        if not resolved_ip.is_global:
            raise ValueError(f"Blocked non-global resolved IP {resolved_ip} for host '{host}'.")
    return url.strip()


def safe_http_get_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 12.0,
    max_bytes: int = _MAX_HTTP_BYTES,
    max_redirects: int = 5,
) -> tuple[str, str, str]:
    """Fetch a public HTTP(S) URL with per-hop SSRF validation and bounded streaming body read."""
    current_url = validate_public_http_url(url)
    with httpx.Client(timeout=timeout, follow_redirects=False, headers=headers or {}) as client:
        for _ in range(max_redirects + 1):
            with client.stream("GET", current_url) as resp:
                if resp.status_code in {301, 302, 303, 307, 308}:
                    location = resp.headers.get("location")
                    if not location:
                        raise ValueError("Redirect response missing Location header.")
                    next_url = urljoin(current_url, location)
                    current_url = validate_public_http_url(next_url)
                    continue
                resp.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes():
                    if not chunk:
                        continue
                    remaining = max_bytes - total
                    if remaining <= 0:
                        break
                    chunks.append(chunk[:remaining])
                    total += min(len(chunk), remaining)
                    if total >= max_bytes:
                        break
                encoding = resp.encoding or "utf-8"
                text = b"".join(chunks).decode(encoding, errors="replace")
                return current_url, resp.headers.get("content-type", "").lower(), text
    raise ValueError(f"Too many redirects (> {max_redirects}) fetching URL.")


def is_github_repo_url(url: str) -> tuple[str, str] | None:
    """Return (owner, repo) if URL points to a GitHub repository root or subpath."""
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() not in {"github.com", "www.github.com"}:
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1].removesuffix(".git")
    if owner in {".", ".."} or repo in {".", ".."} or ".." in owner or ".." in repo:
        return None
    if not _GH_IDENT_RE.match(owner) or not _GH_IDENT_RE.match(repo):
        return None
    if owner.lower() in {"topics", "search", "explore", "settings", "orgs", "features", "marketplace", "sponsors"}:
        return None
    return owner, repo


def fetch_github_repo_content(
    owner: str,
    repo: str,
    *,
    timeout: float = 12.0,
) -> WebArticleContent:
    """Fetch GitHub repository metadata and README cleanly via public GitHub API + raw fallback."""
    if not _GH_IDENT_RE.match(owner) or not _GH_IDENT_RE.match(repo) or ".." in owner or ".." in repo:
        raise ValueError(f"Invalid GitHub repository identifier: {owner}/{repo}")
    canonical = f"https://github.com/{owner}/{repo}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "send-to-agent-mcp/0.5",
    }
    description = ""
    topics: list[str] = []
    language = ""
    stars = 0
    default_branch = "main"

    try:
        _, _, meta_raw = safe_http_get_text(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=headers,
            timeout=timeout,
            max_bytes=512 * 1024,
        )
        meta = _json.loads(meta_raw)
        if isinstance(meta, dict):
            description = str(meta.get("description") or "")
            topics = [str(t) for t in (meta.get("topics") or [])]
            language = str(meta.get("language") or "")
            stars = int(meta.get("stargazers_count") or 0)
            branch_cand = str(meta.get("default_branch") or "main").strip()
            if re.match(r"^[A-Za-z0-9._/-]{1,80}$", branch_cand) and ".." not in branch_cand:
                default_branch = branch_cand
    except Exception as exc:
        logger.debug("GitHub repo metadata fetch failed for %s/%s: %s", owner, repo, exc)

    readme_text = ""
    for branch in (default_branch, "main", "master"):
        for fname in ("README.md", "readme.md", "README.rst"):
            try:
                _, _, raw_body = safe_http_get_text(
                    f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{fname}",
                    headers=headers,
                    timeout=timeout,
                    max_bytes=512 * 1024,
                )
                if raw_body.strip():
                    readme_text = raw_body.strip()[:15000]
                    break
            except Exception:
                continue
        if readme_text:
            break

    meta_header_parts = [f"GitHub Repository: {owner}/{repo}"]
    if description:
        meta_header_parts.append(f"Description: {description}")
    if language:
        meta_header_parts.append(f"Primary Language: {language}")
    if stars:
        meta_header_parts.append(f"Stars: {stars}")
    if topics:
        meta_header_parts.append(f"Topics: {', '.join(topics)}")

    header_block = "\n".join(meta_header_parts)
    full_text = f"{header_block}\n\n{readme_text}".strip()

    return WebArticleContent(
        canonical_url=canonical,
        platform="github",
        media_id=f"{owner}_{repo}",
        title=f"{owner}/{repo}" + (f" — {description[:80]}" if description else ""),
        uploader=owner,
        text_content=full_text,
        description=description or header_block,
    )


def fetch_web_article_content(
    url: str,
    *,
    platform: str = "article",
    media_id: str = "",
    timeout: float = 12.0,
) -> WebArticleContent:
    """Fetch a public web article, blog post, docs page, or text-only social post (SSRF-protected)."""
    safe_url = validate_public_http_url(url)
    gh = is_github_repo_url(safe_url)
    if gh is not None:
        return fetch_github_repo_content(gh[0], gh[1], timeout=timeout)

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; send-to-agent/0.5; +https://github.com/ahmetsozerii/send-to-agent)",
        "Accept": "text/html,application/xhtml+xml,text/plain,application/json;q=0.9,*/*;q=0.8",
    }

    # Reddit JSON fallback for clean post + top comments text (strict host match)
    parsed = urlparse(safe_url)
    host = (parsed.hostname or "").lower()
    is_reddit_host = host == "reddit.com" or host.endswith(".reddit.com")
    if is_reddit_host and "/comments/" in parsed.path.lower():
        json_url = safe_url.rstrip("/") + ".json"
        try:
            _, _, reddit_raw = safe_http_get_text(
                json_url,
                headers=headers,
                timeout=timeout,
                max_bytes=1024 * 1024,
            )
            data: Any = _json.loads(reddit_raw)
            if isinstance(data, list) and data:
                post = data[0]["data"]["children"][0]["data"]
                title = str(post.get("title") or "")
                selftext = str(post.get("selftext") or "")
                author = str(post.get("author") or "")
                sub = str(post.get("subreddit") or "")
                comments: list[str] = []
                if len(data) > 1:
                    for child in (data[1].get("data", {}).get("children") or [])[:5]:
                        body = str(child.get("data", {}).get("body") or "").strip()
                        if body and body != "[deleted]":
                            comments.append(f"- {body[:600]}")
                combined = f"r/{sub} — {title}\n\n{selftext}"
                if comments:
                    combined += "\n\nTop Comments:\n" + "\n".join(comments)
                return WebArticleContent(
                    canonical_url=safe_url,
                    platform="reddit",
                    media_id=media_id or str(post.get("id") or "reddit"),
                    title=title,
                    uploader=author,
                    text_content=combined[:12000].strip(),
                    description=selftext[:2000] or title,
                )
        except Exception as exc:
            logger.debug("Reddit JSON fallback failed for %s: %s", safe_url, exc)

    final_url, content_type, raw_text = safe_http_get_text(
        safe_url,
        headers=headers,
        timeout=timeout,
        max_bytes=_MAX_HTTP_BYTES,
    )
    final_host = (urlparse(final_url).hostname or parsed.netloc)

    if "text/plain" in content_type or "text/markdown" in content_type:
        body = raw_text.strip()[:12000]
        first_line = body.splitlines()[0][:120] if body else final_url
        return WebArticleContent(
            canonical_url=safe_url,
            platform=platform if platform != "other" else "article",
            media_id=media_id or final_host,
            title=first_line,
            uploader=final_host,
            text_content=body,
            description=body[:500],
        )

    title, description, body = html_to_clean_text(raw_text)
    return WebArticleContent(
        canonical_url=safe_url,
        platform=platform if platform != "other" else "article",
        media_id=media_id or final_host,
        title=title or final_host,
        uploader=final_host,
        text_content=body,
        description=description or body[:500],
    )
