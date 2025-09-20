"""
Eclipse Backend - Application Entry Point

This is the main entry point for the Eclipse backend application.
It creates and configures the FastAPI application with all routes and middleware.
"""

# Ensure .env is loaded before importing settings or routes that rely on env
from pathlib import Path
try:
    from dotenv import load_dotenv  # type: ignore
    load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")
except Exception:
    pass

import asyncio
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from src.core.config import settings
from src.core import bootstrap
from src.core.logging import get_logger, setup_logging
from src.core.dependencies import (
    create_service_factory,
    create_repository_factory,
    create_adapter_factory
)
# Import route modules directly
from fastapi import APIRouter
from typing import List

# Import all route modules
from src.api.routes.health import router as health_router
from src.api.routes.chat import router as chat_router
from src.api.routes.tasks import router as task_router
from src.api.routes.memories import router as memory_router
from src.api.routes.sessions import router as session_router
from src.api.routes.admin import router as admin_router
from src.api.routes.uploads import router as upload_router
from src.api.routes.audio import router as audio_router
from src.api.routes.index import router as index_router

def create_routes() -> List[APIRouter]:
    """Create and configure all API routes."""
    return [
        health_router,
        chat_router,
        task_router,
        memory_router,
        session_router,
        admin_router,
        upload_router,
        audio_router,
        index_router,
    ]

from src.api.middleware import create_middleware

logger = get_logger(__name__)


def create_application() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        Configured FastAPI application instance
    """
    # Create FastAPI app
    app = FastAPI(
        title="Eclipse Backend API",
        description="AI-powered chat and memory management system",
        version="1.0.0",
        debug=settings.api.debug
    )

    # Set up logging
    setup_logging(
        level=settings.logging.level,
        file_path=settings.logging.file_path
    )

    # Configure CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Add GZip compression
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Initialize dependency injection
    logger.info("Initializing dependency injection container")
    create_service_factory()
    create_repository_factory()
    create_adapter_factory()

    # Create and add routes
    logger.info("Setting up API routes")
    routes = create_routes()
    for route in routes:
        app.include_router(route)

    # Add middleware
    logger.info("Setting up middleware")
    from src.api.middleware import (
        logging_middleware,
        authentication_middleware,
        rate_limiting_middleware,
        error_handling_middleware
    )

    # Add middleware in the correct order
    app.middleware("http")(error_handling_middleware)
    app.middleware("http")(authentication_middleware)
    app.middleware("http")(rate_limiting_middleware)
    app.middleware("http")(logging_middleware)

    # Health check endpoint
    @app.get("/health")
    async def health_check():
        """Basic health check endpoint."""
        return {
            "status": "healthy",
            "version": "1.0.0",
            "environment": "development" if settings.api.debug else "production"
        }

    # Startup and shutdown events
    @app.on_event("startup")
    async def startup_event():
        """Application startup tasks."""
        logger.info("Starting Eclipse Backend", extra={
            "extra_fields": {
                "host": settings.api.host,
                "port": settings.api.port,
                "debug": settings.api.debug
            }
        })

        # Ensure data directory exists
        settings.ensure_data_dir()

        # Prepare data stores and warm caches
        bootstrap.prepare_datastores()
        await bootstrap.ensure_vector_index()
        await bootstrap.warm_llm_once()

        asyncio.create_task(bootstrap.maintain_llm_warmth())
        logger.info("LLM keep-alive loop scheduled")

        # Log configuration
        logger.info("Configuration loaded", extra={
            "extra_fields": {
                "data_dir": str(settings.data_dir),
                "database": settings.database.sqlite_path,
                "redis_host": settings.database.redis_host
            }
        })

    @app.on_event("shutdown")
    async def shutdown_event():
        """Application shutdown tasks."""
        logger.info("Shutting down Eclipse Backend")

    return app


# Create the application instance
app = create_application()


if __name__ == "__main__":
    """Run the application directly with uvicorn."""
    uvicorn.run(
        "main:app",
        host=settings.api.host,
        port=settings.api.port,
        workers=settings.api.workers,
        reload=settings.api.debug,
        log_level=settings.logging.level.lower()
    )
