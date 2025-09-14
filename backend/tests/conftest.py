"""
Pytest configuration and fixtures for Eclipse Backend tests
"""

import pytest
import asyncio
from typing import AsyncGenerator
from pathlib import Path
import tempfile
import os
import shutil

from src.core.config import Settings
from src.core.dependencies import create_service_factory
from src.infrastructure.database.sqlite_repo import SQLiteTaskRepository, SQLiteMemoryRepository
from src.infrastructure.cache.redis_repo import RedisRepository
from src.infrastructure.vector_db.faiss_repo import FAISSRepository
from src.services.chat_service import ChatService
from src.services.memory_service import MemoryService
from src.services.task_service import TaskService
from src.services.session_service import SessionService


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def temp_dir():
    """Create a temporary directory for test files."""
    temp_path = tempfile.mkdtemp()
    yield temp_path
    shutil.rmtree(temp_path, ignore_errors=True)


@pytest.fixture(scope="session")
def test_settings():
    """Test settings with isolated databases."""
    return Settings(
        database_url="sqlite:///./test_memory.db",
        redis_url="redis://localhost:6379/1",  # Use database 1 for tests
        vector_db_path="./test_faiss_index",
        debug=True,
        api_key="test_api_key_12345"
    )


@pytest.fixture(scope="function")
async def sqlite_memory_repo(temp_dir):
    """SQLite memory repository for testing."""
    db_path = Path(temp_dir) / "test_memory.db"
    repo = SQLiteMemoryRepository(str(db_path))
    await repo.initialize()
    yield repo
    # Cleanup will be handled by temp_dir fixture


@pytest.fixture(scope="function")
async def sqlite_task_repo(temp_dir):
    """SQLite task repository for testing."""
    db_path = Path(temp_dir) / "test_tasks.db"
    repo = SQLiteTaskRepository(str(db_path))
    await repo.initialize()
    yield repo


@pytest.fixture(scope="function")
async def redis_repo(test_settings):
    """Redis repository for testing."""
    repo = RedisRepository(test_settings.redis_url)
    yield repo


@pytest.fixture(scope="function")
async def faiss_repo(temp_dir):
    """FAISS repository for testing."""
    index_path = Path(temp_dir) / "test_faiss.index"
    repo = FAISSRepository(str(index_path))
    yield repo


@pytest.fixture(scope="function")
async def memory_service(sqlite_memory_repo, faiss_repo):
    """Memory service for testing."""
    service = MemoryService()
    # Mock the repositories in the service
    service.memory_repo = sqlite_memory_repo
    service.vector_repo = faiss_repo
    yield service


@pytest.fixture(scope="function")
async def task_service(sqlite_task_repo):
    """Task service for testing."""
    service = TaskService()
    service.task_repo = sqlite_task_repo
    yield service


@pytest.fixture(scope="function")
async def session_service(redis_repo):
    """Session service for testing."""
    service = SessionService()
    service.redis_repo = redis_repo
    yield service


@pytest.fixture(scope="function")
async def chat_service(memory_service, task_service, session_service):
    """Chat service for testing."""
    service = ChatService()
    service.memory_service = memory_service
    service.task_service = task_service
    service.session_service = session_service
    yield service
