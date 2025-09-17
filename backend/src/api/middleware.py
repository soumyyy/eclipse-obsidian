"""
Middleware configuration for Eclipse Backend API

This module configures all middleware for the FastAPI application including
CORS, authentication, logging, and error handling.
"""

from typing import List, Dict, Any
from fastapi import Request, Response
from fastapi.responses import JSONResponse
import time

from ..core.config import settings
from ..core.logging import get_logger
from ..core.exceptions import (
    EclipseException,
    get_http_status_code,
    format_error_response
)

logger = get_logger(__name__)


async def logging_middleware(request: Request, call_next):
    """
    Middleware for request logging and performance monitoring.

    Logs all incoming requests with timing information and response status.
    """
    start_time = time.time()

    # Log incoming request
    logger.info(f"Request: {request.method} {request.url.path}", extra={
        "extra_fields": {
            "method": request.method,
            "path": request.url.path,
            "query_params": str(request.query_params),
            "client_ip": request.client.host if request.client else None,
            "user_agent": request.headers.get("user-agent")
        }
    })

    try:
        # Process the request
        response = await call_next(request)

        # Calculate duration
        duration_ms = (time.time() - start_time) * 1000

        # Log response
        logger.info(f"Response: {response.status_code}", extra={
            "extra_fields": {
                "status_code": response.status_code,
                "duration_ms": round(duration_ms, 2),
                "method": request.method,
                "path": request.url.path
            }
        })

        return response

    except Exception as e:
        # Calculate duration for error cases
        duration_ms = (time.time() - start_time) * 1000

        # Log error
        logger.error(f"Request error: {e.__class__.__name__}: {str(e)}", extra={
            "extra_fields": {
                "error_type": e.__class__.__name__,
                "error_message": str(e),
                "method": request.method,
                "path": request.url.path,
                "duration_ms": round(duration_ms, 2)
            }
        }, exc_info=True)

        # Re-raise the exception to be handled by global exception handler
        raise


async def authentication_middleware(request: Request, call_next):
    """
    Middleware for API key authentication.

    Validates API keys for protected endpoints.
    """
    # Skip authentication for health checks and certain public endpoints
    public_paths = ["/health", "/docs", "/redoc", "/openapi.json"]
    if any(request.url.path.startswith(path) for path in public_paths):
        return await call_next(request)

    # Allow CORS preflight without auth
    if request.method.upper() == "OPTIONS":
        return await call_next(request)

    # Check for API key in headers
    api_key = request.headers.get("X-API-Key") or request.headers.get("Authorization")

    # If backend API key is configured, require authentication
    if settings.api.backend_api_key:
        if not api_key:
            return JSONResponse(
                status_code=401,
                content={"error": "Authentication required", "message": "API key missing"}
            )

        # Validate API key (simple string comparison for now)
        if api_key != settings.api.backend_api_key:
            return JSONResponse(
                status_code=401,
                content={"error": "Authentication failed", "message": "Invalid API key"}
            )

    return await call_next(request)


async def rate_limiting_middleware(request: Request, call_next):
    """
    Middleware for rate limiting.

    Implements basic rate limiting based on client IP.
    Note: This is a simple in-memory implementation.
    For production, consider using Redis or a dedicated rate limiting service.
    """
    # Skip rate limiting for health checks
    if request.url.path.startswith("/health"):
        return await call_next(request)

    # Simple rate limiting (can be enhanced with Redis)
    client_ip = request.client.host if request.client else "unknown"

    # For now, just log the request (rate limiting can be added later)
    logger.debug(f"Rate limiting check for IP: {client_ip}")

    return await call_next(request)


async def error_handling_middleware(request: Request, call_next):
    """
    Global error handling middleware.

    Converts exceptions to appropriate HTTP responses with consistent format.
    """
    try:
        return await call_next(request)
    except EclipseException as e:
        # Handle custom Eclipse exceptions
        status_code = get_http_status_code(e)
        error_response = format_error_response(e)

        logger.warning(f"Eclipse exception: {e.__class__.__name__}: {e.message}", extra={
            "extra_fields": {
                "status_code": status_code,
                "error_details": e.details
            }
        })

        return JSONResponse(
            status_code=status_code,
            content=error_response
        )
    except Exception as e:
        # Handle unexpected exceptions
        logger.error(f"Unexpected error: {e.__class__.__name__}: {str(e)}", exc_info=True)

        error_response = {
            "error": "InternalServerError",
            "message": "An unexpected error occurred",
            "details": {} if not settings.api.debug else {"debug_info": str(e)}
        }

        return JSONResponse(
            status_code=500,
            content=error_response
        )


def create_middleware() -> List[Dict[str, Any]]:
    """
    Create and configure all middleware for the application.

    Returns:
        List of middleware configurations
    """
    middleware_config = [
        # Error handling should be first
        {
            "middleware_class": error_handling_middleware,
            "dispatch": error_handling_middleware
        },
        # Then authentication
        {
            "middleware_class": authentication_middleware,
            "dispatch": authentication_middleware
        },
        # Then rate limiting
        {
            "middleware_class": rate_limiting_middleware,
            "dispatch": rate_limiting_middleware
        },
        # Finally logging
        {
            "middleware_class": logging_middleware,
            "dispatch": logging_middleware
        }
    ]

    logger.info("Middleware configuration created", extra={
        "extra_fields": {
            "middleware_count": len(middleware_config),
            "middlewares": [str(m.get("middleware_class", "unknown")) for m in middleware_config]
        }
    })

    return middleware_config
