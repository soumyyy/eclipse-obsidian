"""
Session management routes for Eclipse Backend

Handles chat session creation, retrieval, updates, and deletion.
"""

from fastapi import APIRouter, HTTPException, Depends, Body
from typing import Optional, List, Dict, Any
from datetime import datetime

from ...core.dependencies import resolve
from ...core.dependencies import ISessionService
from ...domain.models import ChatSession, SessionCreateRequest, SessionUpdateRequest, SessionHistoryResponse
from ...core.config import settings
from pydantic import BaseModel

router = APIRouter(prefix="", tags=["sessions"])

class SessionTitleUpdateRequest(BaseModel):
    title: str
    user_id: str = "soumya"


def require_api_key(api_key: Optional[str] = None):
    """Validate API key if provided in settings."""
    if settings.backend_api_key and api_key != settings.backend_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return api_key


@router.get("/api/sessions")
async def get_sessions(user_id: str = "soumya"):
    """Get all chat sessions for a user."""
    session_service: ISessionService = resolve(ISessionService)

    try:
        sessions = await session_service.get_user_sessions(user_id=user_id, limit=100)

        # Convert to dict format for API response
        session_list = []
        for session in sessions:
            session_list.append({
                "id": session.id,
                "title": session.title,
                "user_id": session.user_id,
                "message_count": session.message_count,
                "is_active": session.is_active,
                "created_at": session.created_at.isoformat(),
                "updated_at": session.updated_at.isoformat()
            })

        return {"ok": True, "sessions": session_list}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get sessions: {str(e)}")


@router.post("/api/sessions")
async def create_session(
    payload: SessionCreateRequest = Body(default=SessionCreateRequest()),
    session_id: Optional[str] = None
):
    """Create a new chat session."""
    session_service: ISessionService = resolve(ISessionService)

    try:
        # Create session using service
        session = await session_service.create_session(
            user_id=payload.user_id,
            title=payload.title
        )

        # Override session ID if provided
        if session_id:
            session.id = session_id

        return {
            "ok": True,
            "session": {
                "id": session.id,
                "title": session.title,
                "user_id": session.user_id,
                "message_count": session.message_count,
                "is_active": session.is_active,
                "created_at": session.created_at.isoformat(),
                "updated_at": session.updated_at.isoformat()
            }
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create session: {str(e)}")


@router.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str, user_id: str = "soumya"):
    """Delete a chat session."""
    session_service: ISessionService = resolve(ISessionService)

    try:
        success = await session_service.delete_session(session_id)

        if not success:
            raise HTTPException(status_code=404, detail="Session not found")

        return {"ok": True, "message": "Session deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(e)}")


@router.get("/api/sessions/{session_id}/history")
async def get_session_history(
    session_id: str,
    user_id: str = "soumya",
    limit: int = 50
):
    """Get chat history for a specific session."""
    session_service: ISessionService = resolve(ISessionService)

    try:
        # Get session messages
        messages = await session_service.get_session_messages(session_id, limit=limit)

        # Get session info
        session = await session_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        # Convert messages to dict format
        message_list = []
        for msg in messages:
            message_list.append({
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.timestamp.isoformat()
            })

        return {
            "session": {
                "id": session.id,
                "title": session.title,
                "user_id": session.user_id,
                "message_count": session.message_count,
                "is_active": session.is_active,
                "created_at": session.created_at.isoformat(),
                "updated_at": session.updated_at.isoformat()
            },
            "messages": message_list,
            "total_messages": len(message_list)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get session history: {str(e)}")


@router.post("/api/sessions/{session_id}/title")
async def update_session_title(
    session_id: str,
    request: SessionTitleUpdateRequest
):
    """Update session title."""
    session_service: ISessionService = resolve(ISessionService)

    try:
        # Update session title
        success = await session_service.update_session_title(session_id, request.title)

        if not success:
            # Try to auto-create session if it doesn't exist (fallback)
            session = await session_service.get_session(session_id)
            if not session:
                # Auto-create session
                new_session = await session_service.create_session(
                    user_id=request.user_id,
                    title=request.title
                )
                new_session.id = session_id  # Override with provided ID
                return {
                    "ok": True,
                    "message": "Session auto-created and title updated",
                    "session_id": session_id
                }
            else:
                raise HTTPException(status_code=404, detail="Session not found")

        return {
            "ok": True,
            "message": "Session title updated successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update session title: {str(e)}")


@router.get("/api/sessions/stats")
async def get_session_stats(user_id: str = "soumya"):
    """Get session statistics for a user."""
    session_service: ISessionService = resolve(ISessionService)

    try:
        stats = await session_service.get_session_stats(user_id=user_id)
        return stats

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get session stats: {str(e)}")
