"""
SQLite Repository Implementations

This module provides concrete implementations of repository interfaces
using SQLite as the underlying data store.
"""

import sqlite3
import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime
from pathlib import Path

from ...core.config import settings
from ...core.exceptions import DatabaseException, NotFoundException
from ...core.logging import get_logger
from ...domain.repositories import IMemoryRepository, ITaskRepository
from ...domain.models import (
    MemoryItem,
    TaskItem,
    TaskSuggestion,
    MemoryType,
    TaskStatus,
    TaskSuggestionStatus,
    MemorySearchResult,
)

logger = get_logger(__name__)


class SQLiteMemoryRepository(IMemoryRepository):
    """
    SQLite implementation of the memory repository interface.

    Handles all memory-related database operations using SQLite.
    """

    def __init__(self, db_path: Optional[str] = None):
        """Initialize the repository with database path."""
        self.db_path = db_path or settings.database.sqlite_path
        self._ensure_db_exists()

    def _ensure_db_exists(self):
        """Ensure the database and tables exist."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()

                # Check if tables exist and get their schema
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='memories'")
                table_exists = cursor.fetchone()

                if not table_exists:
                    # Create memories table if it doesn't exist
                    cursor.execute("""
                        CREATE TABLE memories (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id TEXT NOT NULL,
                            ts INTEGER NOT NULL,
                            type TEXT NOT NULL,
                            content TEXT NOT NULL,
                            priority INTEGER DEFAULT 2,
                            confidence REAL DEFAULT 0.8,
                            ttl_days INTEGER,
                            due_text TEXT,
                            due_ts INTEGER,
                            canonical_key TEXT,
                            source TEXT DEFAULT 'user',
                            tags TEXT,
                            created_at INTEGER,
                            updated_at INTEGER
                        )
                    """)
                else:
                    # Check if we need to add missing columns
                    cursor.execute("PRAGMA table_info(memories)")
                    columns = [row[1] for row in cursor.fetchall()]

                    # Add missing columns if needed (support legacy schemas)
                    missing_columns = []
                    if 'priority' not in columns:
                        missing_columns.append("priority INTEGER DEFAULT 2")
                    if 'confidence' not in columns:
                        missing_columns.append("confidence REAL DEFAULT 0.8")
                    if 'ttl_days' not in columns:
                        missing_columns.append("ttl_days INTEGER")
                    if 'due_text' not in columns:
                        missing_columns.append("due_text TEXT")
                    if 'due_ts' not in columns:
                        missing_columns.append("due_ts INTEGER")
                    if 'canonical_key' not in columns:
                        missing_columns.append("canonical_key TEXT")
                    if 'source' not in columns:
                        missing_columns.append("source TEXT DEFAULT 'user'")
                    if 'tags' not in columns:
                        missing_columns.append("tags TEXT")
                    if 'created_at' not in columns:
                        missing_columns.append("created_at INTEGER")
                    if 'updated_at' not in columns:
                        missing_columns.append("updated_at INTEGER")

                    # Legacy columns sometimes named created_ts/updated_ts
                    # If they don't exist, do nothing (we handle them dynamically on insert)

                    for column in missing_columns:
                        try:
                            cursor.execute(f"ALTER TABLE memories ADD COLUMN {column}")
                        except sqlite3.OperationalError:
                            # Column might already exist or table structure is different
                            pass

                # Create indexes for performance (these are safe to run multiple times)
                try:
                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS idx_memories_user_ts
                        ON memories(user_id, ts DESC)
                    """)

                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS idx_memories_user_type
                        ON memories(user_id, type)
                    """)

                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS idx_memories_canonical
                        ON memories(canonical_key)
                    """)
                except sqlite3.OperationalError:
                    # Index creation failed, but table exists
                    pass

                conn.commit()
                logger.info(f"SQLite memory database initialized at {self.db_path}")

        except Exception as e:
            logger.error(f"Failed to initialize memory database: {e}")
            raise DatabaseException(f"Database initialization failed: {e}")

    def _memory_to_model(self, row: tuple) -> MemoryItem:
        """Convert database row to MemoryItem model."""
        return MemoryItem(
            id=str(row[0]),
            user_id=row[1],
            memory_type=MemoryType(row[3]),
            content=row[4],
            priority=row[5],
            confidence=row[6],
            ttl_days=row[7],
            due_text=row[8],
            due_ts=row[9],
            canonical_key=row[10] or "",
            source=row[11] or "user",
            tags=row[12].split(',') if row[12] else None,
            created_at=datetime.fromtimestamp(row[13]) if row[13] else datetime.utcnow(),
            updated_at=datetime.fromtimestamp(row[14]) if row[14] else datetime.utcnow()
        )

    async def get_memories(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
        memory_type: Optional[MemoryType] = None
    ) -> List[MemoryItem]:
        """Get memories for a user with optional filtering."""
        try:
            query = """
                SELECT id, user_id, ts, type, content, priority, confidence,
                       ttl_days, due_text, due_ts, canonical_key, source, tags,
                       created_at, updated_at
                FROM memories
                WHERE user_id = ?
            """

            params = [user_id]

            if memory_type:
                query += " AND type = ?"
                params.append(memory_type.value)

            query += " ORDER BY ts DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_query,
                query,
                params
            )

            return [self._memory_to_model(row) for row in result]

        except Exception as e:
            logger.error(f"Failed to get memories for user {user_id}: {e}")
            raise DatabaseException(f"Failed to retrieve memories: {e}")

    async def get_memory(self, memory_id: str, user_id: str) -> Optional[MemoryItem]:
        """Get a specific memory by ID."""
        try:
            query = """
                SELECT id, user_id, ts, type, content, priority, confidence,
                       ttl_days, due_text, due_ts, canonical_key, source, tags,
                       created_at, updated_at
                FROM memories
                WHERE id = ? AND user_id = ?
            """

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_query,
                query,
                [memory_id, user_id]
            )

            if result:
                return self._memory_to_model(result[0])

            return None

        except Exception as e:
            logger.error(f"Failed to get memory {memory_id}: {e}")
            raise DatabaseException(f"Failed to retrieve memory: {e}")

    async def create_memory(self, memory: MemoryItem) -> str:
        """Create a new memory and return its ID."""
        try:
            now_ts = int(datetime.utcnow().timestamp())

            query = """
                INSERT INTO memories (
                    user_id, ts, type, content, priority, confidence,
                    ttl_days, due_text, due_ts, canonical_key, source, tags,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """

            due_ts = memory.due_ts
            if isinstance(due_ts, datetime):
                due_ts = int(due_ts.timestamp())

            params = [
                memory.user_id,
                now_ts,
                memory.memory_type.value,
                memory.content,
                memory.priority,
                memory.confidence,
                memory.ttl_days,
                memory.due_text,
                due_ts,
                memory.canonical_key,
                memory.source,
                ','.join(memory.tags) if memory.tags else None,
                now_ts,
                now_ts
            ]

            loop = asyncio.get_event_loop()
            memory_id = await loop.run_in_executor(
                None,
                self._execute_insert,
                query,
                params
            )

            logger.info(f"Created memory {memory_id} for user {memory.user_id}")
            return str(memory_id)

        except Exception as e:
            logger.error(f"Failed to create memory: {e}")
            raise DatabaseException(f"Failed to create memory: {e}")

    async def update_memory(self, memory_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update an existing memory."""
        try:
            if not updates:
                return False

            # Build dynamic update query
            set_parts = []
            params = []

            for key, value in updates.items():
                if key in ['priority', 'confidence', 'ttl_days', 'due_ts']:
                    set_parts.append(f"{key} = ?")
                    params.append(value)
                elif key in ['content', 'due_text', 'canonical_key', 'source']:
                    set_parts.append(f"{key} = ?")
                    params.append(value)
                elif key == 'tags':
                    set_parts.append("tags = ?")
                    params.append(','.join(value) if value else None)
                elif key == 'memory_type':
                    set_parts.append("type = ?")
                    params.append(value.value)

            if not set_parts:
                return False

            # Add updated_at timestamp
            set_parts.append("updated_at = ?")
            params.append(int(datetime.utcnow().timestamp()))

            query = f"""
                UPDATE memories
                SET {', '.join(set_parts)}
                WHERE id = ? AND user_id = ?
            """

            params.extend([memory_id, user_id])

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_update,
                query,
                params
            )

            success = result > 0
            if success:
                logger.info(f"Updated memory {memory_id} for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to update memory {memory_id}: {e}")
            raise DatabaseException(f"Failed to update memory: {e}")

    async def delete_memory(self, memory_id: str, user_id: str) -> bool:
        """Delete a memory."""
        try:
            query = "DELETE FROM memories WHERE id = ? AND user_id = ?"

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_update,
                query,
                [memory_id, user_id]
            )

            success = result > 0
            if success:
                logger.info(f"Deleted memory {memory_id} for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to delete memory {memory_id}: {e}")
            raise DatabaseException(f"Failed to delete memory: {e}")

    async def search_memories(
        self,
        user_id: str,
        query: str,
        limit: int = 20,
        memory_type: Optional[MemoryType] = None
    ) -> MemorySearchResult:
        """Search memories using text query."""
        try:
            # Simple text search using LIKE
            search_query = f"""
                SELECT id, user_id, ts, type, content, priority, confidence,
                       ttl_days, due_text, due_ts, canonical_key, source, tags,
                       created_at, updated_at
                FROM memories
                WHERE user_id = ? AND content LIKE ?
            """

            params = [user_id, f"%{query}%"]

            if memory_type:
                search_query += " AND type = ?"
                params.append(memory_type.value)

            search_query += " ORDER BY ts DESC LIMIT ?"
            params.append(limit)

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_query,
                search_query,
                params
            )

            memories = [self._memory_to_model(row) for row in result]

            return MemorySearchResult(
                memories=memories,
                total_count=len(memories),
                search_query=query
            )

        except Exception as e:
            logger.error(f"Failed to search memories for user {user_id}: {e}")
            raise DatabaseException(f"Failed to search memories: {e}")

    # Synchronous helper methods for async execution
    def _execute_query(self, query: str, params: list) -> List[tuple]:
        """Execute a SELECT query synchronously."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchall()

    def _execute_insert(self, query: str, params: list) -> int:
        """Execute an INSERT query synchronously."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            conn.commit()
            return cursor.lastrowid

    def _execute_update(self, query: str, params: list) -> int:
        """Execute an UPDATE/DELETE query synchronously."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            conn.commit()
            return cursor.rowcount


class SQLiteTaskRepository(ITaskRepository):
    """
    SQLite implementation of the task repository interface.

    Handles all task-related database operations using SQLite.
    """

    def __init__(self, db_path: Optional[str] = None):
        """Initialize the repository with database path."""
        self.db_path = db_path or settings.database.sqlite_path
        self._ensure_db_exists()

    def _ensure_db_exists(self):
        """Ensure the database and tables exist."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()

                # Check if tables exist and get their schema
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'")
                table_exists = cursor.fetchone()

                if not table_exists:
                    # Create tasks table if it doesn't exist
                    cursor.execute("""
                        CREATE TABLE tasks (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id TEXT NOT NULL,
                            content TEXT NOT NULL,
                            status TEXT NOT NULL DEFAULT 'open',
                            priority INTEGER DEFAULT 2,
                            due_ts INTEGER,
                            completed_at INTEGER,
                            source_message TEXT,
                            created_at INTEGER,
                            updated_at INTEGER
                        )
                    """)
                else:
                    # Check if we need to add missing columns
                    cursor.execute("PRAGMA table_info(tasks)")
                    columns = [row[1] for row in cursor.fetchall()]

                    # Add missing columns if needed
                    missing_columns = []
                    if 'priority' not in columns:
                        missing_columns.append("priority INTEGER DEFAULT 2")
                    if 'due_ts' not in columns:
                        missing_columns.append("due_ts INTEGER")
                    if 'completed_at' not in columns:
                        missing_columns.append("completed_at INTEGER")
                    if 'source_message' not in columns:
                        missing_columns.append("source_message TEXT")
                    if 'created_at' not in columns:
                        missing_columns.append("created_at INTEGER")
                    if 'updated_at' not in columns:
                        missing_columns.append("updated_at INTEGER")

                    for column in missing_columns:
                        try:
                            cursor.execute(f"ALTER TABLE tasks ADD COLUMN {column}")
                        except sqlite3.OperationalError:
                            # Column might already exist or table structure is different
                            pass

                # Create indexes for performance (these are safe to run multiple times)
                try:
                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS idx_tasks_user_status
                        ON tasks(user_id, status)
                    """)

                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS idx_tasks_user_due
                        ON tasks(user_id, due_ts)
                    """)

                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS idx_tasks_created
                        ON tasks(created_at DESC)
                    """)
                    conn.commit()
                except sqlite3.OperationalError:
                    # Index creation failed, but table exists
                    pass

        except Exception as exc:
            logger.error(f"Failed to initialize task database: {exc}")
            raise DatabaseException(f"Database initialization failed: {exc}")

        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS task_suggestions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT NOT NULL,
                        ts INTEGER NOT NULL,
                        content TEXT NOT NULL,
                        priority INTEGER DEFAULT 2,
                        confidence REAL DEFAULT 0.5,
                        due_text TEXT,
                        due_ts INTEGER,
                        status TEXT NOT NULL DEFAULT 'pending',
                        reason TEXT,
                        source_message TEXT
                    )
                """)
                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_task_suggestions_user_status
                    ON task_suggestions(user_id, status)
                """)
                conn.commit()
        except Exception as exc:
            logger.error(f"Failed to initialize task suggestions table: {exc}")
            raise DatabaseException(f"Database initialization failed: {exc}")

    def _task_to_model(self, row: tuple) -> TaskItem:
        """Convert database row to TaskItem model."""
        return TaskItem(
            id=str(row[0]),
            user_id=row[1],
            content=row[2],
            status=TaskStatus(row[3]),
            priority=row[4],
            due_ts=row[5],
            completed_at=row[6],
            source_message=row[7],
            created_at=datetime.fromtimestamp(row[8]) if row[8] else datetime.utcnow(),
            updated_at=datetime.fromtimestamp(row[9]) if row[9] else datetime.utcnow()
        )

    def _task_suggestion_to_model(self, row: tuple) -> TaskSuggestion:
        due_ts_val = row[7]
        due_dt = datetime.utcfromtimestamp(due_ts_val) if due_ts_val else None
        created_at = datetime.utcfromtimestamp(row[2]) if row[2] else datetime.utcnow()
        return TaskSuggestion(
            id=str(row[0]),
            user_id=row[1],
            content=row[3],
            priority=row[4],
            confidence=row[5],
            due_text=row[6],
            due_ts=due_dt,
            status=TaskSuggestionStatus(row[8]),
            reason=row[9],
            source_message=row[10],
            created_at=created_at
        )

    async def get_tasks(
        self,
        user_id: str,
        status: Optional[TaskStatus] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[TaskItem]:
        """Get tasks for a user with optional filtering."""
        try:
            query = """
                SELECT id, user_id, content, status, priority, due_ts,
                       completed_at, source_message, created_at, updated_at
                FROM tasks
                WHERE user_id = ?
            """

            params = [user_id]

            if status:
                query += " AND status = ?"
                params.append(status.value)

            query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_query,
                query,
                params
            )

            return [self._task_to_model(row) for row in result]

        except Exception as e:
            logger.error(f"Failed to get tasks for user {user_id}: {e}")
            raise DatabaseException(f"Failed to retrieve tasks: {e}")

    async def get_task(self, task_id: str, user_id: str) -> Optional[TaskItem]:
        """Get a specific task by ID."""
        try:
            query = """
                SELECT id, user_id, content, status, priority, due_ts,
                       completed_at, source_message, created_at, updated_at
                FROM tasks
                WHERE id = ? AND user_id = ?
            """

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_query,
                query,
                [task_id, user_id]
            )

            if result:
                return self._task_to_model(result[0])

            return None

        except Exception as e:
            logger.error(f"Failed to get task {task_id}: {e}")
            raise DatabaseException(f"Failed to retrieve task: {e}")

    async def create_task(self, task: TaskItem) -> str:
        """Create a new task and return its ID."""
        try:
            now_ts = int(datetime.utcnow().timestamp())

            # Detect current table columns to handle legacy schemas
            columns = self._get_task_columns()

            base_cols = [
                "user_id", "content", "status", "priority",
                "due_ts", "completed_at", "source_message",
                "created_at", "updated_at"
            ]
            use_created_ts = "created_ts" in columns
            use_updated_ts = "updated_ts" in columns

            insert_cols = list(base_cols)
            if use_created_ts:
                insert_cols.append("created_ts")
            if use_updated_ts:
                insert_cols.append("updated_ts")

            placeholders = ", ".join(["?"] * len(insert_cols))
            query = f"INSERT INTO tasks ({', '.join(insert_cols)}) VALUES ({placeholders})"

            # Convert datetime objects to timestamps
            created_ts = int(task.created_at.timestamp()) if task.created_at else now_ts
            updated_ts = int(task.updated_at.timestamp()) if task.updated_at else now_ts
            completed_ts = int(task.completed_at.timestamp()) if task.completed_at else None
            due_ts = int(task.due_ts.timestamp()) if task.due_ts else None

            params = [
                task.user_id,
                task.content,
                task.status.value if hasattr(task.status, 'value') else str(task.status),
                task.priority,
                due_ts,
                completed_ts,
                task.source_message,
                created_ts,
                updated_ts
            ]
            if use_created_ts:
                params.append(created_ts)
            if use_updated_ts:
                params.append(updated_ts)

            loop = asyncio.get_event_loop()
            task_id = await loop.run_in_executor(
                None,
                self._execute_insert,
                query,
                params
            )

            logger.info(f"Created task {task_id} for user {task.user_id}")
            return str(task_id)

        except Exception as e:
            logger.error(f"Failed to create task: {e}")
            raise DatabaseException(f"Failed to create task: {e}")

    async def update_task(self, task_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
        """Update an existing task."""
        try:
            if not updates:
                return False

            # Build dynamic update query
            set_parts = []
            params = []

            for key, value in updates.items():
                if key in ['priority', 'due_ts', 'completed_at']:
                    set_parts.append(f"{key} = ?")
                    params.append(value)
                elif key in ['content', 'source_message']:
                    set_parts.append(f"{key} = ?")
                    params.append(value)
                elif key == 'status':
                    set_parts.append("status = ?")
                    params.append(value.value)

            if not set_parts:
                return False

            # Add updated_at (and updated_ts if present) timestamp
            now_ts = int(datetime.utcnow().timestamp())
            set_parts.append("updated_at = ?")
            params.append(now_ts)

            # Legacy updated_ts support
            columns = self._get_task_columns()
            if "updated_ts" in columns:
                set_parts.append("updated_ts = ?")
                params.append(now_ts)

            query = f"""
                UPDATE tasks
                SET {', '.join(set_parts)}
                WHERE id = ? AND user_id = ?
            """

            params.extend([task_id, user_id])

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_update,
                query,
                params
            )

            success = result > 0
            if success:
                logger.info(f"Updated task {task_id} for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to update task {task_id}: {e}")
            raise DatabaseException(f"Failed to update task: {e}")

    async def complete_task(self, task_id: str, user_id: str) -> bool:
        """Mark a task as completed."""
        try:
            now_ts = int(datetime.utcnow().timestamp())

            # Support legacy updated_ts column
            columns = self._get_task_columns()
            if "updated_ts" in columns:
                query = """
                    UPDATE tasks
                    SET status = ?, completed_at = ?, updated_at = ?, updated_ts = ?
                    WHERE id = ? AND user_id = ?
                """
                params = [TaskStatus.COMPLETED.value, now_ts, now_ts, now_ts, task_id, user_id]
            else:
                query = """
                    UPDATE tasks
                    SET status = ?, completed_at = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                """
                params = [TaskStatus.COMPLETED.value, now_ts, now_ts, task_id, user_id]

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_update,
                query,
                params
            )

            success = result > 0
            if success:
                logger.info(f"Completed task {task_id} for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to complete task {task_id}: {e}")
            raise DatabaseException(f"Failed to complete task: {e}")

    async def delete_task(self, task_id: str, user_id: str) -> bool:
        """Delete a task."""
        try:
            query = "DELETE FROM tasks WHERE id = ? AND user_id = ?"

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._execute_update,
                query,
                [task_id, user_id]
            )

            success = result > 0
            if success:
                logger.info(f"Deleted task {task_id} for user {user_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to delete task {task_id}: {e}")
            raise DatabaseException(f"Failed to delete task: {e}")

    # Synchronous helper methods for async execution
    def _execute_query(self, query: str, params: list) -> List[tuple]:
        """Execute a SELECT query synchronously."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchall()

    def _execute_insert(self, query: str, params: list) -> int:
        """Execute an INSERT query synchronously."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            conn.commit()
            return cursor.lastrowid

    def _execute_update(self, query: str, params: list) -> int:
        """Execute an UPDATE/DELETE query synchronously."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            conn.commit()
            return cursor.rowcount

    def _get_task_columns(self) -> list[str]:
        """Return the list of columns for the tasks table."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(tasks)")
            return [row[1] for row in cursor.fetchall()]
    async def add_suggested_task(
        self,
        user_id: str,
        content: str,
        priority: int,
        confidence: float,
        due_text: Optional[str],
        due_ts: Optional[datetime],
        reason: Optional[str],
        source_message: Optional[str]
    ) -> str:
        try:
            now_ts = int(datetime.utcnow().timestamp())
            due_epoch = int(due_ts.timestamp()) if isinstance(due_ts, datetime) else None

            query = (
                "INSERT INTO task_suggestions (user_id, ts, content, priority, confidence, due_text, due_ts, status, reason, source_message) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)"
            )
            params = [
                user_id,
                now_ts,
                content,
                priority,
                confidence,
                due_text,
                due_epoch,
                reason,
                source_message
            ]

            loop = asyncio.get_event_loop()
            suggestion_id = await loop.run_in_executor(
                None,
                self._execute_insert,
                query,
                params
            )
            return str(suggestion_id)

        except Exception as exc:
            logger.error(f"Failed to add task suggestion: {exc}")
            raise DatabaseException(f"Failed to add task suggestion: {exc}")

    async def list_task_suggestions(
        self,
        user_id: str,
        status: str = "pending",
        limit: int = 50
    ) -> List[TaskSuggestion]:
        try:
            query = (
                "SELECT id, user_id, ts, content, priority, confidence, due_text, due_ts, status, reason, source_message "
                "FROM task_suggestions WHERE user_id = ? AND status = ? ORDER BY ts DESC LIMIT ?"
            )
            params = [user_id, status, limit]

            loop = asyncio.get_event_loop()
            rows = await loop.run_in_executor(
                None,
                self._execute_query,
                query,
                params
            )

            suggestions: List[Dict[str, Any]] = []
            return [self._task_suggestion_to_model(row) for row in rows]

        except Exception as exc:
            logger.error(f"Failed to list task suggestions: {exc}")
            raise DatabaseException(f"Failed to list task suggestions: {exc}")

    async def get_task_suggestion(self, suggestion_id: str, user_id: str) -> Optional[TaskSuggestion]:
        try:
            query = (
                "SELECT id, user_id, ts, content, priority, confidence, due_text, due_ts, status, reason, source_message "
                "FROM task_suggestions WHERE id = ? AND user_id = ?"
            )
            params = [suggestion_id, user_id]

            loop = asyncio.get_event_loop()
            rows = await loop.run_in_executor(
                None,
                self._execute_query,
                query,
                params
            )

            if not rows:
                return None
            return self._task_suggestion_to_model(rows[0])

        except Exception as exc:
            logger.error(f"Failed to get task suggestion {suggestion_id}: {exc}")
            raise DatabaseException(f"Failed to get task suggestion: {exc}")

    async def update_task_suggestion(
        self,
        suggestion_id: str,
        user_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        if not updates:
            return False
        try:
            set_clauses: List[str] = []
            params: List[Any] = []

            for key, value in updates.items():
                if key == "status" and isinstance(value, TaskSuggestionStatus):
                    value = value.value
                if key == "due_ts" and isinstance(value, datetime):
                    value = int(value.timestamp())
                set_clauses.append(f"{key} = ?")
                params.append(value)

            params.extend([suggestion_id, user_id])
            query = (
                f"UPDATE task_suggestions SET {', '.join(set_clauses)} WHERE id = ? AND user_id = ?"
            )

            loop = asyncio.get_event_loop()
            rowcount = await loop.run_in_executor(
                None,
                self._execute_update,
                query,
                params
            )
            return rowcount > 0

        except Exception as exc:
            logger.error(f"Failed to update task suggestion: {exc}")
            raise DatabaseException(f"Failed to update task suggestion: {exc}")
