"""
Redis Repository Implementations

This module provides concrete implementations of repository interfaces
using Redis as the underlying data store for sessions and caching.
"""

import json
import orjson
from typing import List, Optional, Dict, Any
from datetime import datetime
import asyncio

from ...core.config import settings
from ...core.exceptions import DatabaseException, CacheException
from ...core.logging import get_logger
from ...domain.repositories import ISessionRepository, ICacheRepository
from ...domain.models import ChatSession, ChatMessage

logger = get_logger(__name__)


class RedisSessionRepository(ISessionRepository):
    """
    Redis implementation of the session repository interface.

    Handles all session-related operations using Redis.
    """

    def __init__(self):
        """Initialize the Redis session repository."""
        self.redis_client = self._get_redis_client()

    def _get_redis_client(self):
        """Get Redis client based on configuration."""
        try:
            # Import here to avoid circular imports
            from clients.redis_config import get_redis_client
            return get_redis_client()
        except ImportError:
            # Fallback if the old client is not available
            import redis

            if settings.database.redis_url:
                return redis.from_url(settings.database.redis_url)
            else:
                return redis.Redis(
                    host=settings.database.redis_host,
                    port=settings.database.redis_port,
                    db=settings.database.redis_db,
                    password=settings.database.redis_password,
                    decode_responses=True
                )

    def _session_to_model(self, session_data: Dict[str, Any]) -> ChatSession:
        """Convert session data dict to ChatSession model."""
        return ChatSession(
            id=session_data.get("id", ""),
            user_id=session_data.get("user_id", ""),
            title=session_data.get("title", "New Chat"),
            last_message=session_data.get("last_message"),
            message_count=session_data.get("message_count", 0),
            is_active=session_data.get("is_active", True),
            created_at=datetime.fromisoformat(session_data["created_at"].replace('Z', '+00:00')) if session_data.get("created_at") else datetime.utcnow(),
            updated_at=datetime.fromisoformat(session_data["updated_at"].replace('Z', '+00:00')) if session_data.get("updated_at") else datetime.utcnow()
        )

    def _model_to_dict(self, session: ChatSession) -> Dict[str, Any]:
        """Convert ChatSession model to dict for Redis storage."""
        return {
            "id": session.id,
            "user_id": session.user_id,
            "title": session.title,
            "last_message": session.last_message,
            "message_count": session.message_count,
            "is_active": session.is_active,
            "created_at": session.created_at.isoformat().replace('+00:00', 'Z'),
            "updated_at": session.updated_at.isoformat().replace('+00:00', 'Z')
        }

    def _message_to_dict(self, message: ChatMessage) -> Dict[str, Any]:
        """Convert ChatMessage to dict for Redis storage."""
        return {
            "role": message.role.value,
            "content": message.content,
            "sources": message.sources,
            "formatted": message.formatted,
            "timestamp": message.timestamp.isoformat().replace('+00:00', 'Z') if message.timestamp else None
        }

    def _dict_to_message(self, message_data: Dict[str, Any]) -> ChatMessage:
        """Convert dict to ChatMessage."""
        from ...domain.models import MessageRole

        return ChatMessage(
            role=MessageRole(message_data["role"]),
            content=message_data["content"],
            sources=message_data.get("sources", []),
            formatted=message_data.get("formatted", False),
            timestamp=datetime.fromisoformat(message_data["timestamp"].replace('Z', '+00:00')) if message_data.get("timestamp") else None
        )

    @staticmethod
    def _safe_loads(data: Any) -> Dict[str, Any]:
        """Parse JSON from Redis regardless of decode_responses setting."""
        try:
            if isinstance(data, (bytes, bytearray, memoryview)):
                return orjson.loads(data)
            if isinstance(data, str):
                return json.loads(data)
            # Fallback attempt
            return orjson.loads(data)
        except Exception:
            return {}

    async def get_sessions(self, user_id: str) -> List[ChatSession]:
        """Get all sessions for a user."""
        try:
            loop = asyncio.get_event_loop()

            # Get session IDs from user's session set
            user_sessions_key = f"eclipse:user_sessions:{user_id}"
            session_ids = await loop.run_in_executor(
                None,
                self.redis_client.smembers,
                user_sessions_key
            )

            sessions = []
            # Build keys and fetch in one round-trip using MGET for efficiency
            session_ids_list = [sid.decode() if isinstance(sid, bytes) else sid for sid in session_ids]
            keys = [f"eclipse:session:{sid}" for sid in session_ids_list]

            if keys:
                values = await loop.run_in_executor(
                    None,
                    self.redis_client.mget,
                    keys
                )
                for raw in values:
                    if not raw:
                        continue
                    try:
                        data = orjson.loads(raw)
                        # Sanity check user ownership
                        if data.get("user_id") == user_id:
                            sessions.append(self._session_to_model(data))
                    except Exception:
                        continue

            # Sort sessions by updated_at desc for consistent UI ordering
            sessions.sort(key=lambda s: s.updated_at, reverse=True)
            return sessions

        except Exception as e:
            logger.error(f"Failed to get sessions for user {user_id}: {e}")
            raise DatabaseException(f"Failed to retrieve sessions: {e}")

    async def get_session(self, session_id: str, user_id: str) -> Optional[ChatSession]:
        """Get a specific session by ID."""
        try:
            loop = asyncio.get_event_loop()
            session_data = await loop.run_in_executor(
                None,
                self._get_session_data_sync,
                session_id
            )

            if session_data and session_data.get("user_id") == user_id:
                return self._session_to_model(session_data)

            return None

        except Exception as e:
            logger.error(f"Failed to get session {session_id}: {e}")
            raise DatabaseException(f"Failed to retrieve session: {e}")

    async def create_session(self, session: ChatSession) -> str:
        """Create a new session and return its ID."""
        try:
            loop = asyncio.get_event_loop()

            # Store session data
            session_key = f"eclipse:session:{session.id}"
            session_data = self._model_to_dict(session)

            await loop.run_in_executor(
                None,
                lambda: self.redis_client.set(
                    session_key,
                    orjson.dumps(session_data).decode()
                )
            )

            # Add to user's session set
            user_sessions_key = f"eclipse:user_sessions:{session.user_id}"
            await loop.run_in_executor(
                None,
                self.redis_client.sadd,
                user_sessions_key,
                session.id
            )

            logger.info(f"Created session {session.id} for user {session.user_id}")
            return session.id

        except Exception as e:
            logger.error(f"Failed to create session: {e}")
            raise DatabaseException(f"Failed to create session: {e}")

    async def update_session(self, session_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update an existing session."""
        try:
            loop = asyncio.get_event_loop()

            # Get current session data
            session_data = await loop.run_in_executor(
                None,
                self._get_session_data_sync,
                session_id
            )

            if not session_data or session_data.get("user_id") != user_id:
                return False

            # Apply updates
            session_data.update(updates)
            session_data["updated_at"] = datetime.utcnow().isoformat().replace('+00:00', 'Z')

            # Store updated data
            session_key = f"eclipse:session:{session_id}"
            await loop.run_in_executor(
                None,
                lambda: self.redis_client.set(
                    session_key,
                    orjson.dumps(session_data).decode()
                )
            )

            logger.info(f"Updated session {session_id} for user {user_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to update session {session_id}: {e}")
            raise DatabaseException(f"Failed to update session: {e}")

    async def delete_session(self, session_id: str, user_id: str) -> bool:
        """Delete a session."""
        try:
            loop = asyncio.get_event_loop()

            # Get session data to verify ownership
            session_data = await loop.run_in_executor(
                None,
                self._get_session_data_sync,
                session_id
            )

            if not session_data or session_data.get("user_id") != user_id:
                return False

            # Delete session data
            session_key = f"eclipse:session:{session_id}"
            await loop.run_in_executor(
                None,
                self.redis_client.delete,
                session_key
            )

            # Remove from user's session set
            user_sessions_key = f"eclipse:user_sessions:{user_id}"
            await loop.run_in_executor(
                None,
                self.redis_client.srem,
                user_sessions_key,
                session_id
            )

            logger.info(f"Deleted session {session_id} for user {user_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete session {session_id}: {e}")
            raise DatabaseException(f"Failed to delete session: {e}")

    async def get_session_messages(
        self,
        session_id: str,
        user_id: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[ChatMessage]:
        """Get messages for a session."""
        try:
            loop = asyncio.get_event_loop()

            # Verify session ownership
            session_data = await loop.run_in_executor(
                None,
                self._get_session_data_sync,
                session_id
            )

            if not session_data or session_data.get("user_id") != user_id:
                return []

            # Get messages from chat history
            chat_history_key = f"eclipse:chat:{user_id}:{session_id}"
            messages_data = await loop.run_in_executor(
                None,
                self.redis_client.lrange,
                chat_history_key,
                offset,
                offset + limit - 1
            )

            messages = []
            for message_json in messages_data:
                try:
                    message_data = self._safe_loads(message_json)
                    if message_data:
                        messages.append(self._dict_to_message(message_data))
                except Exception as e:
                    logger.warning(f"Failed to parse message in session {session_id}: {e}")
                    continue

            return messages

        except Exception as e:
            logger.error(f"Failed to get messages for session {session_id}: {e}")
            raise DatabaseException(f"Failed to retrieve messages: {e}")

    async def add_message_to_session(
        self,
        session_id: str,
        user_id: str,
        message: ChatMessage
    ) -> bool:
        """Add a message to a session."""
        loop = asyncio.get_event_loop()

        try:
            session_data = await loop.run_in_executor(
                None,
                self._get_session_data_sync,
                session_id
            )

            if not session_data:
                session_data = {
                    "id": session_id,
                    "user_id": user_id,
                    "title": "New Chat",
                    "last_message": None,
                    "message_count": 0,
                    "is_active": True,
                    "created_at": datetime.utcnow().isoformat().replace('+00:00', 'Z'),
                    "updated_at": datetime.utcnow().isoformat().replace('+00:00', 'Z')
                }
            elif session_data.get("user_id") != user_id:
                return False

            user_sessions_key = f"eclipse:user_sessions:{user_id}"
            await loop.run_in_executor(
                None,
                self.redis_client.sadd,
                user_sessions_key,
                session_id
            )

            chat_history_key = f"eclipse:chat:{user_id}:{session_id}"
            message_data = self._message_to_dict(message)
            await loop.run_in_executor(
                None,
                self.redis_client.rpush,
                chat_history_key,
                orjson.dumps(message_data).decode()
            )

            try:
                message_count = int(session_data.get("message_count", 0))
            except Exception:
                message_count = 0

            session_data["message_count"] = message_count + 1
            session_data["last_message"] = message.content[:100] if len(message.content) > 100 else message.content
            session_data["updated_at"] = datetime.utcnow().isoformat().replace('+00:00', 'Z')

            session_key = f"eclipse:session:{session_id}"
            await loop.run_in_executor(
                None,
                lambda: self.redis_client.set(
                    session_key,
                    orjson.dumps(session_data).decode()
                )
            )

            logger.debug(f"Added message to session {session_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to add message to session {session_id}: {e}")
            raise DatabaseException(f"Failed to add message: {e}")

    # Synchronous helper methods
    def _get_session_data_sync(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session data synchronously."""
        try:
            session_key = f"eclipse:session:{session_id}"
            data = self.redis_client.get(session_key)

            if data:
                try:
                    return orjson.loads(data) if isinstance(data, (bytes, bytearray, memoryview)) else json.loads(data)
                except Exception as e:
                    logger.warning(f"Failed to parse session data for {session_id}: {e}")
                    return None
            return None
        except Exception as e:
            logger.error(f"Failed to get session data for {session_id}: {e}")
            return None


class RedisCacheRepository(ICacheRepository):
    """
    Redis implementation of the cache repository interface.

    Provides caching functionality using Redis.
    """

    def __init__(self):
        """Initialize the Redis cache repository."""
        self.redis_client = self._get_redis_client()

    def _get_redis_client(self):
        """Get Redis client based on configuration."""
        try:
            # Import here to avoid circular imports
            from clients.redis_config import get_redis_client
            return get_redis_client()
        except ImportError:
            # Fallback if the old client is not available
            import redis

            if settings.database.redis_url:
                return redis.from_url(settings.database.redis_url)
            else:
                return redis.Redis(
                    host=settings.database.redis_host,
                    port=settings.database.redis_port,
                    db=settings.database.redis_db,
                    password=settings.database.redis_password,
                    decode_responses=True
                )

    async def get(self, key: str) -> Optional[Any]:
        """Get a value from cache."""
        try:
            loop = asyncio.get_event_loop()
            data = await loop.run_in_executor(
                None,
                self.redis_client.get,
                key
            )

            if data:
                try:
                    return orjson.loads(data) if isinstance(data, (bytes, bytearray, memoryview)) else json.loads(data)
                except Exception as e:
                    logger.warning(f"Failed to parse cache key {key}: {e}")
                    return None
            return None

        except Exception as e:
            logger.error(f"Failed to get cache key {key}: {e}")
            raise CacheException(f"Failed to retrieve from cache: {e}")

    async def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        """Set a value in cache with optional TTL."""
        try:
            loop = asyncio.get_event_loop()

            # Use default TTL if not specified
            if ttl_seconds is None:
                ttl_seconds = settings.database.chat_cache_ttl_seconds

            success = await loop.run_in_executor(
                None,
                self.redis_client.set,
                key,
                orjson.dumps(value).decode(),
                ex=ttl_seconds
            )

            return bool(success)

        except Exception as e:
            logger.error(f"Failed to set cache key {key}: {e}")
            raise CacheException(f"Failed to store in cache: {e}")

    async def delete(self, key: str) -> bool:
        """Delete a value from cache."""
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self.redis_client.delete,
                key
            )

            return result > 0

        except Exception as e:
            logger.error(f"Failed to delete cache key {key}: {e}")
            raise CacheException(f"Failed to delete from cache: {e}")

    async def exists(self, key: str) -> bool:
        """Check if a key exists in cache."""
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self.redis_client.exists,
                key
            )

            return result > 0

        except Exception as e:
            logger.error(f"Failed to check cache key {key}: {e}")
            raise CacheException(f"Failed to check cache: {e}")

    async def clear(self) -> bool:
        """Clear all cache entries."""
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self.redis_client.flushdb
            )

            return result == "OK"

        except Exception as e:
            logger.error("Failed to clear cache: {e}")
            raise CacheException(f"Failed to clear cache: {e}")

    async def get_ttl(self, key: str) -> Optional[int]:
        """Get remaining TTL for a key."""
        try:
            loop = asyncio.get_event_loop()
            ttl = await loop.run_in_executor(
                None,
                self.redis_client.ttl,
                key
            )

            return ttl if ttl > 0 else None

        except Exception as e:
            logger.error(f"Failed to get TTL for cache key {key}: {e}")
            raise CacheException(f"Failed to get TTL: {e}")
