# --- Load .env before anything else ---
from __future__ import annotations
import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

from typing import List, Dict, Optional

from fastapi import FastAPI, Header, HTTPException, Depends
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
from src.core.dependencies import initialize_dependencies
initialize_dependencies()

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

# Models moved to appropriate domain modules or route files

# Auth helpers moved to src/core/auth.py

# ----------------- API Endpoints -----------------

# ----------------- Memory maintenance -----------------
# Admin endpoints moved to src/api/routes/admin.py

# Memory maintenance moved to admin routes

# Startup logic moved to main.py

# ----------------- Health -----------------
@app.get("/")
def root():
    return {"ok": True, "service": "obsidian-rag", "auth_required": False}

# All endpoints moved to modular routes:
# - Health: src/api/routes/health.py
# - Admin: src/api/routes/admin.py
# - Chat: src/api/routes/chat.py
# - Tasks: src/api/routes/tasks.py
# - Memories: src/api/routes/memories.py
# - Sessions: src/api/routes/sessions.py
# - Uploads: src/api/routes/uploads.py
# - Audio: src/api/routes/audio.py
# - Index: src/api/routes/index.py

# (Removed duplicate Memories CRUD block; primary definitions are above.)

# Memory creation endpoints moved to src/api/routes/memories.py

# URL summarizer endpoint moved to src/api/routes/admin.py or service layer

# Memory CRUD endpoints moved to src/api/routes/memories.py

# Session management endpoints moved to src/api/routes/sessions.py

# Legacy redis_health_check function removed - Redis health is checked in health_full()
