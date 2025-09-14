# --- Load .env before anything else ---
from __future__ import annotations
import os, hmac, hashlib, shutil
import io
import json
import orjson
import numpy as np
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

import psutil
import gc
from datetime import datetime
import asyncio
import time

from typing import List, Dict, Optional, Tuple, Any, Union
import re, time
from datetime import datetime

from fastapi import FastAPI, Header, HTTPException, Request, Depends, BackgroundTasks, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel

# Import new modular structure
from src.api.routes.chat import router as chat_router
from src.api.routes.tasks import router as task_router
from src.api.routes.memories import router as memory_router
from src.api.routes.sessions import router as session_router
from src.api.routes.admin import router as admin_router
from src.api.routes.health import router as health_router

# Initialize dependency injection container on import
print("🔧 Initializing dependency injection container...")
from src.core.dependencies import initialize_dependencies
initialize_dependencies()
print("✅ Dependencies initialized successfully")

# All legacy imports moved to new modular structure in src/

# Legacy functions moved to modular structure
# All legacy functions have been moved to src/services/, src/infrastructure/, etc.

# ----------------- FastAPI App Setup -----------------
app = FastAPI(title="Obsidian RAG + Cerebras Assistant")

# CORS
cors_origins = {
    "http://localhost:3000", 
    "http://127.0.0.1:3000",
    "http://192.168.29.112:3000",  # Your mobile device
    "http://0.0.0.0:3000",
    "https://eclipse-obsidian.vercel.app",  
    "https://*.vercel.app",
}
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o for o in cors_origins if o],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include new modular routers
app.include_router(chat_router)
app.include_router(task_router)
app.include_router(memory_router)
app.include_router(session_router)
app.include_router(admin_router)
app.include_router(health_router)

# Compression
app.add_middleware(GZipMiddleware, minimum_size=8192)

# ----------------- Models -----------------
class ChatIn(BaseModel):
    user_id: str = "soumya"
    message: str
    make_note: Optional[str] = None
    use_web: bool = False  # reserved, not used here
    save_fact: Optional[str] = None   # explicit fact content
    save_task: Optional[str] = None   # explicit task content
    session_id: Optional[str] = None  # tie ephemeral uploads to a chat session

class ChatOut(BaseModel):
    reply: str
    sources: List[Dict] = []
    tools_used: List[str] = []

# ----------------- Auth helpers -----------------
def require_api_key(x_api_key: Optional[str] = Header(default=None)):
    """Enforce X-API-Key if BACKEND_API_KEY is set."""
    backend_api_key = os.getenv("BACKEND_API_KEY", os.getenv("BACKEND_TOKEN", "")).strip()
    if not backend_api_key:
        return
    if not x_api_key or x_api_key != backend_api_key:
        raise HTTPException(status_code=401, detail="Unauthorized")

# ----------------- API Endpoints -----------------

# ----------------- Memory maintenance -----------------
# Admin endpoints moved to src/api/routes/admin.py

# Memory maintenance moved to admin routes

# ----------------- Startup -----------------
@app.on_event("startup")
def bootstrap():
    try:
        print("🔧 Initializing dependency injection container...")
        # Initialize dependency injection container
        from src.core.dependencies import initialize_dependencies
        initialize_dependencies()
        print("✅ Dependencies initialized successfully")

        os.makedirs(DATA_DIR, exist_ok=True)
        ensure_db()  # create ./data/memory.sqlite and tables if needed

        ref = os.getenv("GITHUB_REF") or os.getenv("GITHUB_BRANCH")
        use_github = all(os.getenv(k) for k in ("GITHUB_OWNER","GITHUB_REPO","GITHUB_TOKEN")) and bool(ref)
        index_exists = os.path.exists(INDEX_FAISS) and os.path.exists(DOCS_PKL)

        if not index_exists:
            if use_github:
                tmp = fetch_repo_snapshot()
                try:
                    ingest_from_dir(tmp)
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
            else:
                # Fallback: build from local vault directory if provided
                ingest_from_dir("./vault")

        # Warm retriever (loads FAISS + docs)
        _ = RetrieverManager.get_retriever_sync()
        print("Startup bootstrap complete.")
    except Exception as e:
        print(f"[startup] Non-fatal: {e}")

    # Keep model warm by sending small periodic pings
    try:
        import asyncio
        async def _keep_warm_loop():
            while True:
                try:
                    await asyncio.sleep(180)  # every 3 minutes
                    ping_msgs = [
                        {"role": "system", "content": "You are a helpful assistant. Reply with 'ok'."},
                        {"role": "user", "content": "ping"}
                    ]
                    # Fire-and-forget minimal call
                    _ = cerebras_chat(ping_msgs, temperature=0.0, max_tokens=2)
                except Exception:
                    pass
        import asyncio as _aio
        _aio.create_task(_keep_warm_loop())
    except Exception:
        pass

# ----------------- Health -----------------
@app.get("/")
def root():
    return {"ok": True, "service": "obsidian-rag", "auth_required": bool(BACKEND_API_KEY)}

# Health endpoints moved to src/api/routes/health.py

# Health endpoints moved to src/api/routes/health.py

# Admin endpoints moved to src/api/routes/admin.py

# Chat endpoints moved to src/api/routes/chat.py
# Streaming chat endpoints moved to src/api/routes/chat.py

    # Fast path: skip retrieval upfront to reduce TTFB

# ----------------- File Uploads (Ephemeral) -----------------

def _read_pdf_bytes(data: bytes) -> str:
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

@app.post("/upload", dependencies=[Depends(require_api_key)])
async def upload_files(session_id: str = Form(...), files: List[UploadFile] = File(...)):
    if not session_id:
        raise HTTPException(400, "session_id required")
    texts_with_paths: List[Dict[str, str]] = []
    from src.interfaces.file_adapter import FileProcessingAdapter
    file_adapter = FileProcessingAdapter()
    for f in files:
        try:
            raw = await f.read()
            name = f.filename or "upload"
            ext = (name.rsplit(".", 1)[-1] or "").lower()
            text = ""
            # Use file adapter for processing
            text = await file_adapter.extract_text(name) or ""
            if not text:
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
    from src.services.memory_service import MemoryService
    memory_service = MemoryService()

    for item in texts_with_paths:
        await memory_service.add_memory(
            user_id="system",  # Use system user for uploaded content
            content=item["text"],
            memory_type="ephemeral",
            tags=["uploaded", "ephemeral"],
            importance=0.7
        )
    return {"ok": True, "added": len(texts_with_paths)}

# ----------------- Audio Transcription -----------------

@app.post("/api/transcribe")
async def transcribe_audio(audio: UploadFile = File(...)):
    """Transcribe audio using Whisper AI"""
    try:
        # Check if OpenAI API key is available
        openai_api_key = os.getenv("OPENAI_API_KEY")
        if not openai_api_key:
            raise HTTPException(status_code=500, detail="OpenAI API key not configured")
        
        # Read the audio file
        audio_data = await audio.read()
        
        # Call OpenAI Whisper API
        import openai
        client = openai.OpenAI(api_key=openai_api_key)
        
        # Create a temporary file for the audio
        import tempfile
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
            temp_file.write(audio_data)
            temp_file_path = temp_file.name
        
        try:
            with open(temp_file_path, "rb") as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language="en"  # English only as requested
                )
            
            # Clean up temporary file
            os.unlink(temp_file_path)
            
            return {"ok": True, "text": transcript.text}
        except Exception as e:
            # Clean up temporary file on error
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
            raise e
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

# ----------------- FAISS Index Upload -----------------

@app.post("/api/upload-index", dependencies=[Depends(require_api_key)])
async def upload_faiss_index(files: List[UploadFile] = File(...)):
    """Upload FAISS index files to the server"""
    try:
        # Ensure data directory exists
        data_dir = "/app/data"
        os.makedirs(data_dir, exist_ok=True)
        
        uploaded_files = []
        for f in files:
            try:
                raw = await f.read()
                filename = f.filename or "unknown"
                
                # Save the file to the data directory
                file_path = os.path.join(data_dir, filename)
                with open(file_path, "wb") as file:
                    file.write(raw)
                
                uploaded_files.append(filename)
                print(f"Successfully uploaded: {filename} to {file_path}")
                
            except Exception as e:
                print(f"Error uploading {f.filename}: {e}")
                continue
        
        if not uploaded_files:
            return {"ok": False, "error": "No files were uploaded successfully"}
        
        return {
            "ok": True, 
            "uploaded": uploaded_files,
            "message": f"Successfully uploaded {len(uploaded_files)} files to {data_dir}"
        }
        
    except Exception as e:
        print(f"Error in upload_faiss_index: {e}")
        raise HTTPException(status_code=500, detail=f"Index upload failed: {str(e)}")

@app.post("/api/extract-index", dependencies=[Depends(require_api_key)])
async def extract_faiss_index():
    """Extract the uploaded data.zip file to /app/data/"""
    try:
        import zipfile
        import shutil
        
        data_dir = "/app/data"
        zip_path = os.path.join(data_dir, "data.zip")
        
        if not os.path.exists(zip_path):
            raise HTTPException(status_code=404, detail="data.zip not found. Upload it first using /api/upload-index")
        
        # Extract the ZIP file
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(data_dir)
        
        # List extracted files
        extracted_files = []
        for root, dirs, files in os.walk(data_dir):
            for file in files:
                if file != "data.zip":  # Skip the zip file itself
                    extracted_files.append(os.path.relpath(os.path.join(root, file), data_dir))
        
        # Remove the zip file to save space
        os.remove(zip_path)
        
        return {
            "ok": True,
            "extracted": extracted_files,
            "message": f"Successfully extracted {len(extracted_files)} files from data.zip"
        }
        
    except Exception as e:
        print(f"Error extracting index: {e}")
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")

# ----------------- Tasks endpoints -----------------

class TaskIn(BaseModel):
    user_id: str
    content: str
    due_ts: Optional[int] = None

# Task endpoints moved to src/api/routes/tasks.py

# Task extract endpoint moved to src/api/routes/tasks.py

# Memory endpoints moved to src/api/routes/memories.py

# (Removed duplicate Memories CRUD block; primary definitions are above.)

# Memory creation endpoints moved to src/api/routes/memories.py

# URL summarizer endpoint moved to src/api/routes/admin.py or service layer

# Memory CRUD endpoints moved to src/api/routes/memories.py

# Session management endpoints moved to src/api/routes/sessions.py

# Legacy redis_health_check function removed - Redis health is checked in health_full()
