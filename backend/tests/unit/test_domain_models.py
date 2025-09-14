"""
Unit tests for domain models
"""

import pytest
from datetime import datetime
from src.domain.models import (
    ChatMessage, ChatSession, MemoryItem, TaskItem,
    ChatIn, ChatOut, TaskIn, TaskOut, MemoryCreate, MemoryUpdate
)


class TestChatMessage:
    """Test ChatMessage model."""

    def test_chat_message_creation(self):
        """Test creating a ChatMessage instance."""
        message = ChatMessage(
            role="user",
            content="Hello, world!",
            timestamp=datetime.utcnow()
        )
        assert message.role == "user"
        assert message.content == "Hello, world!"
        assert isinstance(message.timestamp, datetime)

    def test_chat_message_validation(self):
        """Test ChatMessage validation."""
        # Valid message
        message = ChatMessage(
            role="assistant",
            content="I'm doing well, thank you!",
            timestamp=datetime.utcnow()
        )
        assert message.role == "assistant"

        # Invalid role should raise error
        with pytest.raises(ValueError):
            ChatMessage(
                role="invalid_role",
                content="Test",
                timestamp=datetime.utcnow()
            )


class TestChatSession:
    """Test ChatSession model."""

    def test_chat_session_creation(self):
        """Test creating a ChatSession instance."""
        session = ChatSession(
            id="session_123",
            title="Test Chat",
            user_id="user_456",
            created_at=datetime.utcnow(),
            last_message="Hello",
            message_count=1,
            is_active=True
        )
        assert session.id == "session_123"
        assert session.title == "Test Chat"
        assert session.user_id == "user_456"
        assert session.message_count == 1
        assert session.is_active is True


class TestMemoryItem:
    """Test MemoryItem model."""

    def test_memory_item_creation(self):
        """Test creating a MemoryItem instance."""
        memory = MemoryItem(
            id=1,
            user_id="user_123",
            content="This is a test memory",
            memory_type="note",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            tags=["test"],
            importance=0.8
        )
        assert memory.id == 1
        assert memory.user_id == "user_123"
        assert memory.content == "This is a test memory"
        assert memory.memory_type == "note"
        assert memory.tags == ["test"]
        assert memory.importance == 0.8

    def test_memory_item_validation(self):
        """Test MemoryItem validation."""
        # Valid memory
        memory = MemoryItem(
            id=2,
            user_id="user_123",
            content="Valid memory content",
            memory_type="fact",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        assert memory.memory_type == "fact"

        # Invalid memory type should raise error
        with pytest.raises(ValueError):
            MemoryItem(
                id=3,
                user_id="user_123",
                content="Invalid memory",
                memory_type="invalid_type",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )


class TestTaskItem:
    """Test TaskItem model."""

    def test_task_item_creation(self):
        """Test creating a TaskItem instance."""
        task = TaskItem(
            id=1,
            user_id="user_123",
            content="Complete project documentation",
            status="pending",
            priority="high",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            due_date=None,
            tags=["work", "documentation"],
            estimated_hours=2.5
        )
        assert task.id == 1
        assert task.user_id == "user_123"
        assert task.content == "Complete project documentation"
        assert task.status == "pending"
        assert task.priority == "high"
        assert task.estimated_hours == 2.5

    def test_task_item_status_validation(self):
        """Test TaskItem status validation."""
        # Valid status
        task = TaskItem(
            id=1,
            user_id="user_123",
            content="Test task",
            status="completed",
            priority="medium",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        assert task.status == "completed"

        # Invalid status should raise error
        with pytest.raises(ValueError):
            TaskItem(
                id=2,
                user_id="user_123",
                content="Invalid task",
                status="invalid_status",
                priority="low",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )


class TestAPIRequestModels:
    """Test API request/response models."""

    def test_chat_in_creation(self):
        """Test ChatIn model creation."""
        chat_in = ChatIn(
            user_id="user_123",
            message="Hello, assistant!",
            session_id="session_456",
            make_note="Remember this conversation",
            save_fact="AI assistants are helpful",
            save_task="Review project documentation"
        )
        assert chat_in.user_id == "user_123"
        assert chat_in.message == "Hello, assistant!"
        assert chat_in.session_id == "session_456"
        assert chat_in.make_note == "Remember this conversation"

    def test_task_in_creation(self):
        """Test TaskIn model creation."""
        task_in = TaskIn(
            user_id="user_123",
            content="Review pull requests",
            priority="high",
            due_ts=1640995200  # Unix timestamp
        )
        assert task_in.user_id == "user_123"
        assert task_in.content == "Review pull requests"
        assert task_in.priority == "high"
        assert task_in.due_ts == 1640995200

    def test_memory_create_validation(self):
        """Test MemoryCreate model validation."""
        # Valid memory creation
        memory_create = MemoryCreate(
            user_id="user_123",
            content="This is a new memory",
            type="note",
            tags=["important"],
            importance=0.9
        )
        assert memory_create.user_id == "user_123"
        assert memory_create.content == "This is a new memory"
        assert memory_create.type == "note"
        assert memory_create.tags == ["important"]
        assert memory_create.importance == 0.9
