"""
Repository Interfaces for Eclipse Backend

This module defines abstract repository interfaces following the Repository pattern.
These interfaces define the contracts for data access operations.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from datetime import datetime

from .models import (
    ChatSession, ChatMessage, MemoryItem, TaskItem, TaskSuggestion,
    MemoryType, TaskStatus, TaskSuggestionStatus, MemorySearchResult
)


class IMemoryRepository(ABC):
    """Abstract interface for memory data operations."""

    @abstractmethod
    async def get_memories(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
        memory_type: Optional[MemoryType] = None
    ) -> List[MemoryItem]:
        """Get memories for a user with optional filtering."""
        pass

    @abstractmethod
    async def get_memory(self, memory_id: str, user_id: str) -> Optional[MemoryItem]:
        """Get a specific memory by ID."""
        pass

    @abstractmethod
    async def create_memory(self, memory: MemoryItem) -> str:
        """Create a new memory and return its ID."""
        pass

    @abstractmethod
    async def update_memory(self, memory_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update an existing memory."""
        pass

    @abstractmethod
    async def delete_memory(self, memory_id: str, user_id: str) -> bool:
        """Delete a memory."""
        pass

    @abstractmethod
    async def search_memories(
        self,
        user_id: str,
        query: str,
        limit: int = 20,
        memory_type: Optional[MemoryType] = None
    ) -> MemorySearchResult:
        """Search memories using text query."""
        pass


class ITaskRepository(ABC):
    """Abstract interface for task data operations."""

    @abstractmethod
    async def get_tasks(
        self,
        user_id: str,
        status: Optional[TaskStatus] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[TaskItem]:
        """Get tasks for a user with optional filtering."""
        pass

    @abstractmethod
    async def get_task(self, task_id: str, user_id: str) -> Optional[TaskItem]:
        """Get a specific task by ID."""
        pass

    @abstractmethod
    async def create_task(self, task: TaskItem) -> str:
        """Create a new task and return its ID."""
        pass

    @abstractmethod
    async def update_task(self, task_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update an existing task."""
        pass

    @abstractmethod
    async def complete_task(self, task_id: str, user_id: str) -> bool:
        """Mark a task as completed."""
        pass

    @abstractmethod
    async def delete_task(self, task_id: str, user_id: str) -> bool:
        """Delete a task."""
        pass

    @abstractmethod
    async def add_suggested_task(
        self,
        user_id: str,
        content: str,
        priority: int,
        confidence: float,
        due_text: Optional[str],
        due_ts: Optional[datetime],
        reason: Optional[str],
        source_message: Optional[str]
    ) -> str:
        """Queue a suggested task for review."""
        pass

    @abstractmethod
    async def list_task_suggestions(
        self,
        user_id: str,
        status: TaskSuggestionStatus = TaskSuggestionStatus.PENDING,
        limit: int = 50
    ) -> List[TaskSuggestion]:
        """List task suggestions for a user."""
        pass

    @abstractmethod
    async def get_task_suggestion(self, suggestion_id: str, user_id: str) -> Optional[TaskSuggestion]:
        """Fetch a specific task suggestion."""
        pass

    @abstractmethod
    async def update_task_suggestion(self, suggestion_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update suggestion status or metadata."""
        pass


class ISessionRepository(ABC):
    """Abstract interface for session data operations."""

    @abstractmethod
    async def get_sessions(self, user_id: str) -> List[ChatSession]:
        """Get all sessions for a user."""
        pass

    @abstractmethod
    async def get_session(self, session_id: str, user_id: str) -> Optional[ChatSession]:
        """Get a specific session by ID."""
        pass

    @abstractmethod
    async def create_session(self, session: ChatSession) -> str:
        """Create a new session and return its ID."""
        pass

    @abstractmethod
    async def update_session(self, session_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update an existing session."""
        pass

    @abstractmethod
    async def delete_session(self, session_id: str, user_id: str) -> bool:
        """Delete a session."""
        pass

    @abstractmethod
    async def get_session_messages(
        self,
        session_id: str,
        user_id: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[ChatMessage]:
        """Get messages for a session."""
        pass

    @abstractmethod
    async def add_message_to_session(
        self,
        session_id: str,
        user_id: str,
        message: ChatMessage
    ) -> bool:
        """Add a message to a session."""
        pass


class ICacheRepository(ABC):
    """Abstract interface for caching operations."""

    @abstractmethod
    async def get(self, key: str) -> Optional[Any]:
        """Get a value from cache."""
        pass

    @abstractmethod
    async def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        """Set a value in cache with optional TTL."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """Delete a value from cache."""
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if a key exists in cache."""
        pass

    @abstractmethod
    async def clear(self) -> bool:
        """Clear all cache entries."""
        pass

    @abstractmethod
    async def get_ttl(self, key: str) -> Optional[int]:
        """Get remaining TTL for a key."""
        pass


class IVectorRepository(ABC):
    """Abstract interface for vector search operations."""

    @abstractmethod
    async def search(
        self,
        query_vector: List[float],
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Search for similar vectors."""
        pass

    @abstractmethod
    async def add_vectors(
        self,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ) -> List[str]:
        """Add vectors to the index."""
        pass

    @abstractmethod
    async def delete_vectors(self, ids: List[str]) -> bool:
        """Delete vectors from the index."""
        pass

    @abstractmethod
    async def rebuild_index(self) -> bool:
        """Rebuild the vector index."""
        pass

    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """Get index statistics."""
        pass
