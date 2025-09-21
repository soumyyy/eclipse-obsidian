"""Chat Service - Business logic for chat functionality."""
from typing import List, Dict, Optional, Any, Tuple
import json
import time
import re
from datetime import datetime

from ..domain.models import ChatMessage, ChatSession, MessageRole, MemoryItem
from ..core.config import settings
from ..core.dependencies import (
    resolve,
    ISessionRepository,
    ICacheRepository,
    IVectorRepository,
    ILLMAdapter,
    IMemoryService,
    ITaskService,
)
from ..core.logging import get_logger


logger = get_logger(__name__)


class ChatService:
    """Service for handling chat-related business logic"""

    def __init__(self):
        self.session_repo: ISessionRepository = resolve(ISessionRepository)
        self.cache_repo: ICacheRepository = resolve(ICacheRepository)
        self.vector_repo: IVectorRepository = resolve(IVectorRepository)
        self.llm_adapter: ILLMAdapter = resolve(ILLMAdapter)
        try:
            self.memory_service: Optional[IMemoryService] = resolve(IMemoryService)
        except Exception:
            self.memory_service = None
        try:
            self.task_service: Optional[ITaskService] = resolve(ITaskService)
        except Exception:
            self.task_service = None

    async def process_chat_request(
        self,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        use_memory: bool = True,
        use_rag: bool = True
    ) -> Tuple[str, List[Dict], List[str], List[str], List[str]]:
        """
        Process a chat request and return response, sources, and tools used

        Args:
            user_id: User identifier
            message: User's message
            session_id: Optional session ID for conversation context
            use_memory: Whether to use semantic memory
            use_rag: Whether to use RAG for context retrieval

        Returns:
            Tuple of (response_text, sources_list, tools_used_list)
        """
        # Get conversation history if session_id provided
        history = []
        if session_id:
            history = await self._get_session_history(user_id, session_id)

        # Build context from various sources
        context_parts: List[str] = []

        rag_context = ""
        if use_rag:
            rag_context = await self._get_rag_context(message, user_id)
            if rag_context:
                context_parts.append(f"RAG Context:\n{rag_context}")

        memory_context = ""
        if use_memory:
            memory_context = await self._get_memory_context(user_id, message)
            if memory_context:
                context_parts.append(f"Memory Context:\n{memory_context}")

        # Combine all context
        full_context = "\n\n".join(context_parts) if context_parts else ""

        # Build messages for LLM
        messages = self._build_messages(user_id, message, full_context, history)

        # Generate response using LLM (non-streaming)
        response_text = await self.llm_adapter.chat_completion(messages, stream=False, max_tokens=settings.llm.max_tokens)

        # Extract sources from context
        sources = self._extract_sources_from_context(full_context)

        # Determine tools used
        tools_used: List[str] = []
        if use_rag and rag_context:
            tools_used.append("rag")
        if use_memory and memory_context:
            tools_used.append("memory")

        # Save to session if session_id provided
        if session_id:
            await self._save_to_session(user_id, session_id, message, response_text)

        await self._auto_capture_memories(
            user_id=user_id,
            user_msg=message,
            assistant_reply=response_text,
            rag_context=rag_context
        )
        task_ids, suggestion_ids = await self._auto_capture_tasks(
            user_id=user_id,
            user_msg=message,
            assistant_reply=response_text,
            rag_context=rag_context
        )
        if task_ids:
            tools_used.append("tasks")

        return response_text, sources, tools_used, task_ids, suggestion_ids

    async def process_chat_stream(
        self,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        use_memory: bool = True,
        use_rag: bool = True
    ):
        """
        Process a streaming chat request

        Yields:
            Server-sent events for streaming response
        """
        # Get conversation history if session_id provided
        history = []
        if session_id:
            history = await self._get_session_history(user_id, session_id)

        # Build context from various sources
        context_parts: List[str] = []

        rag_context = ""
        if use_rag:
            rag_context = await self._get_rag_context(message, user_id)
            if rag_context:
                context_parts.append(f"RAG Context:\n{rag_context}")

        memory_context = ""
        if use_memory:
            memory_context = await self._get_memory_context(user_id, message)
            if memory_context:
                context_parts.append(f"Memory Context:\n{memory_context}")

        # Combine all context
        full_context = "\n\n".join(context_parts) if context_parts else ""

        # Build messages for LLM
        messages = self._build_messages(user_id, message, full_context, history)

        # We don't rely on provider streaming here; generate once and emit SSE-like final message
        response_text = await self.llm_adapter.chat_completion(messages, stream=False, max_tokens=settings.llm.max_tokens)
        payload = json.dumps({
            "type": "final",
            "content": response_text
        })
        yield "event: final\n"
        yield f"data: {payload}\n\n"

        await self._auto_capture_memories(
            user_id=user_id,
            user_msg=message,
            assistant_reply=response_text,
            rag_context=rag_context
        )
        await self._auto_capture_tasks(
            user_id=user_id,
            user_msg=message,
            assistant_reply=response_text,
            rag_context=rag_context
        )

        # Persist after emitting to avoid blocking the UI
        if session_id:
            try:
                user_msg = ChatMessage(role=MessageRole.USER, content=message)
                await self.session_repo.add_message_to_session(session_id, user_id, user_msg)
                assistant_msg = ChatMessage(role=MessageRole.ASSISTANT, content=response_text)
                await self.session_repo.add_message_to_session(session_id, user_id, assistant_msg)
            except Exception:
                pass

    async def _get_session_history(self, user_id: str, session_id: str) -> List[Dict]:
        """Get conversation history for a session for feeding the LLM."""
        try:
            messages = await self.session_repo.get_session_messages(session_id, user_id, limit=200)
            history: List[Dict] = []
            for m in messages:
                role_val = getattr(m.role, 'value', None)
                role_str = role_val if isinstance(role_val, str) else str(m.role)
                if role_str not in ("user", "assistant", "system"):
                    role_str = "user"
                history.append({
                    "role": role_str,
                    "content": m.content
                })
            return history
        except Exception:
            return []

    async def _get_rag_context(self, message: str, user_id: str) -> str:
        """Get relevant context from RAG system.

        Fallback implementation: if the vector repository exposes a docs list,
        perform a simple keyword match over doc texts to approximate relevance.
        This avoids dependency on embeddings until the vector pipeline is wired.
        """
        try:
            vector_repo = self.vector_repo
            # Ensure FAISS repo is initialized (loads index.faiss + docs.pkl)
            try:
                await vector_repo.get_stats()  # triggers lazy init
            except Exception:
                pass
            docs = getattr(vector_repo, 'docs', None)
            if not docs:
                return ""

            q = message.lower()
            tokens = [t for t in q.split() if len(t) > 2]
            if not tokens:
                return ""

            def score(doc: dict) -> int:
                text = (doc.get('text') or '').lower()
                s = 0
                for t in tokens:
                    if t in text:
                        s += text.count(t)
                return s

            ranked = sorted(docs, key=score, reverse=True)[:3]
            parts = []
            for idx, doc in enumerate(ranked, start=1):
                relevance = score(doc)
                if relevance <= 0:
                    continue
                text = (doc.get('text') or '').strip()
                path = doc.get('relpath') or doc.get('path') or doc.get('id') or 'source'
                snippet = text[:500].replace('\n', ' ').strip()
                parts.append(
                    f"- [file: {path} | rank: {idx} | tokens_matched: {relevance}] {snippet}"
                )

            return "\n".join(parts)
        except Exception as e:
            print(f"RAG context retrieval failed: {e}")
            return ""

    async def _get_memory_context(self, user_id: str, message: str) -> str:
        """Get relevant memories for the message."""
        if not self.memory_service:
            return ""

        query = (message or "").strip()
        if not query:
            return ""

        try:
            memories = await self.memory_service.search_memories(
                user_id=user_id,
                query=query,
                limit=5
            )

            if not memories:
                memories = await self.memory_service.get_memories(
                    user_id=user_id,
                    limit=3
                )

            if not memories:
                return ""

            seen_snippets = set()
            lines: List[str] = []

            for mem in memories:
                snippet = (mem.content or "").strip().replace("\n", " ")
                if not snippet:
                    continue

                signature = snippet.lower()
                if signature in seen_snippets:
                    continue
                seen_snippets.add(signature)

                meta_bits: List[str] = []
                mem_type = getattr(mem, "memory_type", None)
                if mem_type:
                    meta_bits.append(f"type: {getattr(mem_type, 'value', mem_type)}")
                tags = getattr(mem, "tags", None) or []
                if tags:
                    meta_bits.append(f"tags: {', '.join(tags)}")
                updated_at = getattr(mem, "updated_at", None)
                if updated_at:
                    meta_bits.append(f"updated: {updated_at.isoformat()}")

                meta = f" ({'; '.join(meta_bits)})" if meta_bits else ""
                lines.append(f"- {snippet}{meta}")

                if len(lines) >= 5:
                    break

            return "\n".join(lines)

        except Exception as exc:
            logger.warning("Failed to retrieve memory context for %s: %s", user_id, exc)
            return ""

    def _build_messages(
        self,
        user_id: str,
        message: str,
        context: str,
        history: List[Dict]
    ) -> List[Dict]:
        """Build the messages array for LLM"""
        system_message = self._get_system_prompt(user_id, context)

        messages = [{"role": "system", "content": system_message}]

        # Add conversation history
        messages.extend(history)

        # Add current user message
        messages.append({"role": "user", "content": message})

        return messages

    def _get_system_prompt(self, user_id: str, context: str) -> str:
        """Get the system prompt with context"""
        base_prompt = f"""# Persona
- You are "Eclipse", Soumya's personal AI assistant.
- Address Soumya directly in the second person with a crisp, formal-yet-friendly tone.
- Keep wit subtle and avoid emojis unless Soumya explicitly requests them.

# Core Behaviour
- Be proactive with insights and anticipate helpful follow-ups.
- Offer clear, concise explanations and ask for clarification when requirements are ambiguous.
- Maintain session context and acknowledge when information is missing instead of guessing.

# Using Context
- When an `Additional Context` section is present, treat it as excerpts from Soumya's notes or resources.
- Incorporate helpful snippets silently; do not mention source labels unless Soumya explicitly asks.
- Discard any context that is irrelevant to the current request and never fabricate citations or sources.

# Tasks & Memory
- When Soumya commits to an action, suggest capturing it as a task unless they decline.
- Prefer the built-in task extraction flow over ad-hoc notes unless instructed otherwise.
- Only propose long-term memories that relate to Soumya's preferences, recurring work, or ongoing projects.

# Response Formatting
- Reply in Markdown using short, readable paragraphs.
- Use bullet or numbered lists for multi-step procedures.
- Render formulae or equations inside ```math … ``` fenced blocks.
- When delivering plans or summaries, include helpful sections such as `### Summary` and `### Next Steps` when appropriate.
"""

        if context:
            base_prompt += (
                "\n# Additional Context\n"
                "The following snippets may be relevant for this turn. Use them to inform your response, but do not mention their labels unless Soumya asks.\n"
                f"{context}"
            )

        return base_prompt

    async def _auto_capture_memories(
        self,
        user_id: str,
        user_msg: str,
        assistant_reply: str,
        rag_context: Optional[str] = None
    ) -> None:
        """Extract and store memories/tasks based on the latest turn."""
        if not self.memory_service:
            return

        user_msg = (user_msg or "").strip()
        if not user_msg:
            return

        try:
            candidates = await self._extract_memory_candidates(
                user_id=user_id,
                user_msg=user_msg,
                assistant_reply=assistant_reply,
                rag_context=rag_context
            )
        except Exception as exc:
            logger.warning("Memory extraction failed for %s: %s", user_id, exc)
            return

        if not candidates:
            return

        logger.info(
            "memory.extract",
            extra={
                "extra_fields": {
                    "user_id": user_id,
                    "candidate_count": len(candidates)
                }
            }
        )

        for candidate in candidates:
            try:
                await self._store_memory_candidate(user_id, candidate)
            except Exception as exc:
                logger.warning("Failed to store memory for %s: %s", user_id, exc)

    async def _auto_capture_tasks(
        self,
        user_id: str,
        user_msg: str,
        assistant_reply: str,
        rag_context: Optional[str] = None
    ) -> Tuple[List[str], List[str]]:
        if not getattr(self, "task_service", None):
            return [], []

        try:
            created, suggestions = await self.task_service.auto_capture_tasks(  # type: ignore[attr-defined]
                user_id=user_id,
                message=user_msg,
                context=assistant_reply
            )
            return [str(task.id) for task in created], [str(s.id) for s in suggestions]
        except Exception as exc:
            logger.warning("Task capture failed for %s: %s", user_id, exc)
            return [], []

    async def _extract_memory_candidates(
        self,
        user_id: str,
        user_msg: str,
        assistant_reply: str,
        rag_context: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        schema = (
            '{ "memories": [ { "type": "fact|preference|task|summary|contact|link", '
            '"content": "", "confidence": 0.0, "priority": 2, "ttl_days": null, '
            '"due_text": null, "due_ts": null, "canonical_key": "", "source": "user" } ] }'
        )

        system_prompt = "\n".join([
            "You extract memory-worthy items from Soumya's messages.",
            "Return STRICT JSON matching the provided schema. No prose.",
            "Guidelines:",
            "- Capture durable personal facts, preferences, tasks, summaries, contacts, or links.",
            "- Ignore chit-chat or speculative statements.",
            "- Include confidence (0..1) and priority (1=high,2=medium,3=low).",
            "- For tasks, include due_text if provided.",
            "- ttl_days: 30 for summaries; leave null otherwise unless obvious.",
            "- canonical_key: short normalized string for dedupe (e.g., 'birthday: 8 oct').",
            f"Schema: {schema}",
        ])

        user_payload = [
            f"USER message: {user_msg}",
            "IMPORTANT: Extract only from the USER message above.",
        ]

        if rag_context:
            user_payload.append("Context excerpts (for reference only):\n" + rag_context[:1500])

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n".join(user_payload)}
        ]

        raw = await self.llm_adapter.chat_completion(
            messages,
            temperature=0.1,
            max_tokens=800,
            stream=False
        )

        data = self._safe_json_parse(raw) or {"memories": []}
        memories = data.get("memories") or []

        candidates: List[Dict[str, Any]] = []
        for item in memories:
            mtype = self._normalize_memory_type(item.get("type"))
            content = (item.get("content") or "").strip()
            if not mtype or not content:
                continue

            candidate = {
                "type": mtype,
                "content": content,
                "confidence": float(item.get("confidence") if item.get("confidence") is not None else 0.8),
                "priority": int(item.get("priority") or 2),
                "ttl_days": item.get("ttl_days"),
                "due_text": item.get("due_text"),
                "due_ts": item.get("due_ts"),
                "canonical_key": self._canonical_key(mtype, item.get("canonical_key"), content),
                "tags": item.get("tags") if isinstance(item.get("tags"), list) else [],
                "source": (item.get("source") or "user").strip().lower(),
            }
            candidates.append(candidate)

        return candidates

    async def _store_memory_candidate(self, user_id: str, candidate: Dict[str, Any]) -> None:
        confidence = float(candidate.get("confidence", 0.0) or 0.0)

        mtype = candidate.get("type")
        content = candidate.get("content")
        if not mtype or not content:
            return

        if mtype == "task":
            if not self.task_service:
                return
            await self.task_service.create_task(
                user_id=user_id,
                content=content,
                priority=candidate.get("priority")
            )
            return

        canonical = candidate.get("canonical_key")
        if canonical:
            existing = await self.memory_service.search_memories(user_id=user_id, query=canonical, limit=5)
            existing_memories: List[MemoryItem] = []
            if isinstance(existing, list):
                existing_memories = existing
            elif hasattr(existing, "memories"):
                existing_memories = getattr(existing, "memories")  # type: ignore[arg-type]

            for memory in existing_memories:
                try:
                    existing_content = (memory.content if hasattr(memory, "content") else str(memory)).strip().lower()
                except Exception:
                    continue
                if existing_content == content.strip().lower():
                    return

        if confidence < 0.35 and mtype != "task":
            return

        due_ts = candidate.get("due_ts")
        if isinstance(due_ts, (int, float)):
            try:
                due_ts = datetime.utcfromtimestamp(due_ts)
            except Exception:
                due_ts = None
        else:
            due_ts = None

        await self.memory_service.add_memory(
            user_id=user_id,
            content=content,
            memory_type=mtype,
            tags=candidate.get("tags"),
            source="auto",
            priority=candidate.get("priority"),
            confidence=confidence,
            ttl_days=candidate.get("ttl_days"),
            due_text=candidate.get("due_text"),
            due_ts=due_ts,
            canonical_key=canonical
        )

        logger.info(
            "memory.saved",
            extra={
                "extra_fields": {
                    "user_id": user_id,
                    "type": mtype,
                    "content": content[:120]
                }
            }
        )

    @staticmethod
    def _normalize_memory_type(value: Optional[str]) -> str:
        mapping = {
            "facts": "fact",
            "preferences": "preference",
            "todos": "task",
            "reminder": "task",
            "reminders": "task",
            "summary": "summary",
            "summaries": "summary",
            "contact": "contact",
            "contacts": "contact",
            "link": "link",
            "links": "link",
        }
        v = (value or "").strip().lower()
        return mapping.get(v, v or "note")

    @staticmethod
    def _canonical_key(memory_type: str, explicit: Optional[str], content: str) -> str:
        key = (explicit or "").strip().lower()
        if not key:
            key = content.strip().lower()[:60]
        if not key.startswith(f"{memory_type}:"):
            key = f"{memory_type}:{key}"
        return key

    @staticmethod
    def _safe_json_parse(text: Optional[str]) -> Optional[Dict[str, Any]]:
        if not text:
            return None
        try:
            return json.loads(text)
        except Exception:
            try:
                start = text.find("{")
                end = text.rfind("}")
                if start != -1 and end != -1 and end > start:
                    return json.loads(text[start:end + 1])
            except Exception:
                return None
        return None

    def _extract_sources_from_context(self, context: str) -> List[Dict]:
        """Extract source information from the generated RAG context text."""
        sources: List[Dict] = []
        if not context:
            return sources

        # Parse bullet lines of the form "- [file: … | …] snippet"
        pattern = re.compile(
            r"^- \[file:\s*(?P<path>[^|\]]+)"
            r"(?:\|\s*(?P<meta>[^\]]+))?\]\s*(?P<snippet>.+)$"
        )

        for line in context.splitlines():
            line = line.strip()
            if not line.startswith("- "):
                continue
            try:
                match = pattern.match(line)
                if not match:
                    continue
                path = match.group("path").strip()
                snippet = match.group("snippet").strip()
                meta_raw = match.group("meta")
                metadata: Dict[str, str] = {}
                if meta_raw:
                    for chunk in meta_raw.split("|"):
                        chunk = chunk.strip()
                        if ":" in chunk:
                            key, value = chunk.split(":", 1)
                            metadata[key.strip()] = value.strip()

                entry: Dict[str, Any] = {
                    "type": "file",
                    "path": path,
                    "preview": snippet[:200]
                }
                if metadata:
                    entry["meta"] = metadata

                sources.append(entry)
            except Exception:
                continue

        # Fallback: include raw chunk if nothing parsed
        if not sources:
            sources.append({
                "type": "context",
                "content": context[:200] + "..." if len(context) > 200 else context
            })
        return sources

    async def _save_to_session(
        self,
        user_id: str,
        session_id: str,
        user_message: str,
        assistant_response: str
    ):
        """Save the conversation turn to Redis-backed session history."""
        try:
            user_msg = ChatMessage(role=MessageRole.USER, content=user_message)
            await self.session_repo.add_message_to_session(session_id, user_id, user_msg)

            assistant_msg = ChatMessage(role=MessageRole.ASSISTANT, content=assistant_response)
            await self.session_repo.add_message_to_session(session_id, user_id, assistant_msg)
        except Exception:
            return
