"""Lifecycle management helpers: data-preserving upgrade, full 1-click uninstall, and MCP config cleanup."""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from send_to_agent.db import KnowledgeDatabase

_TOML_SECTION_RE = re.compile(r"^\s*\[(\[?)([^\]]+?)\1\]\s*(?:#.*)?$")


def _chmod_private(path: Path) -> None:
    if os.name != "nt":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def backup_user_data(data_dir: Path) -> Path | None:
    """Create a timestamped, WAL-safe backup of knowledge.db and .env before upgrading."""
    resolved = data_dir.expanduser().resolve()
    db_file = resolved / "knowledge.db"
    env_file = resolved / ".env"
    if not db_file.is_file() and not env_file.is_file():
        return None

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    backup_dir = resolved / "backups" / f"pre-upgrade-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    if db_file.is_file():
        dest_db = backup_dir / "knowledge.db"
        try:
            with sqlite3.connect(db_file, timeout=30.0) as src_conn, sqlite3.connect(dest_db) as dst_conn:
                src_conn.backup(dst_conn)
        except sqlite3.Error:
            shutil.copy2(db_file, dest_db)
            for suffix in ("-wal", "-shm"):
                side = resolved / f"knowledge.db{suffix}"
                if side.is_file():
                    shutil.copy2(side, backup_dir / side.name)
    if env_file.is_file():
        dest_env = backup_dir / ".env"
        shutil.copy2(env_file, dest_env)
        _chmod_private(dest_env)
    return backup_dir


def preserve_legacy_env(repo_dir: Path, data_dir: Path) -> Path | None:
    """Migrate a legacy <repo>/.env into ~/.send-to-agent/.env before replacing repo files."""
    legacy_env = repo_dir / ".env"
    target_env = data_dir / ".env"
    if legacy_env.is_file() and not target_env.is_file():
        data_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy_env, target_env)
        _chmod_private(target_env)
        return target_env
    return None


def sync_agent_skills(skill_src: Path, home_dir: Path) -> list[Path]:
    """Update SKILL.md across all detected local AI coding agents without deleting user data."""
    if not skill_src.is_file():
        return []
    home_resolved = home_dir.expanduser().resolve()
    agent_targets = [
        (home_resolved / ".gemini" / "config", home_resolved / ".gemini" / "config" / "skills" / "send-to-agent" / "SKILL.md"),
        (home_resolved / ".codex", home_resolved / ".codex" / "skills" / "send-to-agent" / "SKILL.md"),
        (home_resolved / ".claude", home_resolved / ".claude" / "skills" / "send-to-agent" / "SKILL.md"),
        (home_resolved / ".agents", home_resolved / ".agents" / "skills" / "send-to-agent" / "SKILL.md"),
    ]
    updated: list[Path] = []
    for root_dir, dest_file in agent_targets:
        if root_dir.exists() or dest_file.parent.exists():
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skill_src, dest_file)
            updated.append(dest_file)
    return updated


def migrate_knowledge_database(db_path: Path) -> dict[str, Any]:
    """Run idempotent SQLite schema migrations on an existing knowledge.db without losing records."""
    db = KnowledgeDatabase(db_path)
    return {
        "db_path": str(db_path),
        "preserved_items": db.count_items(),
    }


def _strip_toml_send_to_agent_sections(raw_text: str) -> tuple[str, bool]:
    """Remove only [mcp_servers.send-to-agent] and its sub-tables from a TOML file safely."""
    lines = raw_text.splitlines(keepends=True)
    out: list[str] = []
    skipping = False
    changed = False

    for line in lines:
        match = _TOML_SECTION_RE.match(line)
        if match:
            is_array = bool(match.group(1))
            header = match.group(2).strip()
            normalized = header.replace('"', "").replace("'", "").strip()
            if not is_array and (
                normalized == "mcp_servers.send-to-agent"
                or normalized.startswith("mcp_servers.send-to-agent.")
            ):
                skipping = True
                changed = True
                continue
            skipping = False
        if not skipping:
            out.append(line)

    cleaned = "".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    if changed:
        # Validate resulting TOML syntax before caller writes to disk
        tomllib.loads(cleaned)
    return cleaned, changed


def remove_mcp_config_entries(
    home_dir: Path,
    *,
    dry_run: bool = False,
) -> dict[str, list[str]]:
    """Safely remove ONLY the 'send-to-agent' MCP server entry from known agent config files."""
    home_resolved = home_dir.expanduser().resolve()
    json_configs = [
        home_resolved / ".gemini" / "config" / "mcp_config.json",
        home_resolved / ".gemini" / "antigravity" / "mcp_config.json",
        home_resolved / ".claude.json",
        home_resolved / ".cursor" / "mcp.json",
    ]
    toml_configs = [
        home_resolved / ".codex" / "config.toml",
    ]

    cleaned_files: list[str] = []
    errors: list[str] = []

    for cfg_path in json_configs:
        if not cfg_path.is_file():
            continue
        try:
            raw = cfg_path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                continue
            servers = parsed.get("mcpServers")
            if not isinstance(servers, dict) or "send-to-agent" not in servers:
                continue
            if not dry_run:
                shutil.copy2(cfg_path, cfg_path.with_suffix(cfg_path.suffix + ".bak"))
                del servers["send-to-agent"]
                cfg_path.write_text(
                    json.dumps(parsed, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            cleaned_files.append(str(cfg_path))
        except Exception as exc:
            errors.append(f"{cfg_path}: {exc}")

    for toml_path in toml_configs:
        if not toml_path.is_file():
            continue
        try:
            raw = toml_path.read_text(encoding="utf-8")
            updated_text, changed = _strip_toml_send_to_agent_sections(raw)
            if not changed:
                continue
            if not dry_run:
                shutil.copy2(toml_path, toml_path.with_suffix(toml_path.suffix + ".bak"))
                toml_path.write_text(updated_text, encoding="utf-8")
            cleaned_files.append(str(toml_path))
        except Exception as exc:
            errors.append(f"{toml_path}: {exc}")

    return {"cleaned": cleaned_files, "errors": errors}


def overlay_bundled_upgrade(source_dir: Path, target_repo: Path) -> list[str]:
    """Copy updated mcp-server/, worker/, and SKILL.md from an extracted package into target_repo safely."""
    src = source_dir.expanduser().resolve()
    dst = target_repo.expanduser().resolve()
    dst.mkdir(parents=True, exist_ok=True)
    updated_parts: list[str] = []

    def _ignore_runtime(_dir: str, names: list[str]) -> set[str]:
        return {
            n
            for n in names
            if n in {".venv", "node_modules", "__pycache__", ".pytest_cache", ".cloudflare", ".env"}
        }

    for folder_name in ("mcp-server", "worker"):
        src_sub = src / folder_name
        if src_sub.is_dir():
            shutil.copytree(src_sub, dst / folder_name, dirs_exist_ok=True, ignore=_ignore_runtime)
            updated_parts.append(folder_name)

    skill_candidates = [src / "SKILL.md", src / "skills" / "send-to-agent" / "SKILL.md"]
    for sk in skill_candidates:
        if sk.is_file():
            dst_skill = dst / "skills" / "send-to-agent" / "SKILL.md"
            dst_skill.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(sk, dst_skill)
            updated_parts.append("SKILL.md")
            break

    return updated_parts
