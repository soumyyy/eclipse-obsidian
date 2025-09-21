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
from ...domain.models import TaskItem, TaskCreateRequest, TaskUpdateRequest, TaskStatus, TaskSuggestionStatus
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
            # Not exposing due date/time in response per request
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
                # hidden from UI: due_ts
                "created_ts": created_ts,
                # hide backend timestamps and completion time in response
                # "completed_at": None,
                # "created_at": None,
                # "updated_at": None,
                "source_message": task.source_message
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


@router.get("/tasks/suggestions")
async def get_task_suggestions(
    user_id: str = "soumya",
    status: str = "pending",
    limit: int = 20
):
    """Fetch pending task suggestions."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        suggestions = await task_service.list_task_suggestions(
            user_id=user_id,
            status=status,
            limit=limit
        )

        payload = []
        for s in suggestions:
            payload.append({
                "id": s.id,
                "content": s.content,
                "priority": s.priority,
                "confidence": s.confidence,
                "due_text": s.due_text,
                "due_ts": s.due_ts.isoformat() if s.due_ts else None,
                "status": s.status.value,
                "reason": s.reason,
                "source_message": s.source_message,
                "created_at": s.created_at.isoformat()
            })

        return {"ok": True, "suggestions": payload}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve task suggestions: {str(e)}")


@router.post("/tasks/suggestions/{suggestion_id}/approve")
async def approve_task_suggestion(suggestion_id: int, user_id: str = "soumya"):
    """Approve a suggested task and convert it to an actual task."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        result = await task_service.approve_task_suggestion(str(suggestion_id), user_id)
        if not result:
            raise HTTPException(status_code=404, detail="Suggestion not found")

        return {"ok": True, "task_id": result.id}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to approve suggestion: {str(e)}")


@router.post("/tasks/suggestions/{suggestion_id}/reject")
async def reject_task_suggestion(suggestion_id: int, user_id: str = "soumya"):
    """Reject a suggested task."""
    task_service: ITaskService = resolve(ITaskService)

    try:
        success = await task_service.reject_task_suggestion(str(suggestion_id), user_id)
        if not success:
            raise HTTPException(status_code=404, detail="Suggestion not found")

        return {"ok": True}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to reject suggestion: {str(e)}")
