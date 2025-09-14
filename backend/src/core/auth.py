"""
Authentication utilities for Eclipse Backend

Provides common authentication helpers and utilities.
"""

import os
from fastapi import HTTPException, Header
from typing import Optional


def require_api_key(x_api_key: Optional[str] = Header(default=None)):
    """Enforce X-API-Key if BACKEND_API_KEY is set."""
    backend_api_key = os.getenv("BACKEND_API_KEY", os.getenv("BACKEND_TOKEN", "")).strip()
    if not backend_api_key:
        return
    if not x_api_key or x_api_key != backend_api_key:
        raise HTTPException(status_code=401, detail="Unauthorized")


def get_api_key(x_api_key: Optional[str] = Header(default=None)):
    """Get API key from header if present."""
    return x_api_key
