"""Generate reusable AI agent skills or rules directly from analyzed videos/articles."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


def slugify_skill_name(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", raw.strip().lower()).strip("-")
    cleaned = re.sub(r"-{2,}", "-", cleaned)[:48]
    return cleaned or "learned-tactic"


def render_skill_markdown(
    item: dict[str, Any],
    *,
    skill_name: str,
    custom_instructions: str = "",
) -> str:
    """Render a standards-compliant SKILL.md document with YAML frontmatter."""
    import json as _json

    summary = str(item.get("summary") or "").strip()
    title = " ".join(str(item.get("title") or "").split()) or skill_name
    key_points = str(item.get("key_points") or "").strip()
    applicability = str(item.get("project_applicability") or "").strip()
    url = str(item.get("url") or "").strip()
    platform = " ".join(str(item.get("platform") or "video").split())
    tags = str(item.get("tags") or "").strip()
    resources = item.get("extracted_resources") or {}
    repos = resources.get("repos") or [] if isinstance(resources, dict) else []
    packages = resources.get("packages") or [] if isinstance(resources, dict) else []
    commands = resources.get("commands") or [] if isinstance(resources, dict) else []

    desc_source = " ".join((summary.splitlines()[0] if summary else title).split())
    description = (
        f"Apply the '{title}' tactic learned via send-to-agent ({platform}): {desc_source}"
    )[:240]

    lines: list[str] = [
        "---",
        f"name: {skill_name}",
        f"description: {_json.dumps(description, ensure_ascii=False)}",
        "---",
        "",
        f"# {title}",
        "",
        f"> **Source:** {url or 'send-to-agent knowledge base'} (`{platform}`)",
    ]
    if tags:
        lines.append(f"> **Tags:** {tags}")
    lines.append("")

    if summary:
        lines.extend(["## Overview", "", summary, ""])

    if key_points:
        lines.extend(["## Key Steps & Guidelines", "", key_points, ""])

    if applicability:
        lines.extend(["## How to Apply in This Project", "", applicability, ""])

    if custom_instructions.strip():
        lines.extend(["## Custom Project Rules", "", custom_instructions.strip(), ""])

    if commands or packages or repos:
        lines.extend(["## Referenced Tools, Packages & Commands", ""])
        if repos:
            lines.append("### Repositories")
            for r in repos:
                lines.append(f"- {r}")
            lines.append("")
        if packages:
            lines.append(f"### Packages\n`{', '.join(packages)}`\n")
        if commands:
            lines.append("### Commands")
            lines.append("```bash")
            lines.extend(commands)
            lines.append("```")
            lines.append("")

    return "\n".join(lines).strip() + "\n"


def write_skill_for_project(
    item: dict[str, Any],
    *,
    project_dir: Path,
    skill_name: str = "",
    target_format: str = "agents",
    custom_instructions: str = "",
    overwrite: bool = False,
) -> tuple[Path, str]:
    """Write a generated skill/rule file into the target project workspace.

    target_format:
      - 'agents' (default): <project>/.agents/skills/<slug>/SKILL.md (Antigravity / Codex / Universal)
      - 'claude': <project>/.claude/skills/<slug>/SKILL.md (Claude Code)
      - 'cursor': <project>/.cursor/rules/<slug>.mdc (Cursor)
    """
    base_name = skill_name.strip() or str(item.get("title") or "") or str(item.get("summary") or "")[:40]
    slug = slugify_skill_name(base_name)
    root = project_dir.expanduser().resolve()

    fmt = target_format.strip().lower()
    if fmt == "claude":
        target_path = root / ".claude" / "skills" / slug / "SKILL.md"
    elif fmt == "cursor":
        target_path = root / ".cursor" / "rules" / f"{slug}.mdc"
    else:
        target_path = root / ".agents" / "skills" / slug / "SKILL.md"

    if target_path.exists() and not overwrite:
        raise FileExistsError(
            f"Skill file already exists at {target_path}. Pass overwrite=True or pick a different skill_name."
        )

    markdown = render_skill_markdown(
        item,
        skill_name=slug,
        custom_instructions=custom_instructions,
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(markdown, encoding="utf-8")
    return target_path, markdown
