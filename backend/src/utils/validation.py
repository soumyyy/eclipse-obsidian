"""
Validation utilities for Eclipse Backend

This module provides validation functions and utilities
used throughout the application.
"""

import re
from typing import Any, Dict, List, Optional, Union
from urllib.parse import urlparse

from ..core.exceptions import ValidationException


def validate_email(email: str) -> bool:
    """
    Validate email address format.

    Args:
        email: Email address to validate

    Returns:
        True if valid, False otherwise
    """
    if not email or not isinstance(email, str):
        return False

    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email.strip()))


def validate_url(url: str) -> bool:
    """
    Validate URL format.

    Args:
        url: URL to validate

    Returns:
        True if valid, False otherwise
    """
    if not url or not isinstance(url, str):
        return False

    try:
        result = urlparse(url.strip())
        return bool(result.scheme and result.netloc)
    except Exception:
        return False


def validate_memory_type(memory_type: str) -> bool:
    """
    Validate memory type.

    Args:
        memory_type: Memory type to validate

    Returns:
        True if valid, False otherwise
    """
    valid_types = {'fact', 'preference', 'task', 'summary', 'contact', 'link'}
    return memory_type.lower() in valid_types


def validate_task_status(status: str) -> bool:
    """
    Validate task status.

    Args:
        status: Task status to validate

    Returns:
        True if valid, False otherwise
    """
    valid_statuses = {'open', 'in_progress', 'completed', 'cancelled'}
    return status.lower() in valid_statuses


def validate_priority(priority: Union[int, str]) -> bool:
    """
    Validate priority level (1-3).

    Args:
        priority: Priority to validate

    Returns:
        True if valid, False otherwise
    """
    try:
        priority_int = int(priority)
        return 1 <= priority_int <= 3
    except (ValueError, TypeError):
        return False


def validate_confidence(confidence: Union[float, str]) -> bool:
    """
    Validate confidence score (0.0-1.0).

    Args:
        confidence: Confidence score to validate

    Returns:
        True if valid, False otherwise
    """
    try:
        confidence_float = float(confidence)
        return 0.0 <= confidence_float <= 1.0
    except (ValueError, TypeError):
        return False


def validate_user_id(user_id: str) -> bool:
    """
    Validate user ID format.

    Args:
        user_id: User ID to validate

    Returns:
        True if valid, False otherwise
    """
    if not user_id or not isinstance(user_id, str):
        return False

    # Allow alphanumeric, underscore, and hyphen
    # Length between 1-50 characters
    pattern = r'^[a-zA-Z0-9_-]{1,50}$'
    return bool(re.match(pattern, user_id))


def validate_session_id(session_id: str) -> bool:
    """
    Validate session ID format.

    Args:
        session_id: Session ID to validate

    Returns:
        True if valid, False otherwise
    """
    if not session_id or not isinstance(session_id, str):
        return False

    # Session IDs should be in format: session_ followed by timestamp
    pattern = r'^session_\d+$'
    return bool(re.match(pattern, session_id))


def validate_content_length(content: str, min_length: int = 1, max_length: int = 10000) -> bool:
    """
    Validate content length.

    Args:
        content: Content to validate
        min_length: Minimum allowed length
        max_length: Maximum allowed length

    Returns:
        True if valid, False otherwise
    """
    if not content or not isinstance(content, str):
        return False

    content_length = len(content.strip())
    return min_length <= content_length <= max_length


def sanitize_string(input_str: str, max_length: int = 1000) -> str:
    """
    Sanitize and clean string input.

    Args:
        input_str: String to sanitize
        max_length: Maximum allowed length

    Returns:
        Sanitized string
    """
    if not input_str:
        return ""

    # Remove leading/trailing whitespace
    cleaned = input_str.strip()

    # Remove potentially dangerous characters
    cleaned = re.sub(r'[<>\"\'&]', '', cleaned)

    # Truncate if too long
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]

    return cleaned


def validate_request_data(data: Dict[str, Any], required_fields: List[str]) -> None:
    """
    Validate that required fields are present in request data.

    Args:
        data: Request data dictionary
        required_fields: List of required field names

    Raises:
        ValidationException: If required fields are missing
    """
    missing_fields = []

    for field in required_fields:
        if field not in data or data[field] is None:
            missing_fields.append(field)
        elif isinstance(data[field], str) and not data[field].strip():
            missing_fields.append(field)

    if missing_fields:
        raise ValidationException(
            f"Missing required fields: {', '.join(missing_fields)}",
            {"missing_fields": missing_fields}
        )


def validate_optional_fields(data: Dict[str, Any], validation_rules: Dict[str, callable]) -> List[str]:
    """
    Validate optional fields using custom validation rules.

    Args:
        data: Request data dictionary
        validation_rules: Dictionary mapping field names to validation functions

    Returns:
        List of validation error messages
    """
    errors = []

    for field, validator_func in validation_rules.items():
        if field in data and data[field] is not None:
            try:
                if not validator_func(data[field]):
                    errors.append(f"Invalid value for field '{field}': {data[field]}")
            except Exception as e:
                errors.append(f"Validation error for field '{field}': {str(e)}")

    return errors


def create_validation_error_response(errors: List[str]) -> Dict[str, Any]:
    """
    Create a standardized validation error response.

    Args:
        errors: List of validation error messages

    Returns:
        Standardized error response dictionary
    """
    return {
        "error": "ValidationError",
        "message": "Request validation failed",
        "details": {
            "errors": errors,
            "error_count": len(errors)
        }
    }
