"""
Task Service - Business logic for task management
"""
from typing import List, Dict, Optional, Any, Tuple
import json
import re
import uuid
from difflib import SequenceMatcher
from datetime import datetime

from ..domain.models import TaskItem, TaskStatus, TaskSuggestionStatus, TaskSuggestion
from ..core.dependencies import resolve, ITaskRepository, ILLMAdapter
from ..core.logging import get_logger
from ..utils.date_utils import parse_due_text_to_ts


logger = get_logger(__name__)

INTENT_LABELS = {"none", "maybe", "definite"}

INTENT_SYSTEM_PROMPT = """You classify whether a user's message requires creating a task.
Reply with exactly one label: none, maybe, or definite.
- none: no actionable request or it's purely conversational.
- maybe: might be a task but missing clarity or sounds like a tentative idea.
- definite: clear actionable request with intent to follow up.
Respond with the label only."""

EXTRACTION_SYSTEM_PROMPT = """You extract actionable tasks from Soumya's message.
Return STRICT JSON matching the schema:
{"tasks": [{"content": "", "priority": "high|medium|low", "confidence": 0.0, "due_text": null, "reason": ""}]}
Guidelines:
- Only create tasks actually requested by the USER.
- Keep tasks concise and actionable.
- Use priority high if urgent/explicitly important, low if optional.
- Include due_text only if the user mentioned timing.
- Set confidence 0..1 reflecting certainty.
- Provide a short reason referencing the user message."""

VALIDATION_SYSTEM_PROMPT = """You verify whether a candidate task faithfully represents the user's request.
Reply with one word: valid, reject, or clarify.
- valid: task exactly captures what the user asked.
- reject: task misinterprets or invents content.
- clarify: more info is needed.
Respond with the label only."""

RULE_PATTERNS = [
    r"\bplease\s+(?:create|add|schedule|remind|set|track)\b",
    r"\b(?:need|have)\s+to\s+[a-z]+",
    r"\b(?:remind|reminder)\b",
    r"\b(?:follow\s*up|call|email|reach out)\b",
    r"\b(?:by|before|on)\s+(?:next|this|tomorrow|today|\d)"
]

NEGATIVE_PATTERNS = [
    r"\bi was\b",
    r"\bi did\b",
    r"\bi already\b",
    r"\bshould i\b",
]


class TaskService:
    """Service for handling task-related business logic"""

    def __init__(self):
        self.task_repo: ITaskRepository = resolve(ITaskRepository)
        self.llm_adapter: ILLMAdapter = resolve(ILLMAdapter)

    # ------------------------------------------------------------------
    # Intent classification
    # ------------------------------------------------------------------
    def _rule_based_intent_score(self, message: str) -> int:
        text = (message or "").lower()
        score = 0
        for pattern in RULE_PATTERNS:
            if re.search(pattern, text):
                score += 1
        for pattern in NEGATIVE_PATTERNS:
            if re.search(pattern, text):
                score -= 1
        if text.count("?") > 1:
            score -= 1
        return score

    async def _llm_task_intent(self, message: str, context: Optional[str] = None) -> str:
        payload = f"USER: {message}\n"
        if context:
            payload += f"CONTEXT: {context}\n"

        response = await self.llm_adapter.chat_completion(
            messages=[
                {"role": "system", "content": INTENT_SYSTEM_PROMPT},
                {"role": "user", "content": payload.strip()}
            ],
            temperature=0.0,
            max_tokens=5
        )

        label = (response or "").strip().lower()
        return label if label in INTENT_LABELS else "maybe"

    async def classify_task_intent(self, message: str, context: Optional[str] = None) -> str:
        score = self._rule_based_intent_score(message)
        if score >= 2:
            return "definite"
        if score <= 0:
            return "none"
        return await self._llm_task_intent(message, context)

    async def extract_tasks_from_message(
        self,
        user_id: str,
        message: str,
        context: Optional[str] = None
    ) -> List[TaskItem]:
        created, _ = await self.auto_capture_tasks(
            user_id=user_id,
            message=message,
            context=context,
            intent_override="definite"
        )
        return created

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

    # ------------------------------------------------------------------
    # Automatic task capture helpers
    # ------------------------------------------------------------------

    async def auto_capture_tasks(
        self,
        user_id: str,
        message: str,
        context: Optional[str] = None,
        intent_override: Optional[str] = None
    ) -> Tuple[List[TaskItem], List[TaskSuggestion]]:
        intent = intent_override or await self.classify_task_intent(message, context)
        if intent == "none":
            logger.info("task.intent", extra={"extra_fields": {"user_id": user_id, "intent": intent}})
            return [], []

        intent_context = context or ""
        candidates = await self._extract_task_candidates(user_id, message, intent_context)
        if not candidates:
            logger.info(
                "task.extract",
                extra={"extra_fields": {"user_id": user_id, "intent": intent, "candidates": 0}}
            )
            return [], []

        existing_tasks = await self.task_repo.get_tasks(user_id=user_id, status=TaskStatus.OPEN, limit=200)
        created: List[TaskItem] = []
        suggestions: List[TaskSuggestion] = []
        pending_suggestions = await self.task_repo.list_task_suggestions(
            user_id=user_id,
            status=TaskSuggestionStatus.PENDING,
            limit=50
        )

        for candidate in candidates:
            content = candidate.get("content", "").strip()
            if not content:
                continue

            confidence = float(candidate.get("confidence") or 0.0)
            judgment = await self._validate_task_candidate(message, candidate)
            if judgment == "reject":
                continue
            if self._is_duplicate_task(content, existing_tasks, created, pending_suggestions, suggestions):
                continue

            should_auto_save = (
                judgment == "valid" and
                confidence >= 0.6 and
                intent == "definite"
            )

            if should_auto_save:
                priority = self._map_priority(candidate.get("priority"))
                due_text = candidate.get("due_text")
                due_dt = None
                if due_text:
                    try:
                        due_epoch = parse_due_text_to_ts(due_text)
                        if due_epoch:
                            due_dt = datetime.utcfromtimestamp(due_epoch)
                    except Exception:
                        due_dt = None

                task_item = TaskItem(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    content=content,
                    status=TaskStatus.OPEN,
                    priority=priority,
                    due_ts=due_dt,
                    source_message=message,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )

                task_id = await self.task_repo.create_task(task_item)
                task_item.id = task_id
                created.append(task_item)

                logger.info(
                    "task.saved",
                    extra={"extra_fields": {"user_id": user_id, "task_id": task_id, "content": content}}
                )
                continue

            mapped_priority = self._map_priority(candidate.get("priority"))
            due_text = candidate.get("due_text")
            due_epoch = parse_due_text_to_ts(due_text) if due_text else None
            due_dt = datetime.utcfromtimestamp(due_epoch) if due_epoch else None

            suggestion_id = await self.task_repo.add_suggested_task(
                user_id=user_id,
                content=content,
                priority=mapped_priority,
                confidence=confidence,
                due_text=due_text,
                due_ts=due_dt,
                reason=candidate.get("reason"),
                source_message=message
            )

            stored = await self.task_repo.get_task_suggestion(suggestion_id, user_id)
            if stored:
                suggestions.append(stored)
            else:
                suggestions.append(TaskSuggestion(
                    id=str(suggestion_id),
                    user_id=user_id,
                    content=content,
                    priority=mapped_priority,
                    confidence=confidence,
                    due_text=due_text,
                    due_ts=due_dt,
                    status=TaskSuggestionStatus.PENDING,
                    reason=candidate.get("reason"),
                    source_message=message,
                    created_at=datetime.utcnow()
                ))

            logger.info(
                "task.suggested",
                extra={"extra_fields": {"user_id": user_id, "suggestion_id": suggestion_id, "content": content}}
            )

        return created, suggestions

    async def _extract_task_candidates(self, user_id: str, message: str, context: str) -> List[Dict[str, Any]]:
        existing_tasks = await self.task_repo.get_tasks(user_id=user_id, status=TaskStatus.OPEN, limit=20)
        existing_summary = ", ".join(task.content for task in existing_tasks[:10])

        payload_lines = [f"USER: {message}"]
        if context:
            payload_lines.append(f"ASSISTANT REPLY: {context}")
        if existing_summary:
            payload_lines.append(f"EXISTING TASKS: {existing_summary}")

        response = await self.llm_adapter.chat_completion(
            messages=[
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": "\n".join(payload_lines)}
            ],
            temperature=0.1,
            max_tokens=600
        )

        try:
            data = json.loads(response) if response else {"tasks": []}
        except Exception:
            data = {"tasks": []}

        tasks = data.get("tasks") or []
        results: List[Dict[str, Any]] = []
        for item in tasks:
          content = (item.get("content") or "").strip()
          if not content:
              continue
          results.append({
              "content": content,
              "priority": item.get("priority", "medium"),
              "confidence": float(item.get("confidence") or 0.0),
              "due_text": item.get("due_text"),
              "reason": item.get("reason", "")
          })

        return results

    async def _validate_task_candidate(self, message: str, candidate: Dict[str, Any]) -> str:
        payload = (
            f"USER MESSAGE: {message}\n"
            f"CANDIDATE TASK: {candidate.get('content', '')}\n"
            f"RATIONALE: {candidate.get('reason', '')}"
        )

        response = await self.llm_adapter.chat_completion(
            messages=[
                {"role": "system", "content": VALIDATION_SYSTEM_PROMPT},
                {"role": "user", "content": payload}
            ],
            temperature=0.0,
            max_tokens=5
        )

        verdict = (response or "").strip().lower()
        if verdict not in {"valid", "reject", "clarify"}:
            return "clarify"
        return verdict

    def _is_duplicate_task(
        self,
        content: str,
        existing_tasks: List[TaskItem],
        newly_created: List[TaskItem],
        pending_suggestions: List[TaskSuggestion],
        new_suggestions: List[TaskSuggestion]
    ) -> bool:
        norm_candidate = self._normalize_task_text(content)
        compare_items = [t.content for t in existing_tasks] + [t.content for t in newly_created] + [s.content for s in pending_suggestions] + [s.content for s in new_suggestions]
        for existing_content in compare_items:
            norm_existing = self._normalize_task_text(existing_content)
            ratio = SequenceMatcher(None, norm_candidate, norm_existing).ratio()
            if ratio >= 0.85:
                return True
        return False

    @staticmethod
    def _normalize_task_text(content: str) -> str:
        text = content.strip().lower()
        text = re.sub(r"[^a-z0-9\s]", "", text)
        text = re.sub(r"\s+", " ", text)
        return text

    @staticmethod
    def _map_priority(priority: Optional[str]) -> int:
        if isinstance(priority, int):
            return max(1, min(priority, 3))
        mapping = {"high": 1, "medium": 2, "low": 3}
        return mapping.get((priority or "medium").lower(), 2)

    async def list_task_suggestions(
        self,
        user_id: str,
        status: str = "pending",
        limit: int = 50
    ) -> List[TaskSuggestion]:
        try:
            status_value = TaskSuggestionStatus(status).value
        except Exception:
            status_value = TaskSuggestionStatus.PENDING.value
        return await self.task_repo.list_task_suggestions(
            user_id=user_id,
            status=status_value,
            limit=limit
        )

    async def approve_task_suggestion(
        self,
        suggestion_id: str,
        user_id: str
    ) -> Optional[TaskItem]:
        suggestion = await self.task_repo.get_task_suggestion(suggestion_id, user_id)
        if not suggestion or suggestion.status != TaskSuggestionStatus.PENDING:
            return None

        task = TaskItem(
            id=str(uuid.uuid4()),
            user_id=user_id,
            content=suggestion.content,
            status=TaskStatus.OPEN,
            priority=suggestion.priority,
            due_ts=suggestion.due_ts,
            source_message=suggestion.source_message,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )

        task_id = await self.task_repo.create_task(task)
        task.id = task_id

        await self.task_repo.update_task_suggestion(
            suggestion_id,
            user_id,
            {"status": TaskSuggestionStatus.APPROVED.value}
        )

        logger.info(
            "task.suggestion.approved",
            extra={"extra_fields": {"user_id": user_id, "suggestion_id": suggestion_id, "task_id": task_id}}
        )

        return task

    async def reject_task_suggestion(
        self,
        suggestion_id: str,
        user_id: str
    ) -> bool:
        updated = await self.task_repo.update_task_suggestion(
            suggestion_id,
            user_id,
            {"status": TaskSuggestionStatus.REJECTED.value}
        )
        if updated:
            logger.info(
                "task.suggestion.rejected",
                extra={"extra_fields": {"user_id": user_id, "suggestion_id": suggestion_id}}
            )
        return updated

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
