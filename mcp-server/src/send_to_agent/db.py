"""Local SQLite + FTS5 knowledge base for multi-platform, multi-agent media items."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _build_fts_query(raw_query: str) -> str:
    """Convert arbitrary user search text into a safe FTS5 prefix-matching query."""
    tokens = [tok for tok in re.findall(r"[^\s\"']+", raw_query) if tok]
    if not tokens:
        return ""
    escaped = []
    for tok in tokens[:12]:
        cleaned = tok.replace('"', "").strip()
        if not cleaned:
            continue
        escaped.append(f'"{cleaned}"*')
    return " ".join(escaped)


def _dir_size_bytes(directory: Path | None) -> int:
    if directory is None or not directory.exists():
        return 0
    total = 0
    for path in directory.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return total


def _is_within_root(path: Path, allowed_root: Path | None) -> bool:
    if allowed_root is None:
        return True
    try:
        resolved = path.resolve()
        root_resolved = allowed_root.resolve()
        return resolved != root_resolved and resolved.is_relative_to(root_resolved)
    except OSError:
        return False


def _unlink_file(path_str: str, allowed_root: Path | None = None) -> int:
    if not path_str:
        return 0
    path = Path(path_str)
    if not path.is_file() or not _is_within_root(path, allowed_root):
        return 0
    try:
        size = path.stat().st_size
        path.unlink(missing_ok=True)
        return size
    except OSError:
        return 0


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS media_items (
    id TEXT PRIMARY KEY,
    inbox_id TEXT UNIQUE,
    url TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'other',
    media_id TEXT,
    target_agent TEXT NOT NULL DEFAULT 'all',
    intent TEXT NOT NULL DEFAULT 'apply',
    uploader TEXT DEFAULT '',
    uploader_id TEXT DEFAULT '',
    title TEXT DEFAULT '',
    caption TEXT DEFAULT '',
    duration_sec REAL,
    upload_date TEXT DEFAULT '',
    view_count INTEGER,
    like_count INTEGER,
    video_path TEXT DEFAULT '',
    thumbnail_path TEXT DEFAULT '',
    transcript TEXT DEFAULT '',
    keyframes_json TEXT DEFAULT '[]',
    user_note TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    key_points TEXT DEFAULT '',
    project_applicability TEXT DEFAULT '',
    tags TEXT DEFAULT '',
    extracted_resources_json TEXT DEFAULT '{}',
    starred INTEGER NOT NULL DEFAULT 0,
    collection TEXT DEFAULT '',
    applied_projects_json TEXT DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'downloaded',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_media_platform_id ON media_items(platform, media_id);
CREATE INDEX IF NOT EXISTS idx_media_agent_status ON media_items(target_agent, status);
CREATE INDEX IF NOT EXISTS idx_media_updated ON media_items(updated_at DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS media_fts USING fts5(
    id UNINDEXED,
    platform,
    target_agent,
    uploader,
    title,
    caption,
    transcript,
    user_note,
    summary,
    key_points,
    project_applicability,
    tags,
    content='media_items',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS media_ai AFTER INSERT ON media_items BEGIN
    INSERT INTO media_fts(
        rowid, id, platform, target_agent, uploader, title, caption, transcript,
        user_note, summary, key_points, project_applicability, tags
    )
    VALUES (
        new.rowid, new.id, new.platform, new.target_agent, new.uploader, new.title,
        new.caption, new.transcript, new.user_note, new.summary, new.key_points,
        new.project_applicability, new.tags
    );
END;

CREATE TRIGGER IF NOT EXISTS media_ad AFTER DELETE ON media_items BEGIN
    INSERT INTO media_fts(
        media_fts, rowid, id, platform, target_agent, uploader, title, caption,
        transcript, user_note, summary, key_points, project_applicability, tags
    )
    VALUES (
        'delete', old.rowid, old.id, old.platform, old.target_agent, old.uploader, old.title,
        old.caption, old.transcript, old.user_note, old.summary, old.key_points,
        old.project_applicability, old.tags
    );
END;

CREATE TRIGGER IF NOT EXISTS media_au AFTER UPDATE ON media_items BEGIN
    INSERT INTO media_fts(
        media_fts, rowid, id, platform, target_agent, uploader, title, caption,
        transcript, user_note, summary, key_points, project_applicability, tags
    )
    VALUES (
        'delete', old.rowid, old.id, old.platform, old.target_agent, old.uploader, old.title,
        old.caption, old.transcript, old.user_note, old.summary, old.key_points,
        old.project_applicability, old.tags
    );
    INSERT INTO media_fts(
        rowid, id, platform, target_agent, uploader, title, caption, transcript,
        user_note, summary, key_points, project_applicability, tags
    )
    VALUES (
        new.rowid, new.id, new.platform, new.target_agent, new.uploader, new.title,
        new.caption, new.transcript, new.user_note, new.summary, new.key_points,
        new.project_applicability, new.tags
    );
END;
"""


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    raw_kf = data.pop("keyframes_json", "[]")
    try:
        data["keyframes"] = json.loads(raw_kf) if raw_kf else []
    except json.JSONDecodeError:
        data["keyframes"] = []
    raw_applied = data.pop("applied_projects_json", "[]")
    try:
        data["applied_projects"] = json.loads(raw_applied) if raw_applied else []
    except json.JSONDecodeError:
        data["applied_projects"] = []
    raw_res = data.pop("extracted_resources_json", "{}")
    try:
        parsed_res = json.loads(raw_res) if raw_res else {}
        data["extracted_resources"] = parsed_res if isinstance(parsed_res, dict) else {}
    except json.JSONDecodeError:
        data["extracted_resources"] = {}
    data["starred"] = bool(data.get("starred", 0))
    data["collection"] = str(data.get("collection") or "")
    return data


def _merge_resources(
    base: dict[str, list[str]] | None,
    incoming: dict[str, list[str]] | None,
) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {}
    for key in ("repos", "packages", "commands", "links"):
        seen: set[str] = set()
        values: list[str] = []
        for source in (base or {}, incoming or {}):
            for item in source.get(key) or []:
                s = str(item).strip()
                if s and s.lower() not in seen:
                    seen.add(s.lower())
                    values.append(s)
        merged[key] = values[:25]
    return merged


class KnowledgeDatabase:
    """Local SQLite + FTS5 knowledge base for saved social media videos."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(media_items)").fetchall()
            }
            migrations = [
                ("applied_projects_json", "TEXT DEFAULT '[]'"),
                ("extracted_resources_json", "TEXT DEFAULT '{}'"),
                ("starred", "INTEGER NOT NULL DEFAULT 0"),
                ("collection", "TEXT DEFAULT ''"),
            ]
            for col_name, col_def in migrations:
                if col_name not in cols:
                    conn.execute(
                        f"ALTER TABLE media_items ADD COLUMN {col_name} {col_def}"
                    )

    def upsert_item(
        self,
        *,
        url: str,
        platform: str = "other",
        media_id: str | None = None,
        inbox_id: str | None = None,
        target_agent: str = "all",
        intent: str = "apply",
        uploader: str = "",
        uploader_id: str = "",
        title: str = "",
        caption: str = "",
        duration_sec: float | None = None,
        upload_date: str = "",
        view_count: int | None = None,
        like_count: int | None = None,
        video_path: str = "",
        thumbnail_path: str = "",
        transcript: str = "",
        keyframes: list[str] | None = None,
        extracted_resources: dict[str, list[str]] | None = None,
        starred: bool | None = None,
        collection: str = "",
        user_note: str = "",
        status: str = "downloaded",
    ) -> dict[str, Any]:
        now = _utc_now()
        keyframes_json = json.dumps(keyframes or [], ensure_ascii=False)
        clean_collection = collection.strip()[:64]

        with self._connect() as conn:
            existing: sqlite3.Row | None = None
            if inbox_id:
                existing = conn.execute(
                    "SELECT * FROM media_items WHERE inbox_id = ?", (inbox_id,)
                ).fetchone()
            if existing is None and media_id:
                existing = conn.execute(
                    """
                    SELECT * FROM media_items
                    WHERE platform = ? AND media_id = ? AND target_agent = ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (platform, media_id, target_agent),
                ).fetchone()

            if existing is not None:
                item_id = str(existing["id"])
                merged_note = user_note or str(existing["user_note"] or "")
                merged_inbox_id = inbox_id or existing["inbox_id"]
                merged_kf = (
                    keyframes_json
                    if keyframes
                    else str(existing["keyframes_json"] or "[]")
                )
                try:
                    existing_res = json.loads(str(existing["extracted_resources_json"] or "{}"))
                except json.JSONDecodeError:
                    existing_res = {}
                merged_res_json = json.dumps(
                    _merge_resources(existing_res, extracted_resources),
                    ensure_ascii=False,
                )
                merged_starred = (
                    int(bool(starred)) if starred is not None else int(existing["starred"] or 0)
                )
                merged_collection = clean_collection or str(existing["collection"] or "")
                conn.execute(
                    """
                    UPDATE media_items SET
                        inbox_id = ?,
                        url = ?,
                        platform = ?,
                        media_id = COALESCE(?, media_id),
                        target_agent = ?,
                        intent = ?,
                        uploader = CASE WHEN ? != '' THEN ? ELSE uploader END,
                        uploader_id = CASE WHEN ? != '' THEN ? ELSE uploader_id END,
                        title = CASE WHEN ? != '' THEN ? ELSE title END,
                        caption = CASE WHEN ? != '' THEN ? ELSE caption END,
                        duration_sec = COALESCE(?, duration_sec),
                        upload_date = CASE WHEN ? != '' THEN ? ELSE upload_date END,
                        view_count = COALESCE(?, view_count),
                        like_count = COALESCE(?, like_count),
                        video_path = CASE WHEN ? != '' THEN ? ELSE video_path END,
                        thumbnail_path = CASE WHEN ? != '' THEN ? ELSE thumbnail_path END,
                        transcript = CASE WHEN ? != '' THEN ? ELSE transcript END,
                        keyframes_json = ?,
                        extracted_resources_json = ?,
                        starred = ?,
                        collection = ?,
                        user_note = ?,
                        status = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        merged_inbox_id,
                        url,
                        platform,
                        media_id,
                        target_agent,
                        intent,
                        uploader,
                        uploader,
                        uploader_id,
                        uploader_id,
                        title,
                        title,
                        caption,
                        caption,
                        duration_sec,
                        upload_date,
                        upload_date,
                        view_count,
                        like_count,
                        video_path,
                        video_path,
                        thumbnail_path,
                        thumbnail_path,
                        transcript,
                        transcript,
                        merged_kf,
                        merged_res_json,
                        merged_starred,
                        merged_collection,
                        merged_note,
                        status,
                        now,
                        item_id,
                    ),
                )
            else:
                item_id = str(uuid.uuid4())
                res_json = json.dumps(
                    _merge_resources({}, extracted_resources), ensure_ascii=False
                )
                conn.execute(
                    """
                    INSERT INTO media_items (
                        id, inbox_id, url, platform, media_id, target_agent, intent,
                        uploader, uploader_id, title, caption, duration_sec, upload_date,
                        view_count, like_count, video_path, thumbnail_path, transcript,
                        keyframes_json, extracted_resources_json, starred, collection,
                        user_note, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item_id,
                        inbox_id,
                        url,
                        platform,
                        media_id,
                        target_agent,
                        intent,
                        uploader,
                        uploader_id,
                        title,
                        caption,
                        duration_sec,
                        upload_date,
                        view_count,
                        like_count,
                        video_path,
                        thumbnail_path,
                        transcript,
                        keyframes_json,
                        res_json,
                        int(bool(starred)) if starred is not None else 0,
                        clean_collection,
                        user_note,
                        status,
                        now,
                        now,
                    ),
                )

            row = conn.execute(
                "SELECT * FROM media_items WHERE id = ?", (item_id,)
            ).fetchone()
            assert row is not None
            return _row_to_dict(row)

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM media_items
                WHERE id = ? OR inbox_id = ? OR media_id = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (item_id, item_id, item_id),
            ).fetchone()
            return _row_to_dict(row) if row is not None else None

    def update_media_context(
        self,
        item_id: str,
        *,
        transcript: str | None = None,
        keyframes: list[str] | None = None,
        extracted_resources: dict[str, list[str]] | None = None,
    ) -> dict[str, Any] | None:
        existing = self.get_item(item_id)
        if existing is None:
            return None
        now = _utc_now()
        next_transcript = transcript if transcript is not None else str(existing.get("transcript") or "")
        next_kf = (
            json.dumps(keyframes, ensure_ascii=False)
            if keyframes is not None
            else json.dumps(existing.get("keyframes") or [], ensure_ascii=False)
        )
        merged_res = json.dumps(
            _merge_resources(existing.get("extracted_resources"), extracted_resources),
            ensure_ascii=False,
        )
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE media_items
                SET transcript = ?, keyframes_json = ?, extracted_resources_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (next_transcript, next_kf, merged_res, now, existing["id"]),
            )
            row = conn.execute(
                "SELECT * FROM media_items WHERE id = ?", (existing["id"],)
            ).fetchone()
            return _row_to_dict(row) if row is not None else None

    def save_analysis(
        self,
        item_id: str,
        *,
        summary: str,
        tags: str = "",
        key_points: str = "",
        project_applicability: str = "",
        extracted_resources: dict[str, list[str]] | None = None,
        status: str = "processed",
    ) -> dict[str, Any] | None:
        existing = self.get_item(item_id)
        if existing is None:
            return None
        now = _utc_now()
        merged_res = json.dumps(
            _merge_resources(existing.get("extracted_resources"), extracted_resources),
            ensure_ascii=False,
        )
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE media_items
                SET summary = ?, tags = ?, key_points = ?, project_applicability = ?,
                    extracted_resources_json = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    summary,
                    tags,
                    key_points,
                    project_applicability,
                    merged_res,
                    status,
                    now,
                    existing["id"],
                ),
            )
            row = conn.execute(
                "SELECT * FROM media_items WHERE id = ?", (existing["id"],)
            ).fetchone()
            return _row_to_dict(row) if row is not None else None

    def set_starred(self, item_id: str, starred: bool) -> dict[str, Any] | None:
        existing = self.get_item(item_id)
        if existing is None:
            return None
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE media_items SET starred = ?, updated_at = ? WHERE id = ?",
                (1 if starred else 0, now, existing["id"]),
            )
            row = conn.execute(
                "SELECT * FROM media_items WHERE id = ?", (existing["id"],)
            ).fetchone()
            return _row_to_dict(row) if row is not None else None

    def set_collection(self, item_id: str, collection: str) -> dict[str, Any] | None:
        existing = self.get_item(item_id)
        if existing is None:
            return None
        now = _utc_now()
        clean = collection.strip()[:64]
        with self._connect() as conn:
            conn.execute(
                "UPDATE media_items SET collection = ?, updated_at = ? WHERE id = ?",
                (clean, now, existing["id"]),
            )
            row = conn.execute(
                "SELECT * FROM media_items WHERE id = ?", (existing["id"],)
            ).fetchone()
            return _row_to_dict(row) if row is not None else None

    def list_items(
        self,
        *,
        limit: int = 20,
        status: str = "",
        platform: str = "",
        agent: str = "",
        tag: str = "",
        starred_only: bool = False,
        collection: str = "",
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        clauses: list[str] = []
        params: list[Any] = []
        if status and status != "all":
            clauses.append("status = ?")
            params.append(status)
        if platform and platform != "all":
            clauses.append("platform = ?")
            params.append(platform.lower())
        if agent and agent != "all":
            clauses.append("(target_agent = ? OR target_agent = 'all')")
            params.append(agent.lower())
        if tag:
            clauses.append("LOWER(tags) LIKE ?")
            params.append(f"%{tag.lower()}%")
        if starred_only:
            clauses.append("starred = 1")
        if collection and collection != "all":
            clauses.append("LOWER(collection) = ?")
            params.append(collection.strip().lower())

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM media_items {where} ORDER BY starred DESC, updated_at DESC LIMIT ?",
                params,
            ).fetchall()
            return [_row_to_dict(r) for r in rows]

    def search_items(
        self,
        query: str,
        *,
        platform: str = "",
        agent: str = "",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        clean_query = query.strip()
        if not clean_query:
            return self.list_items(limit=limit, platform=platform, agent=agent)
        limit = max(1, min(limit, 50))
        extra_clauses: list[str] = []
        extra_params: list[Any] = []
        if platform and platform != "all":
            extra_clauses.append("m.platform = ?")
            extra_params.append(platform.lower())
        if agent and agent != "all":
            extra_clauses.append("(m.target_agent = ? OR m.target_agent = 'all')")
            extra_params.append(agent.lower())
        extra_sql = f"AND {' AND '.join(extra_clauses)}" if extra_clauses else ""

        fts_query = _build_fts_query(clean_query)
        with self._connect() as conn:
            if fts_query:
                try:
                    rows = conn.execute(
                        f"""
                        SELECT m.*
                        FROM media_fts f
                        JOIN media_items m ON m.rowid = f.rowid
                        WHERE media_fts MATCH ? {extra_sql}
                        ORDER BY bm25(media_fts), m.updated_at DESC
                        LIMIT ?
                        """,
                        [fts_query, *extra_params, limit],
                    ).fetchall()
                    if rows:
                        return [_row_to_dict(r) for r in rows]
                except sqlite3.OperationalError:
                    pass

            like = f"%{clean_query.lower()}%"
            like_clauses = [
                "LOWER(m.uploader) LIKE ?",
                "LOWER(m.title) LIKE ?",
                "LOWER(m.caption) LIKE ?",
                "LOWER(m.transcript) LIKE ?",
                "LOWER(m.user_note) LIKE ?",
                "LOWER(m.summary) LIKE ?",
                "LOWER(m.key_points) LIKE ?",
                "LOWER(m.project_applicability) LIKE ?",
                "LOWER(m.tags) LIKE ?",
            ]
            rows = conn.execute(
                f"""
                SELECT m.* FROM media_items m
                WHERE ({' OR '.join(like_clauses)}) {extra_sql}
                ORDER BY m.updated_at DESC
                LIMIT ?
                """,
                [*([like] * len(like_clauses)), *extra_params, limit],
            ).fetchall()
            return [_row_to_dict(r) for r in rows]

    def delete_item(
        self,
        item_id: str,
        *,
        delete_files: bool = False,
    ) -> dict[str, Any] | None:
        existing = self.get_item(item_id)
        if existing is None:
            return None

        freed_bytes = 0
        files_removed = 0
        allowed_root = self.db_path.parent.resolve()
        if delete_files:
            for key in ("video_path", "thumbnail_path"):
                removed = _unlink_file(str(existing.get(key) or ""), allowed_root=allowed_root)
                if removed > 0:
                    freed_bytes += removed
                    files_removed += 1
            frame_dirs: set[Path] = set()
            for kf in existing.get("keyframes") or []:
                kf_path = Path(str(kf))
                removed = _unlink_file(str(kf_path), allowed_root=allowed_root)
                if removed > 0:
                    freed_bytes += removed
                    files_removed += 1
                    if _is_within_root(kf_path.parent, allowed_root):
                        frame_dirs.add(kf_path.parent)
            for fdir in frame_dirs:
                try:
                    if fdir.is_dir() and not any(fdir.iterdir()):
                        fdir.rmdir()
                except OSError:
                    pass

        with self._connect() as conn:
            conn.execute("DELETE FROM media_items WHERE id = ?", (existing["id"],))

        return {
            "deleted": True,
            "id": existing["id"],
            "inbox_id": existing.get("inbox_id"),
            "files_removed": files_removed,
            "freed_bytes": freed_bytes,
        }

    def cleanup_media_files(
        self,
        *,
        older_than_days: int = 30,
        only_processed: bool = True,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Remove local video/thumbnail/keyframe files while preserving SQLite knowledge notes."""
        allowed_root = self.db_path.parent.resolve()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=max(0, older_than_days))).isoformat()
        clauses = ["updated_at <= ?"]
        params: list[Any] = [cutoff]
        if only_processed:
            clauses.append("status IN ('processed', 'archived')")

        where = f"WHERE {' AND '.join(clauses)}"
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM media_items {where} ORDER BY updated_at ASC",
                params,
            ).fetchall()

            items_cleaned = 0
            files_removed = 0
            freed_bytes = 0
            frame_dirs: set[Path] = set()

            for row in rows:
                item = _row_to_dict(row)
                candidate_paths: list[str] = []
                for key in ("video_path", "thumbnail_path"):
                    val = str(item.get(key) or "")
                    if val:
                        candidate_paths.append(val)
                for kf in item.get("keyframes") or []:
                    if kf:
                        candidate_paths.append(str(kf))

                item_bytes = 0
                item_files = 0
                for p_str in candidate_paths:
                    p = Path(p_str)
                    if not p.is_file() or not _is_within_root(p, allowed_root):
                        continue
                    try:
                        size = p.stat().st_size
                    except OSError:
                        size = 0
                    if not dry_run:
                        p.unlink(missing_ok=True)
                        if p.parent.name != "videos" and _is_within_root(p.parent, allowed_root):
                            frame_dirs.add(p.parent)
                    item_bytes += size
                    item_files += 1

                if item_files > 0:
                    items_cleaned += 1
                    files_removed += item_files
                    freed_bytes += item_bytes
                    if not dry_run:
                        conn.execute(
                            """
                            UPDATE media_items
                            SET video_path = '', thumbnail_path = '', keyframes_json = '[]'
                            WHERE id = ?
                            """,
                            (item["id"],),
                        )

            if not dry_run:
                for fdir in frame_dirs:
                    try:
                        if fdir.is_dir() and not any(fdir.iterdir()):
                            fdir.rmdir()
                    except OSError:
                        pass

        return {
            "dry_run": dry_run,
            "older_than_days": max(0, older_than_days),
            "only_processed": only_processed,
            "items_cleaned": items_cleaned,
            "files_removed": files_removed,
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        }

    def purge_all_media(
        self,
        *,
        videos_dir: Path | None = None,
        frames_dir: Path | None = None,
        delete_records: bool = False,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Delete ALL cached video/keyframe/subtitle files inside the data dir, optionally resetting SQLite records."""
        allowed_root = self.db_path.parent.resolve()
        home_resolved = Path.home().resolve()
        if allowed_root == home_resolved or len(allowed_root.parts) <= 1:
            raise ValueError(f"Refusing to purge media inside unsafe root directory: {allowed_root}")

        candidate_files: set[Path] = set()
        for folder in (videos_dir, frames_dir):
            if folder is not None and folder.is_dir() and _is_within_root(folder, allowed_root):
                for child in folder.rglob("*"):
                    if child.is_file() and _is_within_root(child, allowed_root):
                        candidate_files.add(child)

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, video_path, thumbnail_path, keyframes_json FROM media_items"
            ).fetchall()
            records_count = len(rows)
            for row in rows:
                for key in ("video_path", "thumbnail_path"):
                    val = str(row[key] or "").strip()
                    if val:
                        p = Path(val)
                        if p.is_file() and _is_within_root(p, allowed_root):
                            candidate_files.add(p)
                try:
                    kfs = json.loads(row["keyframes_json"] or "[]")
                except Exception:
                    kfs = []
                for kf in kfs:
                    if kf:
                        p = Path(str(kf))
                        if p.is_file() and _is_within_root(p, allowed_root):
                            candidate_files.add(p)

            freed_bytes = 0
            files_removed = 0
            for file_path in sorted(candidate_files):
                try:
                    size = file_path.stat().st_size
                except OSError:
                    size = 0
                if not dry_run:
                    file_path.unlink(missing_ok=True)
                freed_bytes += size
                files_removed += 1

            if not dry_run:
                for folder in (videos_dir, frames_dir):
                    if folder is not None and folder.is_dir() and _is_within_root(folder, allowed_root):
                        for subdir in sorted(
                            [d for d in folder.rglob("*") if d.is_dir()],
                            key=lambda p: len(p.parts),
                            reverse=True,
                        ):
                            try:
                                if _is_within_root(subdir, allowed_root) and not any(subdir.iterdir()):
                                    subdir.rmdir()
                            except OSError:
                                pass

                if delete_records:
                    conn.execute("DELETE FROM media_items")
                else:
                    conn.execute(
                        "UPDATE media_items SET video_path = '', thumbnail_path = '', keyframes_json = '[]'"
                    )

        vacuumed = False
        if not dry_run and delete_records:
            # VACUUM must run outside an active transaction.
            with sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None) as vconn:
                vconn.execute("VACUUM")
            vacuumed = True

        return {
            "dry_run": dry_run,
            "delete_records": delete_records,
            "records_deleted": records_count if delete_records else 0,
            "records_preserved": 0 if delete_records else records_count,
            "files_removed": files_removed,
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
            "vacuumed": vacuumed,
        }

    def get_stats(
        self,
        *,
        videos_dir: Path | None = None,
        frames_dir: Path | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM media_items").fetchone()[0])
            by_status = {
                str(r["status"]): int(r["c"])
                for r in conn.execute(
                    "SELECT status, COUNT(*) AS c FROM media_items GROUP BY status"
                ).fetchall()
            }
            by_platform = {
                str(r["platform"]): int(r["c"])
                for r in conn.execute(
                    "SELECT platform, COUNT(*) AS c FROM media_items GROUP BY platform"
                ).fetchall()
            }
            by_agent = {
                str(r["target_agent"]): int(r["c"])
                for r in conn.execute(
                    "SELECT target_agent, COUNT(*) AS c FROM media_items GROUP BY target_agent"
                ).fetchall()
            }
            with_transcript = int(
                conn.execute(
                    "SELECT COUNT(*) FROM media_items WHERE TRIM(transcript) != ''"
                ).fetchone()[0]
            )
            with_summary = int(
                conn.execute(
                    "SELECT COUNT(*) FROM media_items WHERE TRIM(summary) != ''"
                ).fetchone()[0]
            )
            tag_rows = conn.execute(
                "SELECT tags FROM media_items WHERE TRIM(tags) != ''"
            ).fetchall()

        tag_counts: Counter[str] = Counter()
        for row in tag_rows:
            for raw_tag in str(row["tags"]).split(","):
                t = raw_tag.strip().lower()
                if t:
                    tag_counts[t] += 1

        db_bytes = self.db_path.stat().st_size if self.db_path.is_file() else 0
        videos_bytes = _dir_size_bytes(videos_dir)
        frames_bytes = _dir_size_bytes(frames_dir)
        total_bytes = db_bytes + videos_bytes + frames_bytes

        return {
            "total_items": total,
            "by_status": by_status,
            "by_platform": by_platform,
            "by_agent": by_agent,
            "with_transcript": with_transcript,
            "with_summary": with_summary,
            "top_tags": [{"tag": t, "count": c} for t, c in tag_counts.most_common(15)],
            "storage": {
                "db_bytes": db_bytes,
                "videos_bytes": videos_bytes,
                "frames_bytes": frames_bytes,
                "total_bytes": total_bytes,
                "total_mb": round(total_bytes / (1024 * 1024), 2),
            },
        }

    def export_markdown(
        self,
        *,
        platform: str = "all",
        agent: str = "all",
        status: str = "",
        tag: str = "",
        limit: int = 200,
        include_transcript: bool = False,
    ) -> str:
        items = self.list_items(
            limit=max(1, min(limit, 500)),
            status=status,
            platform=platform,
            agent=agent,
            tag=tag,
        )
        lines: list[str] = [
            "# send-to-agent Knowledge Base Export",
            "",
            f"- **Exported (UTC):** {_utc_now()}",
            f"- **Items:** {len(items)}",
            "",
            "---",
            "",
        ]
        for idx, item in enumerate(items, start=1):
            summary_text = str(item.get("summary") or "").strip()
            summary_first = summary_text.splitlines()[0] if summary_text else ""
            heading = (
                str(item.get("title") or "").strip()
                or summary_first
                or f"{item.get('platform', 'video')} — {item.get('media_id') or item.get('id')}"
            )
            lines.append(f"## {idx}. {heading}")
            lines.append("")
            lines.append(f"- **URL:** {item.get('url', '')}")
            lines.append(
                f"- **Platform:** `{item.get('platform', '')}` | **Agent:** `@{item.get('target_agent', 'all')}` | **Status:** `{item.get('status', '')}` | **Intent:** `{item.get('intent', '')}`"
            )
            if item.get("uploader"):
                lines.append(f"- **Uploader:** {item['uploader']}")
            if item.get("tags"):
                lines.append(f"- **Tags:** {item['tags']}")
            if item.get("user_note"):
                lines.append(f"- **User Note:** {item['user_note']}")
            lines.append("")
            if item.get("summary"):
                lines.append("### Summary")
                lines.append(str(item["summary"]).strip())
                lines.append("")
            if item.get("key_points"):
                lines.append("### Key Points")
                lines.append(str(item["key_points"]).strip())
                lines.append("")
            if item.get("project_applicability"):
                lines.append("### Project Applicability")
                lines.append(str(item["project_applicability"]).strip())
                lines.append("")
            if include_transcript and item.get("transcript"):
                lines.append("<details><summary>Transcript</summary>")
                lines.append("")
                lines.append("```text")
                lines.append(str(item["transcript"]).strip())
                lines.append("```")
                lines.append("</details>")
                lines.append("")
            lines.append("---")
            lines.append("")
        return "\n".join(lines).strip() + "\n"

    def mark_applied_to_project(
        self,
        item_id: str,
        project_name: str,
        *,
        note: str = "",
        decision: str = "applied",
    ) -> dict[str, Any] | None:
        existing = self.get_item(item_id)
        if existing is None:
            return None
        clean_project = project_name.strip()
        if not clean_project:
            return existing
        applied_list: list[dict[str, str]] = [
            entry
            for entry in (existing.get("applied_projects") or [])
            if isinstance(entry, dict)
            and str(entry.get("project", "")).strip().lower() != clean_project.lower()
        ]
        applied_list.append(
            {
                "project": clean_project,
                "decision": decision.strip().lower() or "applied",
                "note": note.strip()[:500],
                "recorded_at": _utc_now(),
            }
        )
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE media_items SET applied_projects_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(applied_list, ensure_ascii=False), now, existing["id"]),
            )
            row = conn.execute(
                "SELECT * FROM media_items WHERE id = ?", (existing["id"],)
            ).fetchone()
            return _row_to_dict(row) if row is not None else None

    def get_overview(
        self,
        *,
        limit: int = 50,
        status: str = "",
        platform: str = "all",
        agent: str = "all",
        starred_only: bool = False,
        collection: str = "",
    ) -> list[dict[str, Any]]:
        items = self.list_items(
            limit=max(1, min(limit, 200)),
            status=status,
            platform=platform,
            agent=agent,
            starred_only=starred_only,
            collection=collection,
        )
        overview: list[dict[str, Any]] = []
        for item in items:
            raw_kp = str(item.get("key_points") or "")
            highlights = [
                ln.strip().lstrip("-*•").strip()
                for ln in raw_kp.splitlines()
                if ln.strip().lstrip("-*•").strip()
            ]
            summary = str(item.get("summary") or "").strip()
            title = (
                str(item.get("title") or "").strip()
                or (summary.splitlines()[0] if summary else "")
                or str(item.get("user_note") or "").strip()
                or str(item.get("url") or "")
            )
            overview.append(
                {
                    "id": item.get("id"),
                    "inbox_id": item.get("inbox_id"),
                    "source": "local",
                    "title": title[:140],
                    "url": item.get("url"),
                    "platform": item.get("platform"),
                    "target_agent": item.get("target_agent"),
                    "intent": item.get("intent"),
                    "status": item.get("status"),
                    "starred": bool(item.get("starred", False)),
                    "collection": str(item.get("collection") or ""),
                    "uploader": item.get("uploader") or "",
                    "summary": summary,
                    "highlights": highlights[:8],
                    "project_applicability": str(item.get("project_applicability") or "").strip(),
                    "tags": item.get("tags") or "",
                    "extracted_resources": item.get("extracted_resources") or {},
                    "applied_projects": item.get("applied_projects") or [],
                    "updated_at": item.get("updated_at"),
                }
            )
        return overview

    def count_items(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM media_items").fetchone()
            return int(row["c"]) if row is not None else 0
