"""
Custom exceptions for Eclipse Backend

This module defines all custom exceptions used throughout the application.
Following Clean Architecture principles, these are domain-level exceptions.
"""

from typing import Any, Dict, Optional


class EclipseException(Exception):
    """Base exception for all Eclipse-related errors."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        """Convert exception to dictionary for API responses."""
        return {
            "error": self.__class__.__name__,
            "message": self.message,
            "details": self.details
        }


# Domain Exceptions
class DomainException(EclipseException):
    """Base class for domain-related exceptions."""
    pass


class ValidationException(DomainException):
    """Raised when input validation fails."""
    pass


class NotFoundException(DomainException):
    """Raised when a requested resource is not found."""
    pass


class UnauthorizedException(DomainException):
    """Raised when access is unauthorized."""
    pass


class ForbiddenException(DomainException):
    """Raised when access is forbidden."""
    pass


# Service Exceptions
class ServiceException(EclipseException):
    """Base class for service-related exceptions."""
    pass


class ChatServiceException(ServiceException):
    """Raised when chat service operations fail."""
    pass


class MemoryServiceException(ServiceException):
    """Raised when memory service operations fail."""
    pass


class TaskServiceException(ServiceException):
    """Raised when task service operations fail."""
    pass


class SessionServiceException(ServiceException):
    """Raised when session service operations fail."""
    pass


# Infrastructure Exceptions
class InfrastructureException(EclipseException):
    """Base class for infrastructure-related exceptions."""
    pass


class DatabaseException(InfrastructureException):
    """Raised when database operations fail."""
    pass


class CacheException(InfrastructureException):
    """Raised when cache operations fail."""
    pass


class ExternalServiceException(InfrastructureException):
    """Raised when external service calls fail."""
    pass


class LLMException(ExternalServiceException):
    """Raised when LLM service calls fail."""
    pass


class GitHubException(ExternalServiceException):
    """Raised when GitHub API calls fail."""
    pass


# API Exceptions
class APIException(EclipseException):
    """Base class for API-related exceptions."""
    pass


class AuthenticationException(APIException):
    """Raised when authentication fails."""
    pass


class RateLimitException(APIException):
    """Raised when rate limit is exceeded."""
    pass


# Specific Domain Exceptions
class SessionNotFoundException(NotFoundException):
    """Raised when a session is not found."""

    def __init__(self, session_id: str):
        super().__init__(
            f"Session not found: {session_id}",
            {"session_id": session_id}
        )


class MemoryNotFoundException(NotFoundException):
    """Raised when a memory item is not found."""

    def __init__(self, memory_id: str):
        super().__init__(
            f"Memory not found: {memory_id}",
            {"memory_id": memory_id}
        )


class TaskNotFoundException(NotFoundException):
    """Raised when a task is not found."""

    def __init__(self, task_id: str):
        super().__init__(
            f"Task not found: {task_id}",
            {"task_id": task_id}
        )


class InvalidMemoryTypeException(ValidationException):
    """Raised when an invalid memory type is provided."""

    def __init__(self, memory_type: str, valid_types: list):
        super().__init__(
            f"Invalid memory type: {memory_type}. Valid types: {valid_types}",
            {"memory_type": memory_type, "valid_types": valid_types}
        )


class InvalidTaskStatusException(ValidationException):
    """Raised when an invalid task status is provided."""

    def __init__(self, status: str, valid_statuses: list):
        super().__init__(
            f"Invalid task status: {status}. Valid statuses: {valid_statuses}",
            {"status": status, "valid_statuses": valid_statuses}
        )


class MemoryLimitExceededException(ServiceException):
    """Raised when memory limits are exceeded."""

    def __init__(self, current_mb: float, limit_mb: float):
        super().__init__(
            f"Memory limit exceeded: {current_mb:.1f}MB / {limit_mb:.1f}MB",
            {"current_mb": current_mb, "limit_mb": limit_mb}
        )


class ContextBuildingException(ServiceException):
    """Raised when context building fails."""

    def __init__(self, reason: str):
        super().__init__(
            f"Context building failed: {reason}",
            {"reason": reason}
        )


# Exception Handlers
def get_http_status_code(exception: Exception) -> int:
    """Get appropriate HTTP status code for an exception."""
    exception_mapping = {
        NotFoundException: 404,
        UnauthorizedException: 401,
        ForbiddenException: 403,
        ValidationException: 400,
        RateLimitException: 429,
        AuthenticationException: 401,
        MemoryLimitExceededException: 507,  # Insufficient Storage
    }

    # Check for exact match first
    if type(exception) in exception_mapping:
        return exception_mapping[type(exception)]

    # Check for base class match
    for exc_class, status_code in exception_mapping.items():
        if isinstance(exception, exc_class):
            return status_code

    # Default to 500 for unhandled exceptions
    return 500


def format_error_response(exception: Exception) -> Dict[str, Any]:
    """Format an exception into a standard error response."""
    if isinstance(exception, EclipseException):
        return exception.to_dict()

    # Handle standard exceptions
    return {
        "error": exception.__class__.__name__,
        "message": str(exception),
        "details": {}
    }
