"""
Unit tests for service layer
"""

import pytest
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch

from src.domain.models import MemoryItem, TaskItem
from src.services.memory_service import MemoryService
from src.services.task_service import TaskService
from src.services.session_service import SessionService


class TestMemoryService:
    """Test MemoryService functionality."""

    @pytest.mark.asyncio
    async def test_memory_service_initialization(self):
        """Test MemoryService initialization."""
        service = MemoryService()
        assert service is not None

    @pytest.mark.asyncio
    async def test_add_memory(self, memory_service):
        """Test adding memory through service."""
        # Mock the repository
        memory_service.memory_repo = AsyncMock()
        memory_service.memory_repo.add.return_value = 1
        memory_service.vector_repo = AsyncMock()
        memory_service.vector_repo.add_vector.return_value = True

        result = await memory_service.add_memory(
            user_id="test_user",
            content="Test memory content",
            memory_type="note",
            tags=["test"],
            importance=0.8
        )

        assert result is not None
        memory_service.memory_repo.add.assert_called_once()
        memory_service.vector_repo.add_vector.assert_called_once()

    @pytest.mark.asyncio
    async def test_search_memories(self, memory_service):
        """Test memory search through service."""
        # Mock repositories
        memory_service.memory_repo = AsyncMock()
        memory_service.vector_repo = AsyncMock()

        # Mock vector search results
        memory_service.vector_repo.search_similar.return_value = [
            {"score": 0.9, "metadata": {"id": 1}},
            {"score": 0.8, "metadata": {"id": 2}}
        ]

        # Mock memory retrieval
        mock_memories = [
            MemoryItem(
                id=1,
                user_id="test_user",
                content="Relevant memory 1",
                memory_type="note",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            MemoryItem(
                id=2,
                user_id="test_user",
                content="Relevant memory 2",
                memory_type="fact",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
        ]
        memory_service.memory_repo.get_by_ids = AsyncMock(return_value=mock_memories)

        results = await memory_service.search_memories(
            query="test query",
            user_id="test_user",
            limit=5
        )

        assert len(results) == 2
        memory_service.vector_repo.search_similar.assert_called_once()
        memory_service.memory_repo.get_by_ids.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_user_memories(self, memory_service):
        """Test getting user memories through service."""
        # Mock repository
        memory_service.memory_repo = AsyncMock()
        mock_memories = [
            MemoryItem(
                id=1,
                user_id="test_user",
                content="User memory 1",
                memory_type="note",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
        ]
        memory_service.memory_repo.get_by_user_id.return_value = mock_memories

        results = await memory_service.get_user_memories(
            user_id="test_user",
            limit=10
        )

        assert len(results) == 1
        assert results[0].content == "User memory 1"
        memory_service.memory_repo.get_by_user_id.assert_called_once()


class TestTaskService:
    """Test TaskService functionality."""

    @pytest.mark.asyncio
    async def test_task_service_initialization(self):
        """Test TaskService initialization."""
        service = TaskService()
        assert service is not None

    @pytest.mark.asyncio
    async def test_create_task(self, task_service):
        """Test creating task through service."""
        # Mock repository
        task_service.task_repo = AsyncMock()
        task_service.task_repo.add.return_value = 1

        result = await task_service.create_task(
            user_id="test_user",
            content="Test task content",
            priority="high"
        )

        assert result is not None
        task_service.task_repo.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_tasks(self, task_service):
        """Test getting tasks through service."""
        # Mock repository
        task_service.task_repo = AsyncMock()
        mock_tasks = [
            TaskItem(
                id=1,
                user_id="test_user",
                content="Task 1",
                status="pending",
                priority="high",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            TaskItem(
                id=2,
                user_id="test_user",
                content="Task 2",
                status="completed",
                priority="medium",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
        ]
        task_service.task_repo.get_by_user_id.return_value = mock_tasks

        results = await task_service.get_tasks(
            user_id="test_user",
            status="all"
        )

        assert len(results) == 2
        task_service.task_repo.get_by_user_id.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_task_status(self, task_service):
        """Test updating task status through service."""
        # Mock repository
        task_service.task_repo = AsyncMock()
        task_service.task_repo.get_by_id.return_value = TaskItem(
            id=1,
            user_id="test_user",
            content="Test task",
            status="pending",
            priority="medium",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        task_service.task_repo.update.return_value = True

        result = await task_service.update_task_status(
            task_id=1,
            user_id="test_user",
            status="completed"
        )

        assert result is True
        task_service.task_repo.get_by_id.assert_called_once()
        task_service.task_repo.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_extract_tasks_from_message(self, task_service):
        """Test task extraction from message."""
        # Mock repository
        task_service.task_repo = AsyncMock()
        task_service.task_repo.add.return_value = 1

        # Mock LLM response for task extraction
        with patch('src.services.task_service.ChatService') as mock_chat_service:
            mock_instance = AsyncMock()
            mock_instance.process_chat_request.return_value = (
                "I found 2 tasks:\n1. Complete the project\n2. Review the code",
                [],
                [],
                [],
                []
            )
            mock_chat_service.return_value = mock_instance

            tasks = await task_service.extract_tasks_from_message(
                user_id="test_user",
                message="I need to complete the project and review the code"
            )

            # Should create tasks based on LLM response
            # Note: This test would need more detailed mocking of the extraction logic
            assert isinstance(tasks, list)


class TestSessionService:
    """Test SessionService functionality."""

    @pytest.mark.asyncio
    async def test_session_service_initialization(self):
        """Test SessionService initialization."""
        service = SessionService()
        assert service is not None

    @pytest.mark.asyncio
    async def test_create_session(self, session_service):
        """Test creating session through service."""
        # Mock repository
        session_service.redis_repo = AsyncMock()
        session_service.redis_repo.set_session_data.return_value = True

        result = await session_service.create_session(
            user_id="test_user",
            title="Test Session"
        )

        assert result is not None
        session_service.redis_repo.set_session_data.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_session_history(self, session_service):
        """Test getting session history through service."""
        # Mock repository
        session_service.redis_repo = AsyncMock()
        mock_history = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there!"}
        ]
        session_service.redis_repo.get_chat_history_cached.return_value = mock_history

        results = await session_service.get_session_history(
            user_id="test_user",
            session_id="session_123",
            limit=10
        )

        assert len(results) == 2
        assert results[0]["content"] == "Hello"
        session_service.redis_repo.get_chat_history_cached.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_session_title(self, session_service):
        """Test updating session title through service."""
        # Mock repository
        session_service.redis_repo = AsyncMock()
        session_service.redis_repo.get_session_data.return_value = {
            "id": "session_123",
            "title": "Old Title",
            "user_id": "test_user"
        }
        session_service.redis_repo.set_session_data.return_value = True

        result = await session_service.update_session_title(
            session_id="session_123",
            user_id="test_user",
            title="New Title"
        )

        assert result is True
        session_service.redis_repo.get_session_data.assert_called_once()
        session_service.redis_repo.set_session_data.assert_called_once()
