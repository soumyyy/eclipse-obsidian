"""Startup helpers for preparing data stores and warming external services."""
from __future__ import annotations

import asyncio
from typing import Optional

from .logging import get_logger
from .dependencies import resolve, IVectorRepository
from ..infrastructure.database.sqlite_repo import (
    SQLiteMemoryRepository,
    SQLiteTaskRepository,
)
from ..infrastructure.database.sqlite_chat_store import SQLiteChatStore
from ..interfaces.llm_adapter import LLMAdapterFactory

logger = get_logger(__name__)


def prepare_datastores() -> None:
    """Create or migrate local SQLite stores for memories, tasks, and chats."""
    try:
        SQLiteMemoryRepository()
        logger.info("Memory store ready")
    except Exception as exc:
        logger.warning("Memory store initialisation failed: %s", exc)

    try:
        SQLiteTaskRepository()
        logger.info("Task store ready")
    except Exception as exc:
        logger.warning("Task store initialisation failed: %s", exc)

    try:
        SQLiteChatStore()
        logger.info("Chat store ready")
    except Exception as exc:
        logger.warning("Chat store initialisation failed: %s", exc)


async def ensure_vector_index() -> None:
    """Warm the vector repository so FAISS indexes are loaded into memory."""
    try:
        repo: IVectorRepository = resolve(IVectorRepository)
        stats = await repo.get_stats()
        logger.info("Vector index ready", extra={"extra_fields": stats})
    except Exception as exc:
        logger.warning("Vector index warm-up failed: %s", exc)


async def warm_llm_once(prompt: Optional[str] = None) -> None:
    """Send a lightweight prompt to the default LLM adapter to minimise cold-start latency."""
    prompt = prompt or "ping"
    adapter = LLMAdapterFactory.get_default_adapter()
    try:
        await adapter.chat_completion(
            [
                {"role": "system", "content": "You are a health check probe."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,
            max_tokens=4,
            stream=False,
        )
        logger.info("LLM warm-up probe completed")
    except Exception as exc:
        logger.warning("LLM warm-up probe failed: %s", exc)


async def maintain_llm_warmth(interval_seconds: int = 180) -> None:
    """Background task that periodically pings the default LLM to keep the session warm."""
    adapter = LLMAdapterFactory.get_default_adapter()
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            await adapter.chat_completion(
                [
                    {"role": "system", "content": "You are a health check probe."},
                    {"role": "user", "content": "ping"},
                ],
                temperature=0.0,
                max_tokens=4,
                stream=False,
            )
        except Exception as exc:
            logger.debug("LLM keep-alive tick failed: %s", exc)

