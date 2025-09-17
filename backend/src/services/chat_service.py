"""
Chat Service - Business logic for chat functionality
"""
from typing import List, Dict, Optional, Any, Tuple
import json
import time
from datetime import datetime

from ..domain.models import ChatMessage, ChatSession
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
        response_text = await self.llm_adapter.chat_completion(messages, stream=False)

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
        response_text = await self.llm_adapter.chat_completion(messages, stream=False)
        payload = json.dumps({
            "type": "final",
            "content": response_text
        })
        yield "event: final\n"
        yield f"data: {payload}\n\n"
        yield "data: [DONE]\n\n"

        # Note: We can't save to session during streaming as we don't have the full response yet
        # This would need to be handled by the caller

    async def _get_session_history(self, user_id: str, session_id: str) -> List[Dict]:
        """Get conversation history for a session"""
        # This will be implemented when we have session management in repositories
        return []

    async def _get_rag_context(self, message: str, user_id: str) -> str:
        """Get relevant context from RAG system"""
        try:
            # For now, RAG is not fully implemented due to missing embedding service
            # TODO: Implement proper text-to-vector conversion and RAG search
            print("RAG context retrieval skipped - not yet implemented")
            return ""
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
        """Extract source information from context"""
        sources = []
        if context:
            # Simple source extraction - can be enhanced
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
        """Save the conversation turn to session"""
        # This will be implemented when we have proper session management
        pass
