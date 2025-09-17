"""
Upload routes for Eclipse Backend

Handles file uploads and processing for the application.
"""

import os
import io
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form

from ...core.dependencies import resolve, IMemoryService
from ...core.config import DATA_DIR
from ...core.auth import require_api_key
from ...interfaces.file_adapter import FileProcessingAdapter

router = APIRouter(prefix="", tags=["uploads"])


def _read_pdf_bytes(data: bytes) -> str:
    """Extract text from PDF bytes."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages:
            try:
                parts.append(page.extract_text() or "")
            except Exception:
                continue
        return "\n\n".join(p.strip() for p in parts if p and p.strip())
    except Exception as e:
        return ""


@router.post("/upload")
async def upload_files(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...),
    api_key: str = Depends(require_api_key)
):
    """Upload files and process them for ephemeral context."""
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id required")

    texts_with_paths: List[Dict[str, str]] = []
    file_adapter = FileProcessingAdapter()

    for f in files:
        try:
            raw = await f.read()
            name = f.filename or "upload"
            ext = (name.rsplit(".", 1)[-1] or "").lower()
            text = ""

            # Extract text directly from bytes without requiring filesystem path
            if ext in ("pdf",):
                text = _read_pdf_bytes(raw)
            else:
                # Try decode as utf-8 fallback to latin-1
                try:
                    text = raw.decode("utf-8")
                except Exception:
                    try:
                        text = raw.decode("latin-1")
                    except Exception:
                        text = ""

            if not text or not text.strip():
                continue

            # Chunk the text for better processing
            chunks = await file_adapter.chunk_text(text, chunk_size=800, overlap=100)
            for ci, ch in enumerate(chunks):
                texts_with_paths.append({"text": ch, "path": f"{name}::chunk{ci}"})
        except Exception:
            continue

    if not texts_with_paths:
        return {"ok": True, "added": 0}

    # Add ephemeral context to session using memory service
    memory_service = resolve(IMemoryService)

    for item in texts_with_paths:
        await memory_service.add_memory(
            user_id="system",  # Use system user for uploaded content
            content=item["text"],
            memory_type="note",
            tags=["uploaded", "ephemeral"]
        )

    return {"ok": True, "added": len(texts_with_paths)}
