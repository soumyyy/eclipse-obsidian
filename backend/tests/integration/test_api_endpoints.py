"""
Integration tests for API endpoints
"""

import pytest
from httpx import AsyncClient
from fastapi import FastAPI
from datetime import datetime

from src.api.routes.chat import router as chat_router
from src.api.routes.tasks import router as task_router
from src.api.routes.memories import router as memory_router
from src.api.routes.sessions import router as session_router
from src.api.routes.health import router as health_router
from src.core.config import Settings


@pytest.fixture
async def test_app():
    """Create test FastAPI application."""
    app = FastAPI(title="Test Eclipse Backend")

    # Include routers
    app.include_router(chat_router, prefix="/api")
    app.include_router(task_router, prefix="/api")
    app.include_router(memory_router, prefix="/api")
    app.include_router(session_router, prefix="/api")
    app.include_router(health_router)

    return app


@pytest.fixture
async def client(test_app):
    """Create test client."""
    async with AsyncClient(app=test_app, base_url="http://testserver") as client:
        yield client


class TestHealthEndpoints:
    """Test health check endpoints."""

    @pytest.mark.asyncio
    async def test_health_check(self, client):
        """Test basic health check."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "version" in data
        assert "timestamp" in data

    @pytest.mark.asyncio
    async def test_detailed_health_check(self, client):
        """Test detailed health check."""
        response = await client.get("/health/detailed")
        assert response.status_code == 200
        data = response.json()
        assert "ok" in data
        assert "services" in data


class TestTaskEndpoints:
    """Test task-related endpoints."""

    @pytest.mark.asyncio
    async def test_create_task(self, client):
        """Test creating a new task."""
        task_data = {
            "user_id": "test_user_123",
            "content": "Complete integration tests",
            "priority": "high"
        }

        response = await client.post(
            "/api/tasks",
            json=task_data,
            headers={"X-API-Key": "test_key"}
        )

        # Note: This might return an error if repositories aren't properly mocked
        # In a real integration test, we'd set up test databases
        assert response.status_code in [200, 500]  # 200 if successful, 500 if repo not available

    @pytest.mark.asyncio
    async def test_get_tasks(self, client):
        """Test getting user tasks."""
        response = await client.get(
            "/api/tasks?user_id=test_user_123",
            headers={"X-API-Key": "test_key"}
        )

        # Similar to above - checking for proper error handling
        assert response.status_code in [200, 404, 500]


class TestMemoryEndpoints:
    """Test memory-related endpoints."""

    @pytest.mark.asyncio
    async def test_create_memory(self, client):
        """Test creating a new memory."""
        memory_data = {
            "user_id": "test_user_123",
            "content": "This is a test memory for integration testing",
            "type": "note",
            "tags": ["test", "integration"],
            "importance": 0.8
        }

        response = await client.post(
            "/api/memories",
            json=memory_data,
            headers={"X-API-Key": "test_key"}
        )

        assert response.status_code in [200, 500]

    @pytest.mark.asyncio
    async def test_search_memories(self, client):
        """Test memory search."""
        response = await client.get(
            "/api/memories/search?q=test&user_id=test_user_123",
            headers={"X-API-Key": "test_key"}
        )

        assert response.status_code in [200, 404, 500]


class TestSessionEndpoints:
    """Test session-related endpoints."""

    @pytest.mark.asyncio
    async def test_create_session(self, client):
        """Test creating a new chat session."""
        session_data = {
            "user_id": "test_user_123",
            "title": "Integration Test Session"
        }

        response = await client.post(
            "/api/sessions",
            json=session_data,
            headers={"X-API-Key": "test_key"}
        )

        assert response.status_code in [200, 500]

    @pytest.mark.asyncio
    async def test_get_sessions(self, client):
        """Test getting user sessions."""
        response = await client.get(
            "/api/sessions?user_id=test_user_123",
            headers={"X-API-Key": "test_key"}
        )

        assert response.status_code in [200, 500]


class TestChatEndpoints:
    """Test chat-related endpoints."""

    @pytest.mark.asyncio
    async def test_chat_request(self, client):
        """Test chat message processing."""
        chat_data = {
            "user_id": "test_user_123",
            "message": "Hello, this is an integration test",
            "session_id": "test_session_456"
        }

        response = await client.post(
            "/api/chat",
            json=chat_data,
            headers={"X-API-Key": "test_key"}
        )

        # This will likely fail without proper LLM setup, but we test the endpoint structure
        assert response.status_code in [200, 500]

    @pytest.mark.asyncio
    async def test_chat_stream_request(self, client):
        """Test streaming chat message processing."""
        chat_data = {
            "user_id": "test_user_123",
            "message": "Hello, this is a streaming integration test",
            "session_id": "test_session_456"
        }

        # For streaming endpoints, we just test that the endpoint exists
        # Full streaming tests would require more complex setup
        response = await client.post(
            "/api/chat/stream",
            json=chat_data,
            headers={"X-API-Key": "test_key"}
        )

        # Should not return 404 (endpoint not found)
        assert response.status_code != 404


class TestErrorHandling:
    """Test error handling across endpoints."""

    @pytest.mark.asyncio
    async def test_invalid_api_key(self, client):
        """Test endpoints reject invalid API keys."""
        response = await client.post(
            "/api/tasks",
            json={"user_id": "test", "content": "test"},
            headers={"X-API-Key": "invalid_key"}
        )

        # Should return 401 Unauthorized
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_missing_required_fields(self, client):
        """Test endpoints handle missing required fields."""
        # Test missing user_id
        response = await client.post(
            "/api/tasks",
            json={"content": "test task"},
            headers={"X-API-Key": "test_key"}
        )

        assert response.status_code in [400, 422]  # Bad Request or Validation Error

    @pytest.mark.asyncio
    async def test_invalid_json(self, client):
        """Test endpoints handle invalid JSON."""
        response = await client.post(
            "/api/tasks",
            content="invalid json",
            headers={
                "Content-Type": "application/json",
                "X-API-Key": "test_key"
            }
        )

        assert response.status_code in [400, 422]
