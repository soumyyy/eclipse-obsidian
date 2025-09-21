"""
Domain Models for Eclipse Backend

This module defines all Pydantic models used throughout the application.
These represent the core business entities and data structures.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel, Field, validator
from enum import Enum


# Enums
class MemoryType(str, Enum):
    """Types of memories that can be stored."""
    FACT = "fact"
    PREFERENCE = "preference"
    TASK = "task"
    SUMMARY = "summary"
    CONTACT = "contact"
    LINK = "link"
    NOTE = "note"  # Legacy compatibility


class TaskStatus(str, Enum):
    """Status values for tasks."""
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    DONE = "done"  # Legacy compatibility


class TaskSuggestionStatus(str, Enum):
    """Status values for task suggestions."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class MessageRole(str, Enum):
    """Roles for chat messages."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


# Base models
class BaseEntity(BaseModel):
    """Base model with common fields."""
    id: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None

    @validator('updated_at', pre=True, always=True)
    def set_updated_at(cls, v):
        return v or datetime.utcnow()


# Chat models
class ChatMessage(BaseModel):
    """Represents a single chat message."""
    id: Optional[str] = None
    role: MessageRole
    content: str
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    formatted: bool = False
    timestamp: Optional[datetime] = None
    seq: Optional[int] = None
    client_message_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    @validator('timestamp', pre=True, always=True)
    def set_timestamp(cls, v):
        return v or datetime.utcnow()


class ChatSession(BaseEntity):
    """Represents a chat session."""
    title: str
    user_id: str
    last_message: Optional[str] = None
    message_count: int = 0
    is_active: bool = True
    status: str = "active"
    version: int = 1
    archived_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat() + "Z"
        }


# Memory models
class MemoryItem(BaseEntity):
    """Represents a memory item."""
    user_id: str
    memory_type: MemoryType
    content: str
    priority: int = Field(default=2, ge=1, le=3)  # 1=high, 2=medium, 3=low
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    ttl_days: Optional[int] = None
    due_text: Optional[str] = None
    due_ts: Optional[datetime] = None
    canonical_key: str = ""
    source: str = "user"
    tags: Optional[List[str]] = None

    @validator('canonical_key', pre=True, always=True)
    def generate_canonical_key(cls, v, values):
        if v:
            return v
        # Generate canonical key from content
        content = values.get('content', '')
        return content.lower().strip()[:50].replace(' ', '_')


class MemorySearchResult(BaseModel):
    """Result of a memory search operation."""
    memories: List[MemoryItem]
    total_count: int
    search_query: Optional[str] = None
    search_filters: Optional[Dict[str, Any]] = None


# Task models
class TaskItem(BaseEntity):
    """Represents a task item."""
    user_id: str
    content: str
    status: TaskStatus = TaskStatus.OPEN
    priority: int = Field(default=2, ge=1, le=3)  # 1=high, 2=medium, 3=low
    due_ts: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    source_message: Optional[str] = None

    @validator('completed_at', always=True)
    def set_completed_at(cls, v, values):
        status = values.get('status')
        if status == TaskStatus.COMPLETED and not v:
            return datetime.utcnow()
        return v


class TaskSuggestion(BaseModel):
    """Suggested task awaiting confirmation."""
    id: str
    user_id: str
    content: str
    priority: int = Field(default=2, ge=1, le=3)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    due_text: Optional[str] = None
    due_ts: Optional[datetime] = None
    status: TaskSuggestionStatus = TaskSuggestionStatus.PENDING
    reason: Optional[str] = None
    source_message: Optional[str] = None
    created_at: datetime


class TaskCreateRequest(BaseModel):
    """Request model for creating a task."""
    content: str
    priority: Optional[int] = 2
    due_text: Optional[str] = None


class TaskUpdateRequest(BaseModel):
    """Request model for updating a task."""
    content: Optional[str] = None
    status: Optional[TaskStatus] = None
    priority: Optional[int] = None
    due_text: Optional[str] = None


# Chat request/response models
class ChatRequest(BaseModel):
    """Request model for chat operations."""
    message: str
    user_id: str = "soumya"
    session_id: Optional[str] = None
    make_note: Optional[str] = None
    save_fact: Optional[str] = None
    stream: bool = True
    use_memory: bool = True
    use_rag: bool = True


class ChatResponse(BaseModel):
    """Response model for chat operations."""
    message: str
    session_id: Optional[str] = None
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    memories_used: List[str] = Field(default_factory=list)
    tasks_created: List[str] = Field(default_factory=list)
    task_suggestions: List[str] = Field(default_factory=list)


class StreamingChatResponse(BaseModel):
    """Response model for streaming chat operations."""
    type: str  # "start", "delta", "final_md", "final", "done"
    content: Optional[str] = None
    data: Optional[Dict[str, Any]] = None


# Session management models
class SessionCreateRequest(BaseModel):
    """Request model for creating a session."""
    title: str = "New Chat"
    user_id: str = "soumya"


class SessionUpdateRequest(BaseModel):
    """Request model for updating a session."""
    title: Optional[str] = None
    is_active: Optional[bool] = None


class SessionHistoryResponse(BaseModel):
    """Response model for session history."""
    session: ChatSession
    messages: List[ChatMessage]
    total_messages: int


# Health and monitoring models
class HealthStatus(BaseModel):
    """Health status information."""
    status: str  # "healthy", "degraded", "unhealthy"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    version: str = "1.0.0"
    components: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class ComponentHealth(BaseModel):
    """Individual component health information."""
    status: str
    message: str
    details: Optional[Dict[str, Any]] = None
    last_check: datetime = Field(default_factory=datetime.utcnow)


# API response models
class APIResponse(BaseModel):
    """Generic API response wrapper."""
    success: bool
    data: Optional[Any] = None
    message: Optional[str] = None
    errors: Optional[List[str]] = None


class PaginatedResponse(BaseModel):
    """Paginated response wrapper."""
    items: List[Any]
    total: int
    page: int = 1
    page_size: int = 50
    has_more: bool = False


# Configuration validation models
class ValidationError(BaseModel):
    """Validation error information."""
    field: str
    message: str
    value: Optional[Any] = None


class ValidationResult(BaseModel):
    """Result of validation operations."""
    is_valid: bool
    errors: List[ValidationError] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
