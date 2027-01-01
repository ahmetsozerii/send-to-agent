"""Project stack fingerprinting and proactive video-to-project matching."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "this",
        "that",
        "your",
        "into",
        "app",
        "src",
        "dev",
        "test",
        "tests",
        "build",
        "main",
        "index",
        "json",
        "toml",
        "yaml",
        "yml",
        "lock",
        "node",
        "modules",
        "lib",
        "core",
        "utils",
        "common",
        "config",
        "types",
        "type",
        "plugin",
        "plugins",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_+#.-]{1,30}", re.IGNORECASE)
_SKILL_HINT_RE = re.compile(
    r"\b(skill|mcp|agent|ajan|prompt|workflow|rule|kural|claude|codex|cursor|antigravity)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProjectProfile:
    name: str
    root_dir: str
    languages: tuple[str, ...]
    frameworks: tuple[str, ...]
    keywords: tuple[str, ...]
    has_agent_skills: bool


def _normalize_token(raw: str) -> list[str]:
    clean = raw.strip().lower().lstrip("@")
    if not clean:
        return []
    parts = [clean]
    for seg in re.split(r"[/._-]+", clean):
        if len(seg) >= 2:
            parts.append(seg)
    return [p for p in parts if len(p) >= 2 and p not in _STOPWORDS and not p.isdigit()]


def _collect_manifest_dirs(root: Path) -> list[Path]:
    dirs = [root]
    try:
        for child in sorted(root.iterdir()):
            if (
                child.is_dir()
                and not child.name.startswith(".")
                and child.name not in {"node_modules", ".venv", "venv", "dist", "build", "__pycache__"}
            ):
                dirs.append(child)
    except OSError:
        pass
    return dirs[:15]


def inspect_project_profile(project_dir: Path) -> ProjectProfile:
    """Inspect manifests in a project workspace to build a lightweight tech fingerprint."""
    root = project_dir.expanduser().resolve()
    languages: set[str] = set()
    frameworks: set[str] = set()
    keywords: set[str] = set()
    has_agent_skills = (
        (root / "skills").is_dir()
        or (root / ".agents").is_dir()
        or (root / ".claude").is_dir()
        or (root / ".cursor").is_dir()
    )
    if has_agent_skills:
        keywords.update({"skill", "skills", "agent", "agents"})

    for directory in _collect_manifest_dirs(root):
        pkg_json = directory / "package.json"
        if pkg_json.is_file():
            languages.add("javascript")
            try:
                data = json.loads(pkg_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for dep_key in ("dependencies", "devDependencies", "peerDependencies"):
                        deps = data.get(dep_key)
                        if isinstance(deps, dict):
                            for dep_name in deps:
                                dep_l = str(dep_name).lower()
                                if "typescript" in dep_l:
                                    languages.add("typescript")
                                for fw in (
                                    "react",
                                    "next",
                                    "vue",
                                    "svelte",
                                    "astro",
                                    "vite",
                                    "vitest",
                                    "tailwind",
                                    "cloudflare",
                                    "wrangler",
                                    "hono",
                                    "express",
                                    "fastify",
                                    "prisma",
                                    "drizzle",
                                    "firebase",
                                    "supabase",
                                    "playwright",
                                    "electron",
                                ):
                                    if fw in dep_l:
                                        frameworks.add(fw)
                                keywords.update(_normalize_token(dep_l))
            except Exception:
                pass

        pyproject = directory / "pyproject.toml"
        if pyproject.is_file():
            languages.add("python")
            try:
                text = pyproject.read_text(encoding="utf-8", errors="ignore")
                for pkg in (
                    "mcp",
                    "fastapi",
                    "django",
                    "flask",
                    "pydantic",
                    "pytest",
                    "httpx",
                    "sqlalchemy",
                    "yt-dlp",
                    "faster-whisper",
                    "langchain",
                    "langgraph",
                    "openai",
                    "anthropic",
                    "genai",
                    "streamlit",
                    "gradio",
                    "playwright",
                ):
                    if pkg in text.lower():
                        frameworks.add(pkg)
                        keywords.update(_normalize_token(pkg))
            except Exception:
                pass

        req_txt = directory / "requirements.txt"
        if req_txt.is_file():
            languages.add("python")
            try:
                for line in req_txt.read_text(encoding="utf-8", errors="ignore").splitlines():
                    pkg = re.split(r"[=<>!~\s;\[]", line.strip())[0].lower()
                    if pkg and not pkg.startswith("#"):
                        keywords.update(_normalize_token(pkg))
            except Exception:
                pass

        if (directory / "Cargo.toml").is_file():
            languages.add("rust")
            keywords.add("rust")
        if (directory / "go.mod").is_file():
            languages.add("go")
            keywords.add("golang")
        if (directory / "cloudflare.config.ts").is_file() or (directory / "wrangler.toml").is_file() or (directory / "wrangler.jsonc").is_file():
            frameworks.update({"cloudflare", "workers", "d1"})
            keywords.update({"cloudflare", "worker", "workers", "d1", "pwa"})
        if (directory / "firebase.json").is_file():
            frameworks.add("firebase")
            keywords.update({"firebase", "firestore"})
        if (directory / "Dockerfile").is_file():
            keywords.add("docker")

    keywords.update(languages)
    keywords.update(frameworks)
    keywords.update(_normalize_token(root.name))

    return ProjectProfile(
        name=root.name,
        root_dir=str(root),
        languages=tuple(sorted(languages)),
        frameworks=tuple(sorted(frameworks)),
        keywords=tuple(sorted(keywords)),
        has_agent_skills=has_agent_skills,
    )


def _extract_tokens(text: str) -> set[str]:
    found: set[str] = set()
    for match in _TOKEN_RE.findall(text.lower()):
        found.update(_normalize_token(match))
    return found


def _already_applied_to(item: dict[str, Any], project_name: str) -> bool:
    applied = item.get("applied_projects") or []
    target = project_name.strip().lower()
    for entry in applied:
        if isinstance(entry, dict) and str(entry.get("project", "")).strip().lower() == target:
            return True
        if isinstance(entry, str) and entry.strip().lower() == target:
            return True
    return False


def _parse_highlights(key_points: str, summary: str) -> list[str]:
    lines: list[str] = []
    for raw in (key_points or "").splitlines():
        cleaned = raw.strip().lstrip("-*•").strip()
        if cleaned:
            lines.append(cleaned)
    if not lines and summary:
        for sentence in re.split(r"(?<=[.!?])\s+", summary.strip()):
            if sentence.strip():
                lines.append(sentence.strip())
            if len(lines) >= 3:
                break
    return lines[:6]


def match_items_to_project(
    profile: ProjectProfile,
    saved_items: list[dict[str, Any]],
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Score and rank saved videos by how well their tactics/skills fit the active project."""
    proj_kw = set(profile.keywords)
    matches: list[dict[str, Any]] = []

    for item in saved_items:
        if _already_applied_to(item, profile.name):
            continue

        tags_tokens = _extract_tokens(str(item.get("tags") or ""))
        app_tokens = _extract_tokens(str(item.get("project_applicability") or ""))
        kp_tokens = _extract_tokens(str(item.get("key_points") or ""))
        sum_tokens = _extract_tokens(str(item.get("summary") or ""))
        body_tokens = _extract_tokens(
            f"{item.get('title') or ''} {item.get('caption') or ''} {item.get('transcript') or ''} {item.get('user_note') or ''}"
        )

        res = item.get("extracted_resources") or {}
        res_text = ""
        if isinstance(res, dict):
            res_text = " ".join(
                [*(res.get("packages") or []), *(res.get("repos") or []), *(res.get("commands") or [])]
            )
        res_tokens = _extract_tokens(res_text)

        tag_hits = proj_kw & tags_tokens
        app_hits = proj_kw & app_tokens
        kp_hits = proj_kw & kp_tokens
        sum_hits = proj_kw & sum_tokens
        body_hits = proj_kw & body_tokens
        res_hits = proj_kw & res_tokens

        all_hits = sorted(tag_hits | app_hits | kp_hits | sum_hits | body_hits | res_hits)
        score = (
            len(tag_hits) * 3.0
            + len(res_hits) * 3.0
            + len(app_hits) * 2.5
            + len(kp_hits) * 2.0
            + len(sum_hits) * 2.0
            + len(body_hits) * 1.0
        )

        intent = str(item.get("intent") or "apply").lower()
        combined_text = (
            f"{item.get('summary') or ''} {item.get('key_points') or ''} "
            f"{item.get('tags') or ''} {item.get('project_applicability') or ''}"
        )
        is_skill_candidate = intent == "skill" or bool(_SKILL_HINT_RE.search(combined_text))
        if is_skill_candidate and profile.has_agent_skills:
            score += 2.0
        if intent in ("apply", "skill") and all_hits:
            score += 1.0

        if score < 2.0:
            continue

        label = (
            str(item.get("title") or "").strip()
            or (str(item.get("summary") or "").strip().splitlines()[0] if item.get("summary") else "")
            or str(item.get("url") or "")
        )[:100]
        rec_kind = "skill" if is_skill_candidate else "özellik/iyileştirme"
        rec_kind_en = "skill" if is_skill_candidate else "feature/improvement"
        highlights = _parse_highlights(
            str(item.get("key_points") or ""),
            str(item.get("summary") or ""),
        )

        matches.append(
            {
                "item_id": item.get("id"),
                "url": item.get("url"),
                "platform": item.get("platform"),
                "target_agent": item.get("target_agent"),
                "intent": intent,
                "score": round(score, 2),
                "recommendation_type": "skill" if is_skill_candidate else "feature",
                "matched_keywords": all_hits[:10],
                "summary": item.get("summary") or "",
                "highlights": highlights,
                "project_applicability": item.get("project_applicability") or "",
                "suggested_question_tr": (
                    f"Gönderdiğiniz videoda ('{label}') tam '{profile.name}' projenize uygun bir "
                    f"{rec_kind} buldum (eşleşen konular: {', '.join(all_hits[:5]) or 'genel iş akışı'}). "
                    f"Bunu kurup projede kullanmamı ister misiniz?"
                ),
                "suggested_question_en": (
                    f"I found a {rec_kind_en} in your shared video ('{label}') that fits "
                    f"'{profile.name}' (matched: {', '.join(all_hits[:5]) or 'workflow'}). "
                    f"Would you like me to install and apply it to this project?"
                ),
            }
        )

    matches.sort(key=lambda m: (-float(m["score"]), str(m.get("item_id") or "")))
    return matches[: max(1, min(limit, 20))]
