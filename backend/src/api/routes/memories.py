"""
Memory management routes for Eclipse Backend

Handles memory creation, retrieval, updates, and search operations.
"""

from fastapi import APIRouter, HTTPException, Depends, Body, Form
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

from ...core.dependencies import resolve, IMemoryService
from ...services.memory_service import MemoryService
from ...domain.models import MemoryItem, MemoryType
from ...core.config import settings
from pydantic import BaseModel

router = APIRouter(prefix="", tags=["memories"])


class MemoryUpdateRequest(BaseModel):
    user_id: str = "soumya"
    content: Optional[str] = None
    tags: Optional[List[str]] | Optional[str] = None


@router.get("/memories")
async def get_memories(
    user_id: str = "soumya",
    memory_type: Optional[str] = None,
    tags: Optional[str] = None,
    limit: int = 100,
    offset: int = 0
):
    """Get memories with optional filtering."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        # Parse tags if provided
        tag_list = None
        if tags:
            tag_list = [tag.strip() for tag in tags.split(",")]

        memories = await memory_service.get_memories(
            user_id=user_id,
            memory_type=memory_type,
            tags=tag_list,
            limit=limit,
            offset=offset
        )

        # Convert to dict format for API response
        memory_list = []
        for memory in memories:
            # Convert timestamps to IST date-only (UTC+5:30)
            ist_offset = timedelta(hours=5, minutes=30)
            created_date = (memory.created_at + ist_offset).date().isoformat() if memory.created_at else None
            updated_date = (memory.updated_at + ist_offset).date().isoformat() if memory.updated_at else None
            memory_list.append({
                "id": memory.id,
                "user_id": memory.user_id,
                "type": memory.memory_type,
                "content": memory.content,
                "priority": memory.priority,
                "confidence": memory.confidence,
                "ttl_days": memory.ttl_days,
                "due_text": memory.due_text,
                "due_ts": ((memory.due_ts + ist_offset).date().isoformat() if memory.due_ts else None),
                "canonical_key": memory.canonical_key,
                "source": memory.source,
                "tags": memory.tags or [],
                # Return date-only in IST; no time component
                "created_at": created_date,
                "updated_at": updated_date
            })

        return {"items": memory_list, "memories": memory_list, "count": len(memory_list)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve memories: {str(e)}")


@router.post("/memories/create")
async def create_memory(
    content: str = Form(...),
    user_id: str = Form("soumya"),
    memory_type: str = Form("note"),
    tags: Optional[str] = Form(None),
    source: Optional[str] = Form(None)
):
    """Create a new memory."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        # Parse tags if provided
        tag_list = None
        if tags:
            tag_list = [tag.strip() for tag in tags.split(",")]

        memory = await memory_service.add_memory(
            user_id=user_id,
            content=content,
            memory_type=memory_type,
            tags=tag_list,
            source=source or "manual"
        )

        return {
            "ok": True,
            "id": memory.id,
            "message": "Memory created successfully"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Memory creation failed: {str(e)}")


@router.get("/memories/search")
async def search_memories(
    query: str,
    user_id: str = "soumya",
    memory_type: Optional[str] = None,
    limit: int = 20
):
    """Search memories by content."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        memories = await memory_service.search_memories(
            user_id=user_id,
            query=query,
            memory_type=memory_type,
            limit=limit
        )

        # Convert to dict format for API response
        memory_list = []
        for memory in memories:
            memory_list.append({
                "id": memory.id,
                "type": memory.memory_type,
                "content": memory.content,
                "priority": memory.priority,
                "confidence": memory.confidence,
                "tags": memory.tags or [],
                "source": memory.source,
                "created_at": memory.created_at.isoformat()
            })

        return {"memories": memory_list, "count": len(memory_list), "query": query}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Memory search failed: {str(e)}")


@router.post("/memories/{memory_id}")
async def update_memory(
    memory_id: int,
    body: MemoryUpdateRequest = Body(...)
):
    """Update an existing memory."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        # Parse tags if provided (accept list or comma-separated string)
        tag_list: Optional[List[str]] = None
        if isinstance(body.tags, list):
            tag_list = body.tags
        elif isinstance(body.tags, str) and body.tags.strip():
            tag_list = [tag.strip() for tag in body.tags.split(",")]

        success = await memory_service.update_memory(
            memory_id=memory_id,
            user_id=body.user_id,
            content=body.content,
            tags=tag_list
        )

        if not success:
            raise HTTPException(status_code=404, detail="Memory not found")

        return {"ok": True, "message": "Memory updated successfully"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Memory update failed: {str(e)}")


@router.post("/memories/{memory_id}/delete")
async def delete_memory(memory_id: int, user_id: str = "soumya"):
    """Delete a memory."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        success = await memory_service.delete_memory(
            memory_id=memory_id,
            user_id=user_id
        )

        if not success:
            raise HTTPException(status_code=404, detail="Memory not found")

        return {"ok": True, "message": "Memory deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Memory deletion failed: {str(e)}")


@router.delete("/memories/{memory_id}")
async def delete_memory_alt(memory_id: int, user_id: str = "soumya"):
    """Alternative DELETE endpoint for memory deletion."""
    return await delete_memory(memory_id, user_id)


@router.post("/memories/delete_all")
async def delete_all_memories(user_id: str = "soumya"):
    """Delete all memories for a user (dangerous operation)."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        # Get all memories for the user
        memories = await memory_service.get_memories(user_id=user_id, limit=10000)

        deleted_count = 0
        for memory in memories:
            if await memory_service.delete_memory(memory.id, user_id):
                deleted_count += 1

        return {
            "ok": True,
            "deleted_count": deleted_count,
            "message": f"Deleted {deleted_count} memories"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bulk memory deletion failed: {str(e)}")


@router.get("/memories/stats")
async def get_memory_stats(user_id: str = "soumya"):
    """Get memory statistics for a user."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        stats = await memory_service.get_memory_stats(user_id=user_id)
        return stats

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get memory stats: {str(e)}")


@router.get("/memories/pending")
async def get_pending_memories(user_id: str = "soumya", limit: int = 50):
    """Get pending memories that need review."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        # For now, return memories that might need attention
        # This could be enhanced to have a separate pending queue
        memories = await memory_service.get_memories(
            user_id=user_id,
            limit=limit
        )

        # Filter for memories that might need attention (e.g., low confidence)
        pending = [m for m in memories if getattr(m, 'confidence', 1.0) < 0.7]

        memory_list = []
        for memory in pending:
            memory_list.append({
                "id": memory.id,
                "type": memory.memory_type,
                "content": memory.content,
                "confidence": getattr(memory, 'confidence', 0.8),
                "created_at": memory.created_at.isoformat()
            })

        return {"pending_memories": memory_list, "count": len(memory_list)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get pending memories: {str(e)}")


@router.post("/memories/{memory_id}/approve")
async def approve_pending_memory(memory_id: int, user_id: str = "soumya"):
    """Approve a pending memory (mark as confirmed)."""
    memory_service: IMemoryService = resolve(IMemoryService)

    try:
        # Update confidence to indicate approval
        success = await memory_service.update_memory(
            memory_id=memory_id,
            user_id=user_id,
            # This would typically update a confirmation status
        )

        if not success:
            raise HTTPException(status_code=404, detail="Memory not found")

        return {"ok": True, "message": "Memory approved"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Memory approval failed: {str(e)}")


@router.post("/memories/{memory_id}/reject")
async def reject_pending_memory(memory_id: int, user_id: str = "soumya"):
    """Reject a pending memory (delete it)."""
    return await delete_memory(memory_id, user_id)
