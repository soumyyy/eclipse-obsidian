"""
Unit tests for repository implementations
"""

import pytest
from datetime import datetime
from pathlib import Path

from src.domain.models import MemoryItem, TaskItem
from src.infrastructure.database.sqlite_repo import SQLiteMemoryRepository, SQLiteTaskRepository
from src.infrastructure.vector_db.faiss_repo import FAISSRepository


class TestSQLiteMemoryRepository:
    """Test SQLite memory repository."""

    @pytest.mark.asyncio
    async def test_memory_repository_initialization(self, sqlite_memory_repo):
        """Test repository initialization."""
        assert sqlite_memory_repo is not None
        # Test should pass without errors

    @pytest.mark.asyncio
    async def test_memory_creation_and_retrieval(self, sqlite_memory_repo):
        """Test creating and retrieving memories."""
        # Create a test memory
        memory = MemoryItem(
            id=1,
            user_id="test_user",
            content="This is a test memory",
            memory_type="note",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            tags=["test"],
            importance=0.8
        )

        # Add memory
        memory_id = await sqlite_memory_repo.add(memory)
        assert memory_id is not None

        # Retrieve memory
        retrieved = await sqlite_memory_repo.get_by_id(memory_id)
        assert retrieved is not None
        assert retrieved.user_id == "test_user"
        assert retrieved.content == "This is a test memory"
        assert retrieved.memory_type == "note"

    @pytest.mark.asyncio
    async def test_memory_search(self, sqlite_memory_repo):
        """Test memory search functionality."""
        # Add multiple memories
        memories = [
            MemoryItem(
                id=1,
                user_id="test_user",
                content="Python programming tutorial",
                memory_type="note",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                tags=["programming", "python"]
            ),
            MemoryItem(
                id=2,
                user_id="test_user",
                content="Machine learning concepts",
                memory_type="fact",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                tags=["ml", "ai"]
            ),
            MemoryItem(
                id=3,
                user_id="other_user",
                content="Web development basics",
                memory_type="note",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                tags=["web", "html"]
            )
        ]

        for memory in memories:
            await sqlite_memory_repo.add(memory)

        # Search for user memories
        user_memories = await sqlite_memory_repo.get_by_user_id("test_user")
        assert len(user_memories) == 2

        # Search by content
        python_memories = await sqlite_memory_repo.search("python", "test_user")
        assert len(python_memories) >= 1

        # Search by tags
        programming_memories = await sqlite_memory_repo.get_by_tags(["programming"], "test_user")
        assert len(programming_memories) >= 1


class TestSQLiteTaskRepository:
    """Test SQLite task repository."""

    @pytest.mark.asyncio
    async def test_task_repository_initialization(self, sqlite_task_repo):
        """Test repository initialization."""
        assert sqlite_task_repo is not None

    @pytest.mark.asyncio
    async def test_task_crud_operations(self, sqlite_task_repo):
        """Test task CRUD operations."""
        # Create a test task
        task = TaskItem(
            id=1,
            user_id="test_user",
            content="Complete unit tests",
            status="pending",
            priority="high",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            tags=["testing", "urgent"]
        )

        # Add task
        task_id = await sqlite_task_repo.add(task)
        assert task_id is not None

        # Retrieve task
        retrieved = await sqlite_task_repo.get_by_id(task_id)
        assert retrieved is not None
        assert retrieved.content == "Complete unit tests"
        assert retrieved.status == "pending"

        # Update task
        retrieved.status = "completed"
        retrieved.updated_at = datetime.utcnow()
        success = await sqlite_task_repo.update(retrieved)
        assert success

        # Verify update
        updated = await sqlite_task_repo.get_by_id(task_id)
        assert updated.status == "completed"

        # Delete task
        deleted = await sqlite_task_repo.delete(task_id)
        assert deleted

        # Verify deletion
        not_found = await sqlite_task_repo.get_by_id(task_id)
        assert not_found is None

    @pytest.mark.asyncio
    async def test_task_queries(self, sqlite_task_repo):
        """Test task query operations."""
        # Add multiple tasks
        tasks = [
            TaskItem(
                id=1,
                user_id="test_user",
                content="Write documentation",
                status="pending",
                priority="medium",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            TaskItem(
                id=2,
                user_id="test_user",
                content="Fix bugs",
                status="completed",
                priority="high",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            TaskItem(
                id=3,
                user_id="other_user",
                content="Review code",
                status="pending",
                priority="low",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
        ]

        for task in tasks:
            await sqlite_task_repo.add(task)

        # Get tasks by user
        user_tasks = await sqlite_task_repo.get_by_user_id("test_user")
        assert len(user_tasks) == 2

        # Get tasks by status
        pending_tasks = await sqlite_task_repo.get_by_status("pending", "test_user")
        assert len(pending_tasks) == 1
        assert pending_tasks[0].content == "Write documentation"

        completed_tasks = await sqlite_task_repo.get_by_status("completed", "test_user")
        assert len(completed_tasks) == 1
        assert completed_tasks[0].content == "Fix bugs"

        # Get tasks by priority
        high_priority = await sqlite_task_repo.get_by_priority("high", "test_user")
        assert len(high_priority) == 1
        assert high_priority[0].content == "Fix bugs"


class TestFAISSRepository:
    """Test FAISS repository."""

    @pytest.mark.asyncio
    async def test_faiss_repository_initialization(self, faiss_repo):
        """Test FAISS repository initialization."""
        assert faiss_repo is not None

    @pytest.mark.asyncio
    async def test_vector_operations(self, faiss_repo):
        """Test vector storage and retrieval operations."""
        # Test data
        vectors = [
            [0.1, 0.2, 0.3, 0.4],
            [0.2, 0.3, 0.4, 0.5],
            [0.8, 0.9, 0.1, 0.2]
        ]
        metadata = [
            {"id": 1, "content": "First document"},
            {"id": 2, "content": "Second document"},
            {"id": 3, "content": "Third document"}
        ]

        # Add vectors
        for i, (vector, meta) in enumerate(zip(vectors, metadata)):
            success = await faiss_repo.add_vector(vector, meta)
            assert success

        # Search similar vectors
        query_vector = [0.15, 0.25, 0.35, 0.45]
        results = await faiss_repo.search_similar(query_vector, k=2)
        assert len(results) <= 2

        # Each result should have score and metadata
        for result in results:
            assert "score" in result
            assert "metadata" in result
            assert isinstance(result["score"], float)
            assert isinstance(result["metadata"], dict)
