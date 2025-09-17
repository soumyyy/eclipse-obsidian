"""
Task management routes for Eclipse Backend

Handles task creation, updates, completion, and retrieval operations.
"""

from fastapi import APIRouter, HTTPException, Depends, Request
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel

from ...core.dependencies import resolve, ITaskService
from ...services.task_service import TaskService
from ...domain.models import TaskItem, TaskCreateRequest, TaskUpdateRequest, TaskStatus
from ...core.config import settings

router = APIRouter(prefix="", tags=["tasks"])

class TaskExtractRequest(BaseModel):
    message: str
    user_id: str = "soumya"
    context: Optional[str] = None


@router.post("/tasks")
async def create_task(request: TaskCreateRequest):
    """Create a new task using the service layer."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        user_id = getattr(request, 'user_id', 'soumya')
        task = await task_service.create_task(
            user_id=user_id,
            content=request.content,
            priority=request.priority
        )
        return {"ok": True, "id": task.id}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Task creation failed: {str(e)}")


@router.get("/tasks")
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
            # due_ts as epoch seconds for frontend rendering
            due_epoch = None
            if getattr(task, 'due_ts', None):
                try:
                    if hasattr(task.due_ts, 'timestamp'):
                        due_epoch = int(task.due_ts.timestamp())
                    else:
                        due_epoch = int(task.due_ts)
                except Exception:
                    due_epoch = None

            created_ts = None
            try:
                created_ts = int(task.created_at.timestamp()) if task.created_at else None
            except Exception:
                created_ts = None

            task_list.append({
                "id": task.id,
                "user_id": task.user_id,
                "content": task.content,
                "status": task.status.value if isinstance(task.status, TaskStatus) else task.status,
                "priority": task.priority,
                "due_ts": due_epoch,
                "created_ts": created_ts,
                "completed_at": task.completed_at.isoformat() if task.completed_at else None,
                "source_message": task.source_message,
                "created_at": task.created_at.isoformat(),
                "updated_at": task.updated_at.isoformat()
            })

        return {"ok": True, "tasks": task_list}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve tasks: {str(e)}")


@router.post("/tasks/{task_id}/complete")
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


@router.post("/tasks/extract")
async def extract_tasks(req: Request):
    """Extract tasks from a message."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        message = None
        user_id = "soumya"
        context = None

        # Try JSON body first
        try:
            body = await req.json()
            message = body.get("message")
            user_id = body.get("user_id", user_id)
            context = body.get("context")
        except Exception:
            # Fallback to form-encoded
            form = await req.form()
            message = form.get("message")
            user_id = form.get("user_id") or user_id
            context = form.get("context")

        if not message or not str(message).strip():
            raise HTTPException(status_code=400, detail="message is required")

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


@router.get("/tasks/stats")
async def get_task_stats(user_id: str = "soumya"):
    """Get task statistics for a user."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        stats = await task_service.get_task_stats(user_id=user_id)
        return stats

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get task stats: {str(e)}")
