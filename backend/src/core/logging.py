"""
Logging configuration for Eclipse Backend

This module provides centralized logging configuration with structured logging
support for better observability and debugging.
"""

import sys
import logging
import logging.handlers
from pathlib import Path
from typing import Optional

from .config import settings


def setup_logging(
    level: str = "INFO",
    format_string: Optional[str] = None,
    file_path: Optional[str] = None,
    enable_json: bool = False
) -> None:
    """
    Set up logging configuration for the application.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        format_string: Custom format string for log messages
        file_path: Path to log file (optional)
        enable_json: Whether to use JSON format for logs
    """

    # Get configuration from settings
    if format_string is None:
        format_string = settings.logging.format
    if file_path is None:
        file_path = settings.logging.file_path

    # Create logger
    logger = logging.getLogger("eclipse")
    logger.setLevel(getattr(logging, level.upper()))

    # Remove existing handlers to avoid duplicates
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)

    # Create formatters
    if enable_json:
        # JSON formatter for structured logging
        class JSONFormatter(logging.Formatter):
            def format(self, record):
                import json
                import datetime

                log_entry = {
                    "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                    "module": record.module,
                    "function": record.funcName,
                    "line": record.lineno,
                }

                # Add exception info if present
                if record.exc_info:
                    log_entry["exception"] = self.formatException(record.exc_info)

                # Add extra fields if present
                if hasattr(record, "extra_fields"):
                    log_entry.update(record.extra_fields)

                return json.dumps(log_entry, default=str)

        formatter = JSONFormatter()
    else:
        formatter = logging.Formatter(format_string)

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, level.upper()))
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler (if specified)
    if file_path:
        file_handler = logging.handlers.RotatingFileHandler(
            file_path,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5
        )
        file_handler.setLevel(getattr(logging, level.upper()))
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    # Set up root logger to avoid duplicate logs
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.WARNING)  # Only show warnings and above from other libraries

    # Log the setup
    logger.info(f"Logging configured with level: {level}", extra={
        "extra_fields": {
            "file_logging": bool(file_path),
            "json_format": enable_json,
            "log_file": file_path
        }
    })


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with the specified name.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Configured logger instance
    """
    return logging.getLogger(f"eclipse.{name}")


# Convenience functions for different log levels with structured data
def log_performance(logger: logging.Logger, operation: str, duration_ms: float, **kwargs):
    """Log performance metrics."""
    logger.info(f"Performance: {operation}", extra={
        "extra_fields": {
            "operation": operation,
            "duration_ms": duration_ms,
            **kwargs
        }
    })


def log_request(logger: logging.Logger, method: str, path: str, status_code: int, duration_ms: float):
    """Log HTTP request details."""
    logger.info(f"Request: {method} {path}", extra={
        "extra_fields": {
            "method": method,
            "path": path,
            "status_code": status_code,
            "duration_ms": duration_ms
        }
    })


def log_error(logger: logging.Logger, error: Exception, context: Optional[dict] = None):
    """Log error with context."""
    context = context or {}
    logger.error(f"Error: {error.__class__.__name__}: {str(error)}", extra={
        "extra_fields": {
            "error_type": error.__class__.__name__,
            "error_message": str(error),
            **context
        }
    }, exc_info=True)


def log_business_event(logger: logging.Logger, event: str, **kwargs):
    """Log business events for analytics."""
    logger.info(f"Business Event: {event}", extra={
        "extra_fields": {
            "event": event,
            **kwargs
        }
    })


# Initialize logging on module import
setup_logging(
    level=settings.logging.level,
    file_path=settings.logging.file_path
)
