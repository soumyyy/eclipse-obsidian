"""
Chat processing routes for Eclipse Backend

Handles chat message processing, streaming, and conversation management.
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse
from typing import Optional
import json

from ...core.dependencies import resolve, IChatService, ITaskService, IMemoryService, ISessionService
from ...services.chat_service import ChatService
from ...services.task_service import TaskService
from ...services.memory_service import MemoryService
from ...services.session_service import SessionService
from ...domain.models import ChatRequest, ChatResponse, StreamingChatResponse
from ...core.config import settings

router = APIRouter(prefix="", tags=["chat"])


def require_api_key(api_key: Optional[str] = None):
    """Validate API key if provided in settings."""
    if settings.backend_api_key and api_key != settings.backend_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return api_key


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    api_key: Optional[str] = Depends(require_api_key)
):
    """Handle chat requests using the new service layer."""
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message is required")

    chat_service: IChatService = resolve(IChatService)
    task_service: ITaskService = resolve(ITaskService)
    memory_service: IMemoryService = resolve(IMemoryService)
    session_service: ISessionService = resolve(ISessionService)

    try:
        # Process chat request
        response_text, sources, tools_used = await chat_service.process_chat_request(
            user_id=request.user_id,
            message=request.message,
            session_id=request.session_id,
            use_memory=True,
            use_rag=True
        )

        # Handle task extraction if requested
        tasks_created = []
        if request.make_note:
            # Extract tasks from the message
            task_service = resolve(ITaskService)
            extracted_tasks = await task_service.extract_tasks_from_message(
                request.message, request.user_id
            )
            tasks_created = [str(task.id) for task in extracted_tasks]

        # Handle memory creation if requested
        if request.save_fact:
            memory_service = resolve(IMemoryService)
            await memory_service.create_memory(
                user_id=request.user_id,
                content=request.save_fact,
                memory_type="fact"
            )

        return ChatResponse(
            message=response_text,
            session_id=request.session_id,
            sources=sources,
            memories_used=tools_used if "memory" in tools_used else [],
            tasks_created=tasks_created
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat processing failed: {str(e)}")


@router.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    api_key: Optional[str] = Depends(require_api_key)
):
    """Handle streaming chat requests using the new service layer."""
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message is required")

    chat_service: IChatService = resolve(IChatService)

    try:
        # Process streaming chat request
        async def generate_stream():
            try:
                async for chunk in chat_service.process_chat_stream(
                    user_id=request.user_id,
                    message=request.message,
                    session_id=request.session_id,
                    use_memory=True,
                    use_rag=True
                ):
                    yield chunk

                # Yield completion signal
                yield "data: [DONE]\n\n"

            except Exception as e:
                error_msg = json.dumps({
                    "type": "error",
                    "content": f"Streaming failed: {str(e)}"
                })
                yield f"data: {error_msg}\n\n"
                yield "data: [DONE]\n\n"

        return StreamingResponse(
            generate_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            }
        )

    except Exception as e:
        error_msg = f"Streaming failed: {str(e)}"
        return StreamingResponse(
            iter([f"data: {{\"type\":\"error\",\"content\":\"{error_msg}\"}}\n\n", "data: [DONE]\n\n"]),
            media_type="text/event-stream",
            status_code=500
        )
