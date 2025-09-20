"""SQLite-backed persistence for chat sessions and messages."""
from __future__ import annotations

import asyncio
import json
import sqlite3
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ...core.config import settings
from ...core.exceptions import DatabaseException, NotFoundException
from ...core.logging import get_logger
from ...domain.models import ChatMessage, ChatSession, MessageRole

logger = get_logger(__name__)


def _utcnow_iso() -> str:
    return datetime.utcnow().isoformat(timespec="microseconds") + "Z"


def _parse_ts(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        if value.endswith("Z"):
            return datetime.fromisoformat(value[:-1] + "+00:00")
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class SQLiteChatStore:
    """Low-level SQLite access for chat sessions and messages."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or settings.database.sqlite_path
        self._ensure_initialized()

    # ------------------------------------------------------------------
    # connection helpers
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _ensure_initialized(self) -> None:
        try:
            with self._connect() as conn:
                cursor = conn.cursor()

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        title TEXT,
                        status TEXT NOT NULL DEFAULT 'active',
                        version INTEGER NOT NULL DEFAULT 1,
                        next_seq INTEGER NOT NULL DEFAULT 1,
                        message_count INTEGER NOT NULL DEFAULT 0,
                        last_message TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        archived_at TEXT,
                        deleted_at TEXT
                    )
                    """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chat_messages (
                        id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                        user_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        seq INTEGER NOT NULL,
                        client_message_id TEXT,
                        content TEXT NOT NULL,
                        metadata TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        deleted_at TEXT
                    )
                    """
                )

                cursor.execute(
                    """
                    CREATE UNIQUE INDEX IF NOT EXISTS uq_messages_session_seq
                    ON chat_messages(session_id, seq)
                    """
                )
                cursor.execute(
                    """
                    CREATE UNIQUE INDEX IF NOT EXISTS uq_messages_session_client_id
                    ON chat_messages(session_id, client_message_id)
                    WHERE client_message_id IS NOT NULL
                    """
                )
                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_messages_session_seq_desc
                    ON chat_messages(session_id, seq DESC)
                    """
                )
                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_sessions_user_updated
                    ON sessions(user_id, updated_at DESC)
                    """
                )

                # Ensure new columns exist for forward compatibility
                session_columns = {
                    row[1]
                    for row in cursor.execute("PRAGMA table_info('sessions')").fetchall()
                }
                session_alter_statements = []
                if "status" not in session_columns:
                    session_alter_statements.append("ALTER TABLE sessions ADD COLUMN status TEXT NOT NULL DEFAULT 'active'")
                if "version" not in session_columns:
                    session_alter_statements.append("ALTER TABLE sessions ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
                if "next_seq" not in session_columns:
                    session_alter_statements.append("ALTER TABLE sessions ADD COLUMN next_seq INTEGER NOT NULL DEFAULT 1")
                if "message_count" not in session_columns:
                    session_alter_statements.append("ALTER TABLE sessions ADD COLUMN message_count INTEGER NOT NULL DEFAULT 0")
                if "last_message" not in session_columns:
                    session_alter_statements.append("ALTER TABLE sessions ADD COLUMN last_message TEXT")
                if "archived_at" not in session_columns:
                    session_alter_statements.append("ALTER TABLE sessions ADD COLUMN archived_at TEXT")
                if "deleted_at" not in session_columns:
                    session_alter_statements.append("ALTER TABLE sessions ADD COLUMN deleted_at TEXT")
                for statement in session_alter_statements:
                    try:
                        cursor.execute(statement)
                    except sqlite3.OperationalError:
                        pass

                message_columns = {
                    row[1]
                    for row in cursor.execute("PRAGMA table_info('chat_messages')").fetchall()
                }
                message_alter_statements = []
                if "client_message_id" not in message_columns:
                    message_alter_statements.append("ALTER TABLE chat_messages ADD COLUMN client_message_id TEXT")
                if "metadata" not in message_columns:
                    message_alter_statements.append("ALTER TABLE chat_messages ADD COLUMN metadata TEXT")
                if "deleted_at" not in message_columns:
                    message_alter_statements.append("ALTER TABLE chat_messages ADD COLUMN deleted_at TEXT")
                for statement in message_alter_statements:
                    try:
                        cursor.execute(statement)
                    except sqlite3.OperationalError:
                        pass
        except Exception as exc:
            logger.error(f"Failed to initialise chat store: {exc}")
            raise DatabaseException(f"Failed to initialise chat store: {exc}")

    # ------------------------------------------------------------------
    # mapping helpers
    # ------------------------------------------------------------------
    def _row_to_session(self, row: sqlite3.Row) -> ChatSession:
        session = ChatSession(
            id=row["id"],
            user_id=row["user_id"],
            title=row["title"],
            last_message=row["last_message"],
            message_count=row["message_count"],
            is_active=row["status"] == "active",
            status=row["status"],
            version=row["version"],
            created_at=_parse_ts(row["created_at"]) or datetime.utcnow(),
            updated_at=_parse_ts(row["updated_at"]) or datetime.utcnow(),
            archived_at=_parse_ts(row["archived_at"]),
            deleted_at=_parse_ts(row["deleted_at"]),
        )
        return session

    def _row_to_message(self, row: sqlite3.Row) -> ChatMessage:
        metadata = None
        if row["metadata"]:
            try:
                metadata = json.loads(row["metadata"])
            except json.JSONDecodeError:
                metadata = None

        sources = []
        formatted = False
        if isinstance(metadata, dict):
            sources = metadata.get("sources", []) or []
            formatted = bool(metadata.get("formatted", False))

        message = ChatMessage(
            id=row["id"],
            role=MessageRole(row["role"]),
            content=row["content"],
            sources=sources,
            formatted=formatted,
            timestamp=_parse_ts(row["created_at"]) or datetime.utcnow(),
            seq=row["seq"],
            client_message_id=row["client_message_id"],
            metadata=metadata,
        )
        return message

    # ------------------------------------------------------------------
    # session operations
    # ------------------------------------------------------------------
    async def create_session(self, session: ChatSession) -> ChatSession:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._create_session_sync, session)

    def _create_session_sync(self, session: ChatSession) -> ChatSession:
        now = _utcnow_iso()
        payload = (
            session.id,
            session.user_id,
            session.title,
            session.status,
            session.version,
            1,
            session.message_count,
            session.last_message,
            now,
            now,
            None,
            None,
        )
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO sessions (
                        id, user_id, title, status, version, next_seq, message_count,
                        last_message, created_at, updated_at, archived_at, deleted_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    payload,
                )
                row = conn.execute(
                    "SELECT * FROM sessions WHERE id = ?",
                    (session.id,),
                ).fetchone()
                return self._row_to_session(row)
        except sqlite3.IntegrityError as exc:
            logger.error(f"Session creation failed: {exc}")
            raise DatabaseException(f"Session creation failed: {exc}")

    async def get_session(self, session_id: str, user_id: str) -> Optional[ChatSession]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._get_session_sync, session_id, user_id)

    def _get_session_sync(self, session_id: str, user_id: str) -> Optional[ChatSession]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            ).fetchone()
            if not row:
                return None
            return self._row_to_session(row)

    async def list_sessions(self, user_id: str, limit: int = 100) -> List[ChatSession]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._list_sessions_sync, user_id, limit)

    def _list_sessions_sync(self, user_id: str, limit: int) -> List[ChatSession]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM sessions
                WHERE user_id = ? AND (status != 'deleted' OR status IS NULL)
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
            return [self._row_to_session(row) for row in rows]

    async def update_session(self, session_id: str, user_id: str, updates: Dict[str, Any]) -> Optional[ChatSession]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._update_session_sync, session_id, user_id, updates)

    def _update_session_sync(self, session_id: str, user_id: str, updates: Dict[str, Any]) -> Optional[ChatSession]:
        if not updates:
            return self._get_session_sync(session_id, user_id)

        allowed = {
            "title": "title",
            "status": "status",
            "archived_at": "archived_at",
            "deleted_at": "deleted_at",
            "last_message": "last_message",
            "message_count": "message_count",
        }
        set_clauses: List[str] = []
        params: List[Any] = []
        for key, column in allowed.items():
            if key in updates:
                value = updates[key]
                if isinstance(value, datetime):
                    value = value.isoformat(timespec="microseconds") + "Z"
                set_clauses.append(f"{column} = ?")
                params.append(value)

        if not set_clauses:
            return self._get_session_sync(session_id, user_id)

        now = _utcnow_iso()
        set_clauses.append("updated_at = ?")
        params.append(now)
        set_clauses.append("version = version + 1")

        params.extend([session_id, user_id])

        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE sessions SET {', '.join(set_clauses)} WHERE id = ? AND user_id = ?",
                tuple(params),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            return self._row_to_session(row)

    async def delete_session(self, session_id: str, user_id: str) -> bool:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._delete_session_sync, session_id, user_id)

    def _delete_session_sync(self, session_id: str, user_id: str) -> bool:
        now = _utcnow_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE sessions
                SET status = 'deleted', deleted_at = ?, updated_at = ?, version = version + 1
                WHERE id = ? AND user_id = ?
                """,
                (now, now, session_id, user_id),
            )
            if cursor.rowcount == 0:
                return False
            conn.execute(
                "DELETE FROM chat_messages WHERE session_id = ?",
                (session_id,),
            )
            return True

    # ------------------------------------------------------------------
    # message operations
    # ------------------------------------------------------------------
    async def append_message(self, session_id: str, user_id: str, message: ChatMessage) -> Tuple[ChatMessage, ChatSession]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._append_message_sync, session_id, user_id, message)

    def _append_message_sync(self, session_id: str, user_id: str, message: ChatMessage) -> Tuple[ChatMessage, ChatSession]:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            session_row = conn.execute(
                "SELECT * FROM sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            ).fetchone()
            if not session_row:
                raise NotFoundException(f"Session {session_id} not found for user {user_id}")
            if session_row["status"] == "deleted":
                raise DatabaseException("Cannot write to deleted session")

            if message.client_message_id:
                duplicate = conn.execute(
                    """
                    SELECT * FROM chat_messages WHERE session_id = ? AND client_message_id = ?
                    """,
                    (session_id, message.client_message_id),
                ).fetchone()
                if duplicate:
                    persisted = self._row_to_message(duplicate)
                    session = self._row_to_session(session_row)
                    conn.execute("COMMIT")
                    return persisted, session

            seq = session_row["next_seq"]
            message_id = message.id or uuid.uuid4().hex
            created_at = (message.timestamp or datetime.utcnow()).isoformat(timespec="microseconds") + "Z"
            metadata = message.metadata or {
                "sources": message.sources,
                "formatted": message.formatted,
            }
            metadata_json = json.dumps(metadata) if metadata is not None else None

            conn.execute(
                """
                INSERT INTO chat_messages (
                    id, session_id, user_id, role, seq, client_message_id,
                    content, metadata, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    session_id,
                    user_id,
                    message.role.value if isinstance(message.role, MessageRole) else str(message.role),
                    seq,
                    message.client_message_id,
                    message.content,
                    metadata_json,
                    created_at,
                    created_at,
                ),
            )

            new_version = session_row["version"] + 1
            conn.execute(
                """
                UPDATE sessions
                SET next_seq = ?,
                    message_count = message_count + 1,
                    last_message = ?,
                    updated_at = ?,
                    version = ?
                WHERE id = ?
                """,
                (
                    seq + 1,
                    message.content[:500],
                    created_at,
                    new_version,
                    session_id,
                ),
            )
            conn.execute("COMMIT")

            persisted_row = conn.execute(
                "SELECT * FROM chat_messages WHERE id = ?",
                (message_id,),
            ).fetchone()
            session_row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()

            persisted = self._row_to_message(persisted_row)
            session = self._row_to_session(session_row)
            return persisted, session

    async def get_messages(
        self,
        session_id: str,
        limit: int = 100,
        before_seq: Optional[int] = None,
    ) -> List[ChatMessage]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._get_messages_sync, session_id, limit, before_seq)

    def _get_messages_sync(
        self,
        session_id: str,
        limit: int,
        before_seq: Optional[int],
    ) -> List[ChatMessage]:
        params: List[Any] = [session_id]
        query = """
            SELECT * FROM chat_messages
            WHERE session_id = ? AND deleted_at IS NULL
        """
        if before_seq is not None:
            query += " AND seq < ?"
            params.append(before_seq)
        query += " ORDER BY seq DESC LIMIT ?"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
            messages = [self._row_to_message(row) for row in rows]
            messages.reverse()
            return messages
