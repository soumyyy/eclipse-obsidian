"""
Administrative routes for Eclipse Backend

Provides administrative functions for system management and monitoring.
"""

import os
import shutil
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request, Depends, Header
from typing import Optional, Dict, Any

from ...core.config import settings
from ...core.dependencies import resolve, IMemoryService, ITaskService, ISessionService, IGitHubAdapter, IVectorRepository

router = APIRouter(prefix="", tags=["admin"])


def require_api_key(api_key: Optional[str] = None):
    """Validate API key if provided in settings."""
    if settings.backend_api_key and api_key != settings.backend_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return api_key


@router.post("/admin/memory/maintenance")
async def admin_memory_maintenance(user_id: str = "soumya"):
    """Run memory maintenance for a user."""
    try:
        from ...services.memory_service import MemoryService
        memory_service: IMemoryService = resolve(IMemoryService)

        # Run memory maintenance
        stats = await memory_service.run_memory_maintenance(user_id)

        return {"ok": True, "stats": stats}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Memory maintenance failed: {str(e)}")


@router.post("/admin/reindex")
async def admin_reindex():
    """Rebuild the FAISS index from source data."""
    try:
        # Option A: GitHub snapshot if env present, else local vault
        ref = os.getenv("GITHUB_REF") or os.getenv("GITHUB_BRANCH")
        use_github = all(os.getenv(k) for k in ("GITHUB_OWNER", "GITHUB_REPO", "GITHUB_TOKEN")) and bool(ref)

        if use_github:
            # Resolve via DI
            github_adapter: IGitHubAdapter = resolve(IGitHubAdapter)
            # If fetch_repo_snapshot is implemented, fetch; else just proceed
            try:
                tmp_dir = await github_adapter.fetch_repo_snapshot()  # type: ignore[attr-defined]
            except Exception:
                tmp_dir = None
            try:
                # Rebuild index (implementation ignores source directory in current repo)
                await rebuild_faiss_index()
                source = "github_zip" if tmp_dir else "github_config"
            finally:
                if tmp_dir:
                    shutil.rmtree(tmp_dir, ignore_errors=True)
        else:
            # Use local vault directory
            await rebuild_faiss_index()
            source = "local_vault"

        return {
            "status": "ok",
            "source": source,
            "message": "Index rebuilt successfully"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reindex failed: {str(e)}")


@router.post("/webhook/github")
async def github_webhook(request: Request):
    """Handle GitHub webhooks for automatic reindexing."""
    try:
        secret = os.getenv("GIT_WEBHOOK_SECRET", "")
        body = await request.body()
        sig = request.headers.get("x-hub-signature-256")

        # Verify webhook signature if secret is provided
        if secret and sig:
            import hmac
            import hashlib

            expected_sig = "sha256=" + hmac.new(
                secret.encode(),
                body,
                hashlib.sha256
            ).hexdigest()

            if not hmac.compare_digest(sig, expected_sig):
                raise HTTPException(status_code=401, detail="Invalid signature")

        # Process webhook payload
        import json
        payload = json.loads(body)

        # Check if this is a push event to main/master branch
        if payload.get("ref") in ["refs/heads/main", "refs/heads/master"]:
            # Trigger reindex in background
            # This could be enhanced to use a job queue
            await admin_reindex()
            return {"status": "accepted", "action": "reindex_triggered"}

        return {"status": "ignored", "reason": "not_main_branch"}

    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Webhook processing failed: {str(e)}")


@router.get("/admin/stats")
async def admin_stats():
    """Get administrative statistics."""
    try:
        stats = {
            "system": {
                "version": "1.0.0",
                "environment": os.getenv("ENVIRONMENT", "development")
            },
            "data": {
                "data_directory": str(Path("data").absolute()),
                "index_exists": (Path("data") / "index.faiss").exists(),
                "docs_exist": (Path("data") / "docs.pkl").exists()
            }
        }

        # Add memory service stats if available
        try:
            from ...services.memory_service import MemoryService
            memory_service: IMemoryService = resolve(IMemoryService)
            memory_stats = await memory_service.get_memory_stats("soumya")
            stats["memory"] = memory_stats
        except Exception:
            pass

        # Add task service stats if available
        try:
            from ...services.task_service import TaskService
            task_service: ITaskService = resolve(ITaskService)
            task_stats = await task_service.get_task_stats("soumya")
            stats["tasks"] = task_stats
        except Exception:
            pass

        # Add vector index stats if available
        try:
            from ...core.dependencies import IVectorRepository
            vector_repo: IVectorRepository = resolve(IVectorRepository)
            vector_stats = await vector_repo.get_stats()
            stats["vector_index"] = vector_stats
        except Exception:
            pass

        return stats

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Stats retrieval failed: {str(e)}")


@router.post("/admin/cleanup")
async def admin_cleanup(days_old: int = 30):
    """Clean up old data."""
    try:
        # Clean up old sessions
        from ...services.session_service import SessionService
        session_service: ISessionService = resolve(ISessionService)

        session_count = await session_service.cleanup_old_sessions("soumya", days_old)

        return {
            "ok": True,
            "cleanup": {
                "old_sessions_removed": session_count,
                "days_threshold": days_old
            }
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Cleanup failed: {str(e)}")


async def rebuild_faiss_index():
    """Helper function to rebuild FAISS index using vector repository."""
    try:
        vector_repo: IVectorRepository = resolve(IVectorRepository)
        await vector_repo.rebuild_index()

    except Exception as e:
        raise Exception(f"FAISS index rebuild failed: {str(e)}")
