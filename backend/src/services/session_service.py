"""
Session Service - Business logic for session management
"""
from typing import List, Dict, Optional, Any
import uuid
from datetime import datetime

from ..domain.models import ChatSession, ChatMessage
from ..core.dependencies import resolve, ISessionRepository


class SessionService:
    """Service for handling session-related business logic"""

    def __init__(self):
        self.session_repo: ISessionRepository = resolve(ISessionRepository)

    async def create_session(
        self,
        user_id: str,
        title: Optional[str] = None
    ) -> ChatSession:
        """Create a new chat session with a backend-managed ID."""
        session_id = str(uuid.uuid4())

        session = ChatSession(
            id=session_id,
            user_id=user_id,
            title=title or "New Chat",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            message_count=0,
            is_active=True
        )

        await self.session_repo.create_session(session)
        stored = await self.session_repo.get_session(session_id, user_id)
        return stored or session

    async def get_session(self, session_id: str, user_id: str) -> Optional[ChatSession]:
        """Get a session by ID"""
        return await self.session_repo.get_session(session_id, user_id)

    async def get_user_sessions(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0
    ) -> List[ChatSession]:
        """Get all sessions for a user"""
        return await self.session_repo.get_sessions(
            user_id=user_id
        )

    async def update_session_title(
        self,
        session_id: str,
        title: str,
        user_id: str = "soumya"
    ) -> bool:
        """Update a session's title"""
        return await self.session_repo.update_session(session_id, user_id, {"title": title})

    async def delete_session(self, session_id: str, user_id: str) -> bool:
        """Delete a session"""
        return await self.session_repo.delete_session(session_id, user_id)

    async def add_message_to_session(
        self,
        session_id: str,
        user_id: str,
        role: str,
        content: str
    ) -> bool:
        """Add a message to a session"""
        message = ChatMessage(
            role=role,
            content=content,
            timestamp=datetime.utcnow()
        )

        return await self.session_repo.add_message_to_session(session_id, user_id, message)

    async def get_session_messages(
        self,
        session_id: str,
        user_id: str,
        limit: int = 100
    ) -> List[ChatMessage]:
        """Get messages from a session"""
        return await self.session_repo.get_session_messages(session_id, user_id, limit=limit)

    async def get_session_history(
        self,
        session_id: str,
        user_id: str,
        limit: int = 50
    ) -> List[Dict[str, str]]:
        """Get session history in OpenAI format"""
        messages = await self.get_session_messages(session_id, user_id, limit=limit)

        history = []
        for msg in messages:
            history.append({
                "role": msg.role,
                "content": msg.content
            })

        return history

    async def generate_session_title(
        self,
        session_id: str,
        first_message: str
    ) -> str:
        """Generate a title for a session based on the first message"""
        # Simple title generation - can be enhanced with LLM
        if len(first_message) <= 50:
            return first_message

        # Truncate and add ellipsis
        return first_message[:47] + "..."

    async def get_session_stats(self, user_id: str) -> Dict[str, Any]:
        """Get session statistics for a user"""
        sessions = await self.get_user_sessions(user_id, limit=1000)

        stats = {
            "total_sessions": len(sessions),
            "active_sessions": 0,
            "total_messages": 0,
            "recent_sessions": []
        }

        for session in sessions:
            if session.is_active:
                stats["active_sessions"] += 1
            stats["total_messages"] += session.message_count

        # Get recent sessions (last 5)
        recent_sessions = sorted(sessions, key=lambda x: x.updated_at, reverse=True)[:5]
        stats["recent_sessions"] = [
            {
                "id": session.id,
                "title": session.title,
                "message_count": session.message_count,
                "updated_at": session.updated_at.isoformat()
            }
            for session in recent_sessions
        ]

        return stats

    async def cleanup_old_sessions(self, user_id: str, days_old: int = 30) -> int:
        """Clean up old inactive sessions"""
        # This would implement cleanup logic
        # For now, just return 0
        return 0
