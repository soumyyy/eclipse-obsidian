"""
Task Service - Business logic for task management
"""
from typing import List, Dict, Optional, Any
import re
import uuid
from datetime import datetime

from ..domain.models import TaskItem, TaskStatus
from ..core.dependencies import resolve, ITaskRepository, ILLMAdapter


class TaskService:
    """Service for handling task-related business logic"""

    def __init__(self):
        self.task_repo: ITaskRepository = resolve(ITaskRepository)
        self.llm_adapter: ILLMAdapter = resolve(ILLMAdapter)

    async def extract_tasks_from_message(
        self,
        user_id: str,
        message: str,
        context: Optional[str] = None
    ) -> List[TaskItem]:
        """
        Extract tasks from a message using LLM

        Args:
            user_id: User identifier
            message: Message to analyze for tasks
            context: Optional context about the conversation

        Returns:
            List of extracted tasks
        """
        # Build prompt for task extraction
        prompt = self._build_task_extraction_prompt(message, context)

        # Use LLM to extract tasks
        response = await self.llm_adapter.chat_completion([
            {"role": "system", "content": "You are a task extraction assistant. Extract actionable tasks from the user's message and return them in JSON format."},
            {"role": "user", "content": prompt}
        ])

        # Parse the response to extract tasks
        tasks = self._parse_task_response(response)

        # Save extracted tasks
        saved_tasks = []
        for task in tasks:
            # Generate ID first (similar to session service)
            task_id = str(uuid.uuid4())

            # Convert priority string to integer if needed
            priority_value = task.get("priority", 2)
            if isinstance(priority_value, str):
                priority_map = {"high": 1, "medium": 2, "low": 3}
                priority_value = priority_map.get(priority_value.lower(), 2)

            task_item = TaskItem(
                id=task_id,
                user_id=user_id,
                content=task["content"],
                status=TaskStatus.OPEN,
                priority=priority_value,
                source_message=message,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )

            await self.task_repo.create_task(task_item)
            saved_tasks.append(task_item)

        return saved_tasks

    async def get_tasks(
        self,
        user_id: str,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        limit: int = 100
    ) -> List[TaskItem]:
        """Get tasks with optional filtering"""
        status_enum: Optional[TaskStatus] = None
        if status:
            try:
                status_enum = TaskStatus(status)
            except Exception:
                # tolerate unknown status by not filtering
                status_enum = None

        return await self.task_repo.get_tasks(
            user_id=user_id,
            status=status_enum,
            limit=limit
        )

    async def create_task(
        self,
        user_id: str,
        content: str,
        priority: int | None = 2,
        due_text: Optional[str] = None
    ) -> TaskItem:
        """Create a task and persist it via repository."""
        task = TaskItem(
            id=str(uuid.uuid4()),
            user_id=user_id,
            content=content,
            status=TaskStatus.OPEN,
            priority=priority or 2,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        task_id = await self.task_repo.create_task(task)
        task.id = task_id
        return task

    async def update_task_status(
        self,
        task_id: int,
        user_id: str,
        status: str
    ) -> bool:
        """Update a task's status."""
        # Normalize status string
        norm = (status or "").lower()
        if norm in ("completed", "done"):
            return await self.task_repo.complete_task(str(task_id), user_id)
        # Map to enum when updating
        try:
            ts = TaskStatus(norm)
        except Exception:
            ts = TaskStatus.OPEN
        return await self.task_repo.update_task(str(task_id), user_id, {"status": ts})

    async def delete_task(self, task_id: int, user_id: str) -> bool:
        """Delete a task"""
        return await self.task_repo.delete_task(str(task_id), user_id)

    async def get_task_stats(self, user_id: str) -> Dict[str, Any]:
        """Get task statistics for a user"""
        tasks = await self.task_repo.get_tasks(user_id=user_id, limit=1000)

        stats = {
            "total_tasks": len(tasks),
            "status_counts": {},
            "priority_counts": {},
            "recent_tasks": []
        }

        # Count by status and priority
        for task in tasks:
            status = task.status
            priority = task.priority

            stats["status_counts"][status] = stats["status_counts"].get(status, 0) + 1
            stats["priority_counts"][priority] = stats["priority_counts"].get(priority, 0) + 1

        # Get recent tasks (last 10)
        recent_tasks = sorted(tasks, key=lambda x: x.created_at, reverse=True)[:10]
        stats["recent_tasks"] = [
            {
                "id": task.id,
                "content": task.content[:100] + "..." if len(task.content) > 100 else task.content,
                "status": task.status,
                "priority": task.priority,
                "created_at": task.created_at.isoformat()
            }
            for task in recent_tasks
        ]

        return stats

    def _build_task_extraction_prompt(self, message: str, context: Optional[str] = None) -> str:
        """Build the prompt for task extraction"""
        prompt = f"""
Analyze this message and extract any actionable tasks or to-dos:

Message: "{message}"

Instructions:
- Look for explicit tasks (e.g., "I need to...", "Please...", "Can you...")
- Look for implicit tasks (e.g., questions that imply action needed)
- Extract clear, actionable items
- Assign appropriate priority (high, medium, low)
- Return as JSON array of tasks

Return format:
[
  {{
    "content": "Task description",
    "priority": "high|medium|low"
  }}
]
"""

        if context:
            prompt += f"\n\nAdditional context: {context}"

        return prompt

    def _parse_task_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse the LLM response to extract tasks"""
        try:
            # Try to extract JSON from the response
            json_match = re.search(r'\[.*\]', response, re.DOTALL)
            if json_match:
                import json
                tasks = json.loads(json_match.group())
                return tasks
        except Exception as e:
            print(f"Failed to parse task response: {e}")

        # Fallback: try to extract tasks using simple heuristics
        return self._extract_tasks_heuristically(response)

    def _extract_tasks_heuristically(self, response: str) -> List[Dict[str, Any]]:
        """Fallback task extraction using heuristics"""
        tasks = []

        # Simple pattern matching for common task indicators
        task_patterns = [
            r'(?:need to|should|must|have to)\s+(.+?)(?:\n|$|;)',
            r'(?:please|can you)\s+(.+?)(?:\n|$|;)',
            r'(?:remind me to|don\'t forget to)\s+(.+?)(?:\n|$|;)',
        ]

        for pattern in task_patterns:
            matches = re.findall(pattern, response, re.IGNORECASE)
            for match in matches:
                if len(match.strip()) > 10:  # Only meaningful tasks
                    tasks.append({
                        "content": match.strip(),
                        "priority": "medium"
                    })

        return tasks[:5]  # Limit to 5 tasks
