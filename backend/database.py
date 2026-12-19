from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import numpy as np


class MemoryDB:
    """SQLite persistence layer for sessions, messages, semantic memories, graph edges, and agent events."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    recalled_json TEXT NOT NULL DEFAULT '[]',
                    created_at REAL NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'fact',
                    importance REAL NOT NULL DEFAULT 0.7,
                    source_session_id TEXT,
                    embedding BLOB NOT NULL,
                    entities_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'active',
                    superseded_by TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    last_accessed_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS graph_edges (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    target TEXT NOT NULL,
                    memory_id TEXT NOT NULL,
                    weight REAL NOT NULL DEFAULT 1.0,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (memory_id) REFERENCES memories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS memory_events (
                    id TEXT PRIMARY KEY,
                    action TEXT NOT NULL,
                    memory_id TEXT,
                    detail TEXT NOT NULL,
                    session_id TEXT,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS indexed_sources (
                    source_id TEXT PRIMARY KEY,
                    mtime REAL NOT NULL,
                    indexed_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_memories_status ON memories(status, updated_at);
                CREATE INDEX IF NOT EXISTS idx_edges_memory ON graph_edges(memory_id);
                CREATE INDEX IF NOT EXISTS idx_events_created ON memory_events(created_at DESC);
                """
            )

    @staticmethod
    def _encode_vec(vec: np.ndarray) -> bytes:
        return np.asarray(vec, dtype=np.float32).tobytes()

    @staticmethod
    def _decode_vec(blob: bytes) -> np.ndarray:
        if not blob:
            return np.zeros(0, dtype=np.float32)
        return np.frombuffer(blob, dtype=np.float32).copy()

    # --- Sessions ---

    def create_session(self, title: str = "Yeni Sohbet", session_id: str | None = None) -> dict[str, Any]:
        sid = session_id or str(uuid.uuid4())
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sessions (id, title, summary, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (sid, title, "", now, now),
            )
        return self.get_session(sid)  # type: ignore[return-value]

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return dict(row) if row else None

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*, COUNT(m.id) AS message_count
                FROM sessions s
                LEFT JOIN messages m ON m.session_id = s.id
                GROUP BY s.id
                ORDER BY s.updated_at DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def update_session(self, session_id: str, title: str | None = None, summary: str | None = None) -> None:
        now = time.time()
        with self._connect() as conn:
            if title is not None and summary is not None:
                conn.execute(
                    "UPDATE sessions SET title = ?, summary = ?, updated_at = ? WHERE id = ?",
                    (title, summary, now, session_id),
                )
            elif title is not None:
                conn.execute(
                    "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                    (title, now, session_id),
                )
            elif summary is not None:
                conn.execute(
                    "UPDATE sessions SET summary = ?, updated_at = ? WHERE id = ?",
                    (summary, now, session_id),
                )
            else:
                conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))

    def delete_session(self, session_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        return cur.rowcount > 0

    # --- Messages ---

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        recalled: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        mid = str(uuid.uuid4())
        now = time.time()
        recalled_json = json.dumps(recalled or [], ensure_ascii=False)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (id, session_id, role, content, recalled_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (mid, session_id, role, content, recalled_json, now),
            )
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
        return {
            "id": mid,
            "session_id": session_id,
            "role": role,
            "content": content,
            "recalled": recalled or [],
            "created_at": now,
        }

    def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC",
                (session_id,),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["recalled"] = json.loads(item.pop("recalled_json") or "[]")
            result.append(item)
        return result

    # --- Memories ---

    def add_memory(
        self,
        content: str,
        embedding: np.ndarray,
        category: str = "fact",
        importance: float = 0.75,
        source_session_id: str | None = None,
        entities: list[str] | None = None,
        created_at: float | None = None,
        memory_id: str | None = None,
    ) -> dict[str, Any]:
        mid = memory_id or str(uuid.uuid4())
        now = created_at if created_at is not None else time.time()
        ent_list = entities or []
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO memories (
                    id, content, category, importance, source_session_id,
                    embedding, entities_json, status, superseded_by,
                    created_at, updated_at, last_accessed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', NULL, ?, ?, ?)
                """,
                (
                    mid,
                    content,
                    category,
                    float(max(0.1, min(1.0, importance))),
                    source_session_id,
                    self._encode_vec(embedding),
                    json.dumps(ent_list, ensure_ascii=False),
                    now,
                    now,
                    now,
                ),
            )
        return self.get_memory(mid)  # type: ignore[return-value]

    def _row_to_memory(self, row: sqlite3.Row, include_embedding: bool = False) -> dict[str, Any]:
        d = dict(row)
        d["entities"] = json.loads(d.pop("entities_json") or "[]")
        blob = d.pop("embedding", b"")
        if include_embedding:
            d["embedding"] = self._decode_vec(blob)
        return d

    def get_memory(self, memory_id: str, include_embedding: bool = False) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT m.*, s.title AS source_session_title
                FROM memories m
                LEFT JOIN sessions s ON s.id = m.source_session_id
                WHERE m.id = ?
                """,
                (memory_id,),
            ).fetchone()
        return self._row_to_memory(row, include_embedding=include_embedding) if row else None

    def list_memories(self, status: str | None = None, include_embedding: bool = False) -> list[dict[str, Any]]:
        query = """
            SELECT m.*, s.title AS source_session_title
            FROM memories m
            LEFT JOIN sessions s ON s.id = m.source_session_id
        """
        params: tuple[Any, ...] = ()
        if status and status != "all":
            query += " WHERE m.status = ?"
            params = (status,)
        query += " ORDER BY m.updated_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_memory(r, include_embedding=include_embedding) for r in rows]

    def supersede_memory(self, old_memory_id: str, new_memory_id: str) -> None:
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "UPDATE memories SET status = 'superseded', superseded_by = ?, updated_at = ? WHERE id = ?",
                (new_memory_id, now, old_memory_id),
            )

    def update_memory_embedding(self, memory_id: str, embedding: np.ndarray) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE memories SET embedding = ? WHERE id = ?",
                (self._encode_vec(embedding), memory_id),
            )

    def touch_memories(self, memory_ids: list[str]) -> None:
        if not memory_ids:
            return
        now = time.time()
        placeholders = ",".join("?" for _ in memory_ids)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE memories SET last_accessed_at = ? WHERE id IN ({placeholders})",
                (now, *memory_ids),
            )

    def delete_memory(self, memory_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        return cur.rowcount > 0

    # --- Graph Edges ---

    def add_graph_edges(self, memory_id: str, triples: list[dict[str, str]], weight: float = 1.0) -> None:
        if not triples:
            return
        now = time.time()
        with self._connect() as conn:
            for t in triples:
                src = str(t.get("source", "")).strip()
                rel = str(t.get("relation", "related_to")).strip() or "related_to"
                tgt = str(t.get("target", "")).strip()
                if not src or not tgt:
                    continue
                conn.execute(
                    """
                    INSERT INTO graph_edges (id, source, relation, target, memory_id, weight, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), src, rel, tgt, memory_id, weight, now),
                )

    def list_active_graph_edges(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.*, m.content AS memory_content, m.source_session_id
                FROM graph_edges e
                JOIN memories m ON m.id = e.memory_id
                WHERE m.status = 'active'
                ORDER BY e.created_at ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Memory Events ---

    def log_event(
        self,
        action: str,
        detail: str,
        memory_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        eid = str(uuid.uuid4())
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO memory_events (id, action, memory_id, detail, session_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (eid, action, memory_id, detail, session_id, now),
            )
        return {
            "id": eid,
            "action": action,
            "memory_id": memory_id,
            "detail": detail,
            "session_id": session_id,
            "created_at": now,
        }

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM memory_events ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Indexed Transcript Sources ---

    def get_indexed_source(self, source_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM indexed_sources WHERE source_id = ?",
                (source_id,),
            ).fetchone()
        return dict(row) if row else None

    def mark_indexed_source(self, source_id: str, mtime: float) -> None:
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO indexed_sources (source_id, mtime, indexed_at)
                VALUES (?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET mtime = excluded.mtime, indexed_at = excluded.indexed_at
                """,
                (source_id, mtime, now),
            )

    def clear_indexed_sources(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM indexed_sources")

    def delete_memories_by_session(self, session_id: str) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE source_session_id = ?", (session_id,))
        return cur.rowcount
