"""
Chat Service - Business logic for chat functionality
"""
from typing import List, Dict, Optional, Any, Tuple
import json
import time
from datetime import datetime

from ..domain.models import ChatMessage, ChatSession, MessageRole
from ..core.config import settings
from ..core.dependencies import resolve, ISessionRepository, ICacheRepository, IVectorRepository, ILLMAdapter


class ChatService:
    """Service for handling chat-related business logic"""

    def __init__(self):
        self.session_repo: ISessionRepository = resolve(ISessionRepository)
        self.cache_repo: ICacheRepository = resolve(ICacheRepository)
        self.vector_repo: IVectorRepository = resolve(IVectorRepository)
        self.llm_adapter: ILLMAdapter = resolve(ILLMAdapter)

    async def process_chat_request(
        self,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        use_memory: bool = True,
        use_rag: bool = True
    ) -> Tuple[str, List[Dict], List[str]]:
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
        context_parts = []

        # Add RAG context if enabled
        if use_rag:
            rag_context = await self._get_rag_context(message, user_id)
            if rag_context:
                context_parts.append(f"RAG Context:\n{rag_context}")

        # Add memory context if enabled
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
        tools_used = []
        if use_rag:
            tools_used.append("rag")
        if use_memory:
            tools_used.append("memory")

        # Save to session if session_id provided
        if session_id:
            await self._save_to_session(user_id, session_id, message, response_text)

        return response_text, sources, tools_used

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
        context_parts = []

        # Add RAG context if enabled
        if use_rag:
            rag_context = await self._get_rag_context(message, user_id)
            if rag_context:
                context_parts.append(f"RAG Context:\n{rag_context}")

        # Add memory context if enabled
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
            for d in ranked:
                if score(d) <= 0:
                    continue
                text = (d.get('text') or '').strip()
                path = d.get('relpath') or d.get('path') or d.get('id') or 'source'
                snippet = text[:500].replace('\n', ' ').strip()
                parts.append(f"- {path}: {snippet}")

            return "\n".join(parts)
        except Exception as e:
            print(f"RAG context retrieval failed: {e}")
            return ""

    async def _get_memory_context(self, user_id: str, message: str) -> str:
        """Get relevant memories for the message"""
        # This will be implemented when we have memory service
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
        base_prompt = f"""You are an advanced AI personal assistant for {user_id}.
You are proactive, witty, and formal-yet-friendly.
Your role is to help with tasks, manage information, and provide insights efficiently.

Guidelines:
- Use the provided context when relevant
- Be concise but helpful
- Maintain conversation context
- Ask clarifying questions when needed
"""

        if context:
            base_prompt += f"\n\nAdditional Context:\n{context}"

        return base_prompt

    def _extract_sources_from_context(self, context: str) -> List[Dict]:
        """Extract source information from the generated RAG context text."""
        sources: List[Dict] = []
        if not context:
            return sources

        # Parse bullet lines of the form "- path: snippet"
        for line in context.splitlines():
            line = line.strip()
            if not line.startswith("- "):
                continue
            try:
                body = line[2:]
                if ":" in body:
                    path, snippet = body.split(":", 1)
                    sources.append({
                        "type": "file",
                        "path": path.strip(),
                        "preview": snippet.strip()[:200]
                    })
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
