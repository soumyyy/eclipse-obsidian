"""
Session management routes for Eclipse Backend

Handles chat session creation, retrieval, updates, and deletion.
"""

from fastapi import APIRouter, HTTPException, Body

from ...core.dependencies import resolve
from ...core.dependencies import ISessionService
from ...domain.models import SessionCreateRequest
from pydantic import BaseModel

router = APIRouter(prefix="", tags=["sessions"])

class SessionTitleUpdateRequest(BaseModel):
    title: str
    user_id: str = "soumya"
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
                "status": session.status,
                "version": session.version,
                "last_message": session.last_message,
                "created_at": session.created_at.isoformat(),
                "updated_at": session.updated_at.isoformat()
            })

        return {"ok": True, "sessions": session_list}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get sessions: {str(e)}")


@router.post("/api/sessions")
async def create_session(
    payload: SessionCreateRequest = Body(default=SessionCreateRequest())
):
    """Create a new chat session."""
    session_service: ISessionService = resolve(ISessionService)

    try:
        # Create session using service
        session = await session_service.create_session(
            user_id=payload.user_id,
            title=payload.title
        )

        return {
            "ok": True,
            "session": {
                "id": session.id,
                "title": session.title,
                "user_id": session.user_id,
                "message_count": session.message_count,
                "is_active": session.is_active,
                "status": session.status,
                "version": session.version,
                "last_message": session.last_message,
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
        success = await session_service.delete_session(session_id, user_id)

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
        messages = await session_service.get_session_messages(session_id, user_id=user_id, limit=limit)

        # Get session info
        session = await session_service.get_session(session_id, user_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        # Convert messages to dict format
        message_list = []
        for msg in messages:
            role_value = getattr(msg.role, "value", msg.role)
            message_list.append({
                "id": msg.id,
                "seq": msg.seq,
                "role": role_value,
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
                "status": session.status,
                "version": session.version,
                "last_message": session.last_message,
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
        success = await session_service.update_session_title(session_id, request.title, user_id=request.user_id)

        if not success:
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
