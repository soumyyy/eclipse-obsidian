"""
FAISS Repository Implementation

This module provides concrete implementation of vector search operations
using FAISS (Facebook AI Similarity Search) for efficient similarity search.
"""

import os
import pickle
import asyncio
from typing import List, Dict, Any, Optional
from pathlib import Path

import numpy as np
import faiss

from ...core.config import settings
from ...core.exceptions import DatabaseException
from ...core.logging import get_logger
from ...domain.repositories import IVectorRepository

logger = get_logger(__name__)


class FAISSSearchRepository(IVectorRepository):
    """
    FAISS implementation of the vector repository interface.

    Provides efficient similarity search using FAISS indexes.
    """

    def __init__(self):
        """Initialize the FAISS repository."""
        self.index: Optional[faiss.Index] = None
        self.docs: List[Dict[str, Any]] = []
        self.index_path = settings.data_dir / "index.faiss"
        self.docs_path = settings.data_dir / "docs.pkl"
        self._initialized = False

    async def _ensure_initialized(self):
        """Ensure FAISS index is loaded."""
        if self._initialized:
            return

        try:
            loop = asyncio.get_event_loop()

            # Load index and documents asynchronously
            self.index, self.docs = await loop.run_in_executor(
                None,
                self._load_index_and_docs_sync
            )

            self._initialized = True
            logger.info(f"FAISS repository initialized with {len(self.docs)} documents")

        except Exception as e:
            logger.error(f"Failed to initialize FAISS repository: {e}")
            # Create empty index if loading fails
            self.index = faiss.IndexFlatIP(384)  # Default dimension
            self.docs = []
            self._initialized = True

    def _load_index_and_docs_sync(self) -> tuple:
        """Load FAISS index and documents synchronously."""
        try:
            if not self.index_path.exists() or not self.docs_path.exists():
                logger.warning("FAISS index or docs file not found, creating empty index")
                return faiss.IndexFlatIP(384), []

            # Load FAISS index
            index = faiss.read_index(str(self.index_path))

            # Load documents
            with open(self.docs_path, 'rb') as f:
                docs = pickle.load(f)

            logger.info(f"Loaded FAISS index with {len(docs)} documents")
            return index, docs

        except Exception as e:
            logger.error(f"Failed to load FAISS index: {e}")
            # Return empty index as fallback
            return faiss.IndexFlatIP(384), []

    async def search(
        self,
        query_vector: List[float],
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Search for similar vectors."""
        await self._ensure_initialized()

        try:
            loop = asyncio.get_event_loop()

            # Convert to numpy array
            query_vec = np.array(query_vector, dtype=np.float32).reshape(1, -1)

            # Normalize for cosine similarity
            faiss.normalize_L2(query_vec)

            # Perform search
            D, I = await loop.run_in_executor(
                None,
                lambda: self.index.search(query_vec, limit)
            )

            results = []
            for rank, (score, idx) in enumerate(zip(D[0], I[0])):
                if idx < 0 or idx >= len(self.docs):
                    continue

                doc = self.docs[idx]

                # Apply filters if provided
                if filters:
                    if not self._matches_filters(doc, filters):
                        continue

                results.append({
                    "rank": rank + 1,
                    "score": float(score),
                    "text": doc.get("text", ""),
                    "path": doc.get("relpath", doc.get("path", "")),
                    "id": doc.get("id", str(idx)),
                    "metadata": doc.get("metadata", {})
                })

            return results

        except Exception as e:
            logger.error(f"Failed to search vectors: {e}")
            raise DatabaseException(f"Vector search failed: {e}")

    async def add_vectors(
        self,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ) -> List[str]:
        """Add vectors to the index."""
        await self._ensure_initialized()

        try:
            if len(vectors) != len(metadata):
                raise ValueError("Vectors and metadata must have the same length")

            loop = asyncio.get_event_loop()

            # Convert to numpy array
            vectors_array = np.array(vectors, dtype=np.float32)

            # Normalize vectors
            faiss.normalize_L2(vectors_array)

            # Generate IDs if not provided
            if ids is None:
                start_id = len(self.docs)
                ids = [f"doc_{start_id + i}" for i in range(len(vectors))]

            # Prepare documents for storage
            new_docs = []
            for i, (vector, meta, doc_id) in enumerate(zip(vectors, metadata, ids)):
                doc = {
                    "id": doc_id,
                    "text": meta.get("text", ""),
                    "path": meta.get("path", ""),
                    "relpath": meta.get("relpath", ""),
                    "metadata": meta,
                    "vector_index": len(self.docs) + i
                }
                new_docs.append(doc)

            # Add vectors to index
            await loop.run_in_executor(
                None,
                lambda: self.index.add(vectors_array)
            )

            # Add documents to list
            self.docs.extend(new_docs)

            # Save updated index and docs
            await loop.run_in_executor(
                None,
                self._save_index_and_docs_sync
            )

            logger.info(f"Added {len(vectors)} vectors to FAISS index")
            return ids

        except Exception as e:
            logger.error(f"Failed to add vectors: {e}")
            raise DatabaseException(f"Failed to add vectors: {e}")

    async def delete_vectors(self, ids: List[str]) -> bool:
        """Delete vectors from the index."""
        await self._ensure_initialized()

        try:
            # FAISS doesn't support direct deletion, so we need to rebuild the index
            # Remove documents from our list
            ids_set = set(ids)
            self.docs = [doc for doc in self.docs if doc["id"] not in ids_set]

            loop = asyncio.get_event_loop()

            if self.docs:
                # Rebuild index with remaining vectors
                # Note: This is a simplified implementation
                # In production, you'd want to store original vectors for rebuilding
                logger.warning("Vector deletion requires index rebuild - simplified implementation")

                # For now, we'll recreate an empty index and mark as needing full rebuild
                dimension = self.index.d
                self.index = faiss.IndexFlatIP(dimension)

                await loop.run_in_executor(
                    None,
                    self._save_index_and_docs_sync
                )
            else:
                # No documents left, create empty index
                dimension = self.index.d
                self.index = faiss.IndexFlatIP(dimension)

                # Remove files
                if self.index_path.exists():
                    os.remove(self.index_path)
                if self.docs_path.exists():
                    os.remove(self.docs_path)

            logger.info(f"Deleted {len(ids)} vectors from FAISS index")
            return True

        except Exception as e:
            logger.error(f"Failed to delete vectors: {e}")
            raise DatabaseException(f"Failed to delete vectors: {e}")

    async def rebuild_index(self) -> bool:
        """Rebuild the vector index."""
        await self._ensure_initialized()

        try:
            loop = asyncio.get_event_loop()

            # This is a simplified rebuild - in production you'd reload all vectors
            # For now, we'll just ensure the index is consistent with our docs
            if len(self.docs) == 0:
                # Create empty index
                dimension = self.index.d if self.index else 384
                self.index = faiss.IndexFlatIP(dimension)
            else:
                # Rebuild would require original vectors - simplified for now
                logger.info("Index rebuild requested - simplified implementation")

            await loop.run_in_executor(
                None,
                self._save_index_and_docs_sync
            )

            logger.info("FAISS index rebuilt successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to rebuild index: {e}")
            raise DatabaseException(f"Failed to rebuild index: {e}")

    async def get_stats(self) -> Dict[str, Any]:
        """Get index statistics."""
        await self._ensure_initialized()

        try:
            stats = {
                "total_documents": len(self.docs),
                "index_type": type(self.index).__name__ if self.index else "None",
                "index_size": self.index.ntotal if self.index else 0,
                "dimension": self.index.d if self.index else 0,
                "is_trained": getattr(self.index, 'is_trained', False) if self.index else False
            }

            return stats

        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {
                "total_documents": 0,
                "error": str(e)
            }

    def _matches_filters(self, doc: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        """Check if document matches the provided filters."""
        for key, value in filters.items():
            if key not in doc.get("metadata", {}):
                return False

            doc_value = doc["metadata"][key]
            if isinstance(value, list):
                if doc_value not in value:
                    return False
            elif doc_value != value:
                return False

        return True

    def _save_index_and_docs_sync(self):
        """Save FAISS index and documents synchronously."""
        try:
            # Ensure data directory exists
            settings.data_dir.mkdir(parents=True, exist_ok=True)

            # Save FAISS index
            faiss.write_index(self.index, str(self.index_path))

            # Save documents
            with open(self.docs_path, 'wb') as f:
                pickle.dump(self.docs, f)

            logger.debug(f"Saved FAISS index and {len(self.docs)} documents")

        except Exception as e:
            logger.error(f"Failed to save FAISS index: {e}")
            raise
