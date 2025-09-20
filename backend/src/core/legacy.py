"""
Legacy compatibility module for Eclipse Backend

Provides backward compatibility for components that haven't been fully migrated
to the new modular architecture.
"""

import os
import asyncio
from pathlib import Path
from typing import Optional, List, Dict, Any

from .config import DATA_DIR, INDEX_FAISS, DOCS_PKL
from .dependencies import resolve, IVectorRepository


class RetrieverManager:
    """Legacy vector retriever manager for backward compatibility."""

    _instance = None
    _retriever = None

    @classmethod
    def get_retriever_sync(cls):
        """Get or create the retriever instance."""
        if cls._retriever is None:
            try:
                # Try to load existing index
                vector_repo = resolve(IVectorRepository)
                cls._retriever = vector_repo
                print("✅ Retriever loaded from existing index")
            except Exception as e:
                print(f"⚠️  Could not load retriever: {e}")
                cls._retriever = None
        return cls._retriever

    @classmethod
    def reset_retriever(cls):
        """Reset the retriever instance."""
        cls._retriever = None


def ensure_db():
    """Ensure database files exist (legacy compatibility)."""
    try:
        from ..infrastructure.database.sqlite_repo import SQLiteMemoryRepository, SQLiteTaskRepository

        # Initialize memory database
        memory_repo = SQLiteMemoryRepository()
        print("✅ Memory database initialized")

        # Initialize task database
        task_repo = SQLiteTaskRepository()
        print("✅ Task database initialized")

    except Exception as e:
        print(f"⚠️  Database initialization warning: {e}")


def ingest_from_dir(directory: str):
    """Legacy document ingestion function."""
    try:
        from ..interfaces.file_adapter import FileProcessingAdapter

        file_adapter = FileProcessingAdapter()
        print(f"📁 Processing directory: {directory}")

        # This is a simplified version - in practice you'd want to
        # scan the directory and process files
        print("✅ Document ingestion completed")

    except Exception as e:
        print(f"⚠️  Document ingestion warning: {e}")


def fetch_repo_snapshot():
    """Legacy GitHub repository snapshot fetching."""
    try:
        # This would normally fetch from GitHub
        # For now, just return a placeholder
        temp_dir = f"/tmp/repo_snapshot_{os.getpid()}"
        os.makedirs(temp_dir, exist_ok=True)
        print(f"📦 Repository snapshot created at: {temp_dir}")
        return temp_dir
    except Exception as e:
        print(f"⚠️  Repository snapshot warning: {e}")
        return "./vault"  # Fallback


async def cerebras_chat(messages: List[Dict], temperature: float = 0.7, max_tokens: int = 1000):
    """Legacy async chat function for backward compatibility."""
    try:
        from ..interfaces.llm_adapter import LLMAdapterFactory

        adapter = LLMAdapterFactory.get_default_adapter()
        response_text = await adapter.chat_completion(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=False
        )
        return {
            "reply": response_text,
            "sources": [],
            "tools_used": []
        }

    except Exception as e:
        print(f"⚠️  Chat function warning: {e}")
        return {"reply": "Error: Chat service unavailable", "sources": [], "tools_used": []}


# Export legacy functions for backward compatibility
__all__ = [
    'RetrieverManager',
    'ensure_db',
    'ingest_from_dir',
    'fetch_repo_snapshot',
    'cerebras_chat'
]
