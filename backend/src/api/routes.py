"""
API Routes Configuration for Eclipse Backend

This module organizes and configures all API routes for the application.
Routes are organized by domain and include proper dependency injection.
"""

from fastapi import APIRouter
from typing import List

from ..core.logging import get_logger

logger = get_logger(__name__)


def create_routes() -> List[APIRouter]:
    """
    Create and configure all API routes.

    Returns:
        List of configured FastAPI routers
    """
    routers = []

    # Import route modules (these will be created in later phases)
    try:
        # Health and utility routes
        from .routes.health import router as health_router
        routers.append(health_router)

        # Chat routes
        from .routes.chat import router as chat_router
        routers.append(chat_router)

        # Session routes
        from .routes.sessions import router as session_router
        routers.append(session_router)

        # Memory routes
        from .routes.memories import router as memory_router
        routers.append(memory_router)

        # Task routes
        from .routes.tasks import router as task_router
        routers.append(task_router)

        # Admin routes
        from .routes.admin import router as admin_router
        routers.append(admin_router)

        # Upload routes
        from .routes.uploads import router as upload_router
        routers.append(upload_router)

        # Audio routes
        from .routes.audio import router as audio_router
        routers.append(audio_router)

        # Index management routes
        from .routes.index import router as index_router
        routers.append(index_router)

        logger.info("All route modules loaded successfully", extra={
            "extra_fields": {
                "route_count": len(routers),
                "routes": [r.prefix for r in routers if hasattr(r, 'prefix')]
            }
        })

    except ImportError as e:
        logger.warning(f"Some route modules not available yet: {e}")
        logger.info("Using minimal route configuration")

        # Create minimal routes for basic functionality
        routers.extend(_create_minimal_routes())

    return routers


def _create_minimal_routes() -> List[APIRouter]:
    """
    Create minimal routes for basic functionality during development.

    This provides essential endpoints while the full route modules are being developed.
    """
    from fastapi import APIRouter, HTTPException

    # Health router
    health_router = APIRouter(prefix="/health", tags=["health"])
    @health_router.get("/")
    async def health_check():
        return {"status": "healthy", "message": "Minimal routes active"}

    # API router for basic endpoints
    api_router = APIRouter(prefix="/api", tags=["api"])

    @api_router.get("/status")
    async def api_status():
        return {
            "status": "development",
            "message": "Full API routes in development",
            "available_endpoints": ["/health", "/api/status"]
        }

    logger.info("Minimal routes created for development")

    return [health_router, api_router]


# Route module stubs (will be implemented in Phase 4)
# These are placeholders that will be replaced with actual implementations

# src/api/routes/health.py
"""
Health check routes
"""

# src/api/routes/chat.py
"""
Chat processing routes
"""

# src/api/routes/sessions.py
"""
Session management routes
"""

# src/api/routes/memories.py
"""
Memory management routes
"""

# src/api/routes/tasks.py
"""
Task management routes
"""

# src/api/routes/admin.py
"""
Administrative routes
"""
