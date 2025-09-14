"""
Task management routes for Eclipse Backend

Handles task creation, updates, completion, and retrieval operations.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional, List, Dict, Any
from datetime import datetime

from ...core.dependencies import resolve, ITaskService
from ...services.task_service import TaskService
from ...domain.models import TaskItem, TaskCreateRequest, TaskUpdateRequest, TaskStatus
from ...core.config import settings

router = APIRouter(prefix="", tags=["tasks"])


def require_api_key(api_key: Optional[str] = None):
    """Validate API key if provided in settings."""
    if settings.backend_api_key and api_key != settings.backend_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return api_key


@router.post("/tasks", dependencies=[Depends(require_api_key)])
async def create_task(request: TaskCreateRequest):
    """Create a new task using the service layer."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        # Create task item from request
        task = TaskItem(
            user_id=request.user_id if hasattr(request, 'user_id') else "soumya",
            content=request.content,
            status=TaskStatus.OPEN,
            priority=request.priority or 2,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )

        # Save task using service
        task_id = await task_service.task_repo.add(task)
        return {"ok": True, "id": task_id}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Task creation failed: {str(e)}")


@router.get("/tasks", dependencies=[Depends(require_api_key)])
async def get_tasks(
    user_id: str = "soumya",
    status: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 100
):
    """Get tasks with optional filtering."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        tasks = await task_service.get_tasks(
            user_id=user_id,
            status=status,
            priority=priority,
            limit=limit
        )

        # Convert to dict format for API response
        task_list = []
        for task in tasks:
            task_list.append({
                "id": task.id,
                "user_id": task.user_id,
                "content": task.content,
                "status": task.status,
                "priority": task.priority,
                "due_ts": task.due_ts.isoformat() if task.due_ts else None,
                "completed_at": task.completed_at.isoformat() if task.completed_at else None,
                "source_message": task.source_message,
                "created_at": task.created_at.isoformat(),
                "updated_at": task.updated_at.isoformat()
            })

        return {"tasks": task_list}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve tasks: {str(e)}")


@router.post("/tasks/{task_id}/complete", dependencies=[Depends(require_api_key)])
async def complete_task(task_id: int, user_id: str = "soumya"):
    """Mark a task as completed."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        success = await task_service.update_task_status(
            task_id=task_id,
            user_id=user_id,
            status="completed"
        )

        if not success:
            raise HTTPException(status_code=404, detail="Task not found")

        return {"ok": True, "message": "Task completed successfully"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Task completion failed: {str(e)}")


@router.post("/tasks/extract", dependencies=[Depends(require_api_key)])
async def extract_tasks(
    message: str,
    user_id: str = "soumya",
    context: Optional[str] = None
):
    """Extract tasks from a message."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        tasks = await task_service.extract_tasks_from_message(
            user_id=user_id,
            message=message,
            context=context
        )

        # Convert to response format
        task_list = []
        for task in tasks:
            task_list.append({
                "id": task.id,
                "content": task.content,
                "status": task.status,
                "priority": task.priority,
                "created_at": task.created_at.isoformat()
            })

        return {"tasks": task_list, "count": len(task_list)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Task extraction failed: {str(e)}")


@router.get("/tasks/stats", dependencies=[Depends(require_api_key)])
async def get_task_stats(user_id: str = "soumya"):
    """Get task statistics for a user."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        stats = await task_service.get_task_stats(user_id=user_id)
        return stats

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get task stats: {str(e)}")
