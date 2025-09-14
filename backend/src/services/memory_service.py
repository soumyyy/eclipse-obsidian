"""
Memory Service - Business logic for memory management
"""
from typing import List, Dict, Optional, Any
import time
from datetime import datetime

from ..domain.models import MemoryItem
from ..infrastructure.database.sqlite_repo import SQLiteMemoryRepository
from ..core.dependencies import resolve


class MemoryService:
    """Service for handling memory-related business logic"""

    def __init__(self):
        self.memory_repo: SQLiteMemoryRepository = resolve(SQLiteMemoryRepository)

    async def add_memory(
        self,
        user_id: str,
        content: str,
        memory_type: str = "note",
        tags: Optional[List[str]] = None,
        source: Optional[str] = None
    ) -> MemoryItem:
        """Add a new memory"""
        memory = MemoryItem(
            user_id=user_id,
            content=content,
            type=memory_type,
            tags=tags or [],
            source=source or "manual",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )

        memory_id = await self.memory_repo.add(memory)
        memory.id = memory_id
        return memory

    async def get_memories(
        self,
        user_id: str,
        memory_type: Optional[str] = None,
        tags: Optional[List[str]] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[MemoryItem]:
        """Get memories with optional filtering"""
        return await self.memory_repo.get_by_user(
            user_id=user_id,
            memory_type=memory_type,
            tags=tags,
            limit=limit,
            offset=offset
        )

    async def search_memories(
        self,
        user_id: str,
        query: str,
        memory_type: Optional[str] = None,
        limit: int = 20
    ) -> List[MemoryItem]:
        """Search memories by content"""
        return await self.memory_repo.search(
            user_id=user_id,
            query=query,
            memory_type=memory_type,
            limit=limit
        )

    async def update_memory(
        self,
        memory_id: int,
        user_id: str,
        content: Optional[str] = None,
        tags: Optional[List[str]] = None
    ) -> bool:
        """Update an existing memory"""
        return await self.memory_repo.update(
            memory_id=memory_id,
            user_id=user_id,
            content=content,
            tags=tags
        )

    async def delete_memory(self, memory_id: int, user_id: str) -> bool:
        """Delete a memory"""
        return await self.memory_repo.delete(memory_id=memory_id, user_id=user_id)

    async def get_memory_stats(self, user_id: str) -> Dict[str, Any]:
        """Get memory statistics for a user"""
        memories = await self.memory_repo.get_by_user(user_id=user_id, limit=1000)

        stats = {
            "total_memories": len(memories),
            "memory_types": {},
            "tags": {},
            "recent_activity": []
        }

        # Count by type
        for memory in memories:
            mem_type = memory.type
            stats["memory_types"][mem_type] = stats["memory_types"].get(mem_type, 0) + 1

            # Count tags
            for tag in memory.tags:
                stats["tags"][tag] = stats["tags"].get(tag, 0) + 1

        # Get recent activity (last 10)
        recent_memories = sorted(memories, key=lambda x: x.updated_at, reverse=True)[:10]
        stats["recent_activity"] = [
            {
                "id": mem.id,
                "content": mem.content[:100] + "..." if len(mem.content) > 100 else mem.content,
                "type": mem.type,
                "updated_at": mem.updated_at.isoformat()
            }
            for mem in recent_memories
        ]

        return stats

    async def run_memory_maintenance(self, user_id: str) -> Dict[str, Any]:
        """Run memory maintenance tasks"""
        # This would include cleanup, deduplication, etc.
        stats = await self.get_memory_stats(user_id)

        # For now, just return current stats
        return {
            "user_id": user_id,
            "maintenance_run_at": datetime.utcnow().isoformat(),
            "stats": stats,
            "actions_taken": []
        }
