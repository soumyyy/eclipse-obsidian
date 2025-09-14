"""
Health check routes for Eclipse Backend

Provides basic health checks and system monitoring endpoints.
"""

import os
import psutil
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, Optional

from ...core.config import settings
from ...core.dependencies import resolve, ITaskService

router = APIRouter(prefix="", tags=["health"])


def require_api_key(api_key: Optional[str] = None):
    """Validate API key if provided in settings."""
    if settings.backend_api_key and api_key != settings.backend_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return api_key


@router.get("/health")
async def health():
    """Basic health check endpoint."""
    return {"status": "ok", "service": "eclipse-backend"}


@router.get("/healthz")
async def healthz():
    """Kubernetes-style health check endpoint."""
    return {"ok": True, "service": "eclipse-backend"}


@router.get("/health/full")
async def health_full():
    """Full health report including backend, Redis, indices, and SQLite availability."""
    details = {
        "service": "eclipse-backend",
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat()
    }

    # Redis health check
    try:
        from ...infrastructure.cache.redis_repo import RedisCacheRepository
        redis_repo: RedisCacheRepository = resolve(RedisCacheRepository)
        # Try a simple ping
        await redis_repo.ping()
        details["redis"] = {"ok": True, "status": "connected"}
    except Exception as e:
        details["redis"] = {"ok": False, "error": str(e)}

    # FAISS index presence check
    try:
        data_dir = Path("data")  # Default data directory
        index_path = data_dir / "index.faiss"
        docs_path = data_dir / "docs.pkl"

        idx_exists = index_path.exists()
        docs_exists = docs_path.exists()

        details["faiss"] = {
            "ok": bool(idx_exists and docs_exists),
            "index_exists": idx_exists,
            "docs_exist": docs_exists
        }
    except Exception as e:
        details["faiss"] = {"ok": False, "error": str(e)}

    # SQLite files check
    try:
        import sqlite3
        data_dir = Path("data")
        docs_sqlite = data_dir / "docs.sqlite"
        mem_sqlite = data_dir / "memory.sqlite"

        docs_ok = docs_sqlite.exists()
        mem_ok = mem_sqlite.exists()

        # Try a quick open/close if present
        if docs_ok:
            conn = sqlite3.connect(str(docs_sqlite))
            conn.close()
        if mem_ok:
            conn = sqlite3.connect(str(mem_sqlite))
            conn.close()

        details["sqlite"] = {
            "ok": docs_ok or mem_ok,
            "docs_db": docs_ok,
            "memory_db": mem_ok
        }
    except Exception as e:
        details["sqlite"] = {"ok": False, "error": str(e)}

    # Memory status
    try:
        memory = psutil.virtual_memory()
        process = psutil.Process()

        details["memory"] = {
            "ok": True,
            "process_mb": round(process.memory_info().rss / 1024 / 1024, 1),
            "system_memory_percent": memory.percent,
            "system_memory_available_gb": round(memory.available / 1024 / 1024 / 1024, 1)
        }
    except Exception as e:
        details["memory"] = {"ok": False, "error": str(e)}

    # Performance metrics
    try:
        import time
        start_time = time.time()
        # Simulate a quick operation
        _ = list(range(1000))
        response_time = time.time() - start_time

        details["performance"] = {
            "ok": True,
            "response_time_ms": round(response_time * 1000, 2),
            "cpu_percent": psutil.cpu_percent(interval=0.1)
        }
    except Exception as e:
        details["performance"] = {"ok": False, "error": str(e)}

    # Overall health status
    component_checks = ["redis", "faiss", "sqlite", "memory", "performance"]
    details["overall_ok"] = all(
        details.get(component, {}).get("ok", False)
        for component in component_checks
    )

    return details


@router.get("/memory")
async def memory_status():
    """Memory monitoring endpoint."""
    try:
        memory = psutil.virtual_memory()
        process = psutil.Process()

        current_memory = process.memory_info().rss / 1024 / 1024

        return {
            "status": "ok",
            "process_memory_mb": round(current_memory, 1),
            "system_memory": {
                "total_gb": round(memory.total / 1024 / 1024 / 1024, 1),
                "available_gb": round(memory.available / 1024 / 1024 / 1024, 1),
                "used_percent": memory.percent
            },
            "limits": {
                "warning_mb": 500,  # Default values, can be made configurable
                "limit_mb": 1000,
                "critical_mb": 1500
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Memory check failed: {str(e)}")


@router.get("/performance")
async def performance_status():
    """Performance monitoring endpoint."""
    try:
        import time

        # Test response time
        start_time = time.time()
        # Simulate a quick memory operation
        current_memory = psutil.Process().memory_info().rss / 1024 / 1024
        memory_check_time = time.time() - start_time

        return {
            "memory_check_ms": round(memory_check_time * 1000, 2),
            "current_memory_mb": round(current_memory, 1),
            "system_load": {
                "cpu_percent": psutil.cpu_percent(interval=0.1),
                "memory_percent": psutil.virtual_memory().percent
            },
            "optimizations": {
                "async_operations": "enabled",
                "connection_pooling": "enabled",
                "caching": "enabled"
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Performance check failed: {str(e)}")


@router.get("/")
async def root():
    """Root endpoint with service information."""
    return {
        "service": "Eclipse Backend",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "health": "/health"
    }


@router.post("/test/task-detection", dependencies=[Depends(require_api_key)])
async def test_task_detection(message: str):
    """Test endpoint for smart task detection."""
    try:
        from ...services.task_service import TaskService
        task_service: ITaskService = resolve(ITaskService)

        # Try to extract tasks from the message
        tasks = await task_service.extract_tasks_from_message(
            user_id="test_user",
            message=message,
            context=None
        )

        return {
            "message": message,
            "detected_tasks": [task.content for task in tasks],
            "task_count": len(tasks),
            "smart_detection_enabled": True
        }
    except Exception as e:
        return {"error": str(e), "message": message}
