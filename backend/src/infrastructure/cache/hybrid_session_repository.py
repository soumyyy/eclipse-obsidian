"""Hybrid session repository backed by SQLite for durability and Redis for hot cache."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import orjson

from ...core.config import settings
from ...core.exceptions import DatabaseException
from ...core.logging import get_logger
from ...domain.models import ChatMessage, ChatSession, MessageRole
from ...domain.repositories import ISessionRepository
from ..database.sqlite_chat_store import SQLiteChatStore, _parse_ts

logger = get_logger(__name__)


class HybridSessionRepository(ISessionRepository):
    """Persist chat sessions/messages in SQLite while caching in Redis."""

    CACHE_MAXLEN = 1000

    def __init__(self) -> None:
        from redis import Redis

        self.store = SQLiteChatStore()
        self.redis_client = self._get_redis_client()
        self.cache_maxlen = getattr(settings.database, "chat_history_hot_length", self.CACHE_MAXLEN)

    def _get_redis_client(self):
        try:
            from clients.redis_config import get_redis_client

            return get_redis_client()
        except ImportError:
            from redis import Redis

            if settings.database.redis_url:
                return Redis.from_url(settings.database.redis_url)
            return Redis(
                host=settings.database.redis_host,
                port=settings.database.redis_port,
                db=settings.database.redis_db,
                password=settings.database.redis_password,
                decode_responses=False,
            )

    # ------------------------------------------------------------------
    # key helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _session_key(session_id: str) -> str:
        return f"eclipse:session:{session_id}"

    @staticmethod
    def _session_version_key(session_id: str) -> str:
        return f"eclipse:session:{session_id}:v"

    @staticmethod
    def _user_sessions_key(user_id: str) -> str:
        return f"eclipse:user_sessions:{user_id}"

    @staticmethod
    def _messages_key(user_id: str, session_id: str) -> str:
        return f"eclipse:chat:{user_id}:{session_id}:list"

    # ------------------------------------------------------------------
    # session methods
    # ------------------------------------------------------------------
    async def get_sessions(self, user_id: str) -> List[ChatSession]:
        sessions = await self.store.list_sessions(user_id=user_id, limit=100)
        await self._cache_sessions(user_id, sessions)
        return sessions

    async def get_session(self, session_id: str, user_id: str) -> Optional[ChatSession]:
        session = await self.store.get_session(session_id, user_id)
        if session:
            await self._cache_session(session)
        return session

    async def create_session(self, session: ChatSession) -> str:
        created = await self.store.create_session(session)
        await self._cache_session(created)
        return created.id

    async def update_session(self, session_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        updated = await self.store.update_session(session_id, user_id, updates)
        if updated:
            await self._cache_session(updated)
            return True
        return False

    async def delete_session(self, session_id: str, user_id: str) -> bool:
        deleted = await self.store.delete_session(session_id, user_id)
        if deleted:
            await self._purge_session_cache(user_id, session_id)
        return deleted

    # ------------------------------------------------------------------
    # message methods
    # ------------------------------------------------------------------
    async def get_session_messages(
        self,
        session_id: str,
        user_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> List[ChatMessage]:
        session = await self.store.get_session(session_id, user_id)
        if not session:
            return []

        messages = await self._fetch_cached_messages(session, user_id, session_id, limit, offset)
        if messages is not None:
            return messages

        before_seq = None
        if offset:
            # For compatibility: fetch more and trim in memory
            batch = await self.store.get_messages(session_id, limit=limit + offset, before_seq=None)
            messages = batch[offset:]
        else:
            messages = await self.store.get_messages(session_id, limit=limit, before_seq=None)

        await self._warm_cache(session, user_id, session_id, messages)
        return messages

    async def add_message_to_session(
        self,
        session_id: str,
        user_id: str,
        message: ChatMessage,
    ) -> bool:
        try:
            persisted, session = await self.store.append_message(session_id, user_id, message)
        except Exception as exc:
            logger.error(f"Failed to persist chat message for session {session_id}: {exc}")
            raise

        # Mutate original message object with persisted identifiers
        message.id = persisted.id
        message.seq = persisted.seq
        message.timestamp = persisted.timestamp
        message.metadata = persisted.metadata

        await self._cache_session(session)
        await self._append_cache_message(session, user_id, persisted)
        return True

    # ------------------------------------------------------------------
    # cache helpers
    # ------------------------------------------------------------------
    async def _cache_sessions(self, user_id: str, sessions: List[ChatSession]) -> None:
        loop = asyncio.get_event_loop()
        user_key = self._user_sessions_key(user_id)

        def sync_store():
            pipe = self.redis_client.pipeline()
            pipe.delete(user_key)
            for session in sessions:
                pipe.sadd(user_key, session.id)
                pipe.set(self._session_key(session.id), self._encode_session(session))
                pipe.set(self._session_version_key(session.id), session.version)
            pipe.execute()

        try:
            await loop.run_in_executor(None, sync_store)
        except Exception as exc:
            logger.warning(f"Failed to cache session list for {user_id}: {exc}")

    async def _cache_session(self, session: ChatSession) -> None:
        loop = asyncio.get_event_loop()
        user_key = self._user_sessions_key(session.user_id)
        session_key = self._session_key(session.id)
        version_key = self._session_version_key(session.id)

        def sync_store():
            pipe = self.redis_client.pipeline()
            pipe.sadd(user_key, session.id)
            pipe.set(session_key, self._encode_session(session))
            pipe.set(version_key, session.version)
            pipe.execute()

        try:
            await loop.run_in_executor(None, sync_store)
        except Exception as exc:
            logger.warning(f"Failed to cache session {session.id}: {exc}")

    async def _purge_session_cache(self, user_id: str, session_id: str) -> None:
        loop = asyncio.get_event_loop()
        keys = [
            self._session_key(session_id),
            self._session_version_key(session_id),
            self._messages_key(user_id, session_id),
        ]

        def sync_purge():
            pipe = self.redis_client.pipeline()
            for key in keys:
                pipe.delete(key)
            pipe.srem(self._user_sessions_key(user_id), session_id)
            pipe.execute()

        try:
            await loop.run_in_executor(None, sync_purge)
        except Exception as exc:
            logger.warning(f"Failed to purge cache for session {session_id}: {exc}")

    async def _append_cache_message(self, session: ChatSession, user_id: str, message: ChatMessage) -> None:
        loop = asyncio.get_event_loop()
        list_key = self._messages_key(user_id, session.id)
        version_key = self._session_version_key(session.id)
        payload = self._encode_message(session, message)

        def sync_append():
            pipe = self.redis_client.pipeline()
            pipe.rpush(list_key, payload)
            pipe.ltrim(list_key, -self.cache_maxlen, -1)
            pipe.set(version_key, session.version)
            pipe.execute()

        try:
            await loop.run_in_executor(None, sync_append)
        except Exception as exc:
            logger.warning(f"Failed to append message to cache for session {session.id}: {exc}")

    async def _warm_cache(
        self,
        session: ChatSession,
        user_id: str,
        session_id: str,
        messages: List[ChatMessage],
    ) -> None:
        loop = asyncio.get_event_loop()
        list_key = self._messages_key(user_id, session_id)
        version_key = self._session_version_key(session_id)
        payloads = [self._encode_message(session, msg) for msg in messages]

        def sync_store():
            pipe = self.redis_client.pipeline()
            pipe.delete(list_key)
            if payloads:
                pipe.rpush(list_key, *payloads)
                pipe.ltrim(list_key, -self.cache_maxlen, -1)
            pipe.set(version_key, session.version)
            pipe.execute()

        try:
            await loop.run_in_executor(None, sync_store)
        except Exception as exc:
            logger.warning(f"Failed to warm cache for session {session_id}: {exc}")

    async def _fetch_cached_messages(
        self,
        session: ChatSession,
        user_id: str,
        session_id: str,
        limit: int,
        offset: int,
    ) -> Optional[List[ChatMessage]]:
        loop = asyncio.get_event_loop()
        list_key = self._messages_key(user_id, session_id)
        version_key = self._session_version_key(session_id)

        def sync_fetch():
            cached_version = self.redis_client.get(version_key)
            if not cached_version:
                return None
            try:
                redis_version = int(cached_version)
            except (ValueError, TypeError):
                return None
            if redis_version != session.version:
                return None
            raw = self.redis_client.lrange(list_key, -limit - offset, -1)
            return raw

        raw_entries = await loop.run_in_executor(None, sync_fetch)
        if not raw_entries:
            return None

        messages = [self._decode_message(entry) for entry in raw_entries]
        messages = [m for m in messages if m is not None]
        if offset:
            messages = messages[:-offset] if offset < len(messages) else []
        return messages[-limit:]

    # ------------------------------------------------------------------
    # encoding helpers
    # ------------------------------------------------------------------
    def _encode_session(self, session: ChatSession) -> str:
        payload = {
            "id": session.id,
            "user_id": session.user_id,
            "title": session.title,
            "message_count": session.message_count,
            "last_message": session.last_message,
            "status": session.status,
            "version": session.version,
            "is_active": session.is_active,
            "created_at": (session.created_at or datetime.utcnow()).isoformat() + "Z",
            "updated_at": (session.updated_at or datetime.utcnow()).isoformat() + "Z",
        }
        return json.dumps(payload)

    def _encode_message(self, session: ChatSession, message: ChatMessage) -> str:
        payload = {
            "id": message.id,
            "seq": message.seq,
            "role": message.role.value if isinstance(message.role, MessageRole) else str(message.role),
            "content": message.content,
            "metadata": message.metadata or {
                "sources": message.sources,
                "formatted": message.formatted,
            },
            "client_message_id": message.client_message_id,
            "timestamp": (message.timestamp or datetime.utcnow()).isoformat() + "Z",
            "version": session.version,
        }
        return json.dumps(payload)

    def _decode_message(self, entry: bytes) -> Optional[ChatMessage]:
        try:
            if isinstance(entry, bytes):
                data = orjson.loads(entry)
            else:
                data = json.loads(entry)
        except Exception:
            return None

        metadata = data.get("metadata") or {}
        sources = metadata.get("sources", []) if isinstance(metadata, dict) else []
        formatted = metadata.get("formatted", False) if isinstance(metadata, dict) else False

        try:
            role = MessageRole(data.get("role", "user"))
        except Exception:
            role = MessageRole.USER

        timestamp = data.get("timestamp")
        ts = _parse_ts(timestamp) if isinstance(timestamp, str) else None

        message = ChatMessage(
            id=data.get("id"),
            role=role,
            content=data.get("content", ""),
            sources=sources,
            formatted=formatted,
            timestamp=ts or datetime.utcnow(),
            seq=data.get("seq"),
            client_message_id=data.get("client_message_id"),
            metadata=metadata if isinstance(metadata, dict) else None,
        )
        return message
