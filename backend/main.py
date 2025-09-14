"""
Eclipse Backend - Application Entry Point

This is the main entry point for the Eclipse backend application.
It creates and configures the FastAPI application with all routes and middleware.
"""

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from src.core.config import settings
from src.core.logging import get_logger, setup_logging
from src.core.dependencies import (
    create_service_factory,
    create_repository_factory,
    create_adapter_factory
)
from src.api.routes import create_routes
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
    middleware_handlers = create_middleware()
    for middleware in middleware_handlers:
        app.add_middleware(**middleware)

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
