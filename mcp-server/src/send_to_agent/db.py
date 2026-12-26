"""Local SQLite + FTS5 knowledge base for multi-platform, multi-agent media items."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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
    return data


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
        user_note: str = "",
        status: str = "downloaded",
    ) -> dict[str, Any]:
        now = _utc_now()
        keyframes_json = json.dumps(keyframes or [], ensure_ascii=False)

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
                        merged_note,
                        status,
                        now,
                        item_id,
                    ),
                )
            else:
                item_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO media_items (
                        id, inbox_id, url, platform, media_id, target_agent, intent,
                        uploader, uploader_id, title, caption, duration_sec, upload_date,
                        view_count, like_count, video_path, thumbnail_path, transcript,
                        keyframes_json, user_note, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        with self._connect() as conn:
            conn.execute(
                "UPDATE media_items SET transcript = ?, keyframes_json = ?, updated_at = ? WHERE id = ?",
                (next_transcript, next_kf, now, existing["id"]),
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
        status: str = "processed",
    ) -> dict[str, Any] | None:
        existing = self.get_item(item_id)
        if existing is None:
            return None
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE media_items
                SET summary = ?, tags = ?, key_points = ?, project_applicability = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (summary, tags, key_points, project_applicability, status, now, existing["id"]),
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
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 100))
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

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM media_items {where} ORDER BY updated_at DESC LIMIT ?",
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

        with self._connect() as conn:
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
                    [clean_query, *extra_params, limit],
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

    def count_items(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM media_items").fetchone()
            return int(row["c"]) if row is not None else 0
