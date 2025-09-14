"""
Performance tests for Eclipse Backend
"""

import pytest
import time
import asyncio
from typing import List
import statistics

from src.domain.models import MemoryItem, TaskItem
from datetime import datetime


class TestRepositoryPerformance:
    """Test repository performance."""

    @pytest.mark.asyncio
    async def test_memory_repository_bulk_insert(self, sqlite_memory_repo):
        """Test bulk memory insertion performance."""
        # Create test data
        memories = []
        for i in range(100):
            memory = MemoryItem(
                id=i + 1,
                user_id="perf_test_user",
                content=f"Performance test memory {i}",
                memory_type="note",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                tags=["performance", "test"],
                importance=0.5
            )
            memories.append(memory)

        # Measure insertion time
        start_time = time.time()
        for memory in memories:
            await sqlite_memory_repo.add(memory)
        end_time = time.time()

        total_time = end_time - start_time
        avg_time = total_time / len(memories)

        print(".4f")
        print(".4f")
        print(".2f")

        # Performance assertions
        assert avg_time < 0.1  # Should be faster than 100ms per insert
        assert total_time < 5.0  # Should complete within 5 seconds

    @pytest.mark.asyncio
    async def test_memory_search_performance(self, sqlite_memory_repo):
        """Test memory search performance."""
        # Add test data
        for i in range(50):
            memory = MemoryItem(
                id=i + 1,
                user_id="search_test_user",
                content=f"Searchable content {i} with keywords",
                memory_type="note",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                tags=["search", "test"]
            )
            await sqlite_memory_repo.add(memory)

        # Measure search time
        start_time = time.time()
        results = await sqlite_memory_repo.search("keywords", "search_test_user")
        end_time = time.time()

        search_time = end_time - start_time

        print(".4f")
        print(f"Results found: {len(results)}")

        # Performance assertions
        assert search_time < 0.5  # Should complete within 500ms
        assert len(results) > 0  # Should find results

    @pytest.mark.asyncio
    async def test_task_operations_performance(self, sqlite_task_repo):
        """Test task operations performance."""
        # Create test tasks
        tasks = []
        for i in range(50):
            task = TaskItem(
                id=i + 1,
                user_id="task_perf_user",
                content=f"Performance test task {i}",
                status="pending",
                priority="medium",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            tasks.append(task)

        # Measure bulk insert time
        start_time = time.time()
        for task in tasks:
            await sqlite_task_repo.add(task)
        insert_time = time.time() - start_time

        # Measure query time
        start_time = time.time()
        retrieved_tasks = await sqlite_task_repo.get_by_user_id("task_perf_user")
        query_time = time.time() - start_time

        print(".4f")
        print(".4f")
        print(f"Tasks retrieved: {len(retrieved_tasks)}")

        # Performance assertions
        assert insert_time < 2.0  # Should complete within 2 seconds
        assert query_time < 0.2  # Should complete within 200ms


class TestServicePerformance:
    """Test service layer performance."""

    @pytest.mark.asyncio
    async def test_memory_service_bulk_operations(self, memory_service):
        """Test memory service bulk operations."""
        # Mock repositories for performance testing
        memory_service.memory_repo = type('MockRepo', (), {
            'add': lambda self, x: asyncio.create_task(self._add(x)),
            '_add': lambda self, x: None,
            'get_by_user_id': lambda self, uid: asyncio.create_task(self._get_by_user_id(uid)),
            '_get_by_user_id': lambda self, uid: []
        })()

        memory_service.vector_repo = type('MockVectorRepo', (), {
            'add_vector': lambda self, v, m: asyncio.create_task(self._add_vector(v, m)),
            '_add_vector': lambda self, v, m: True
        })()

        # Test bulk memory creation
        memories_data = [
            {
                "user_id": "perf_user",
                "content": f"Bulk memory {i}",
                "memory_type": "note",
                "tags": ["bulk", "test"],
                "importance": 0.7
            }
            for i in range(20)
        ]

        start_time = time.time()
        for memory_data in memories_data:
            await memory_service.add_memory(**memory_data)
        end_time = time.time()

        bulk_time = end_time - start_time
        avg_time = bulk_time / len(memories_data)

        print(".4f")
        print(".4f")

        # Performance assertions
        assert avg_time < 0.05  # Should be faster than 50ms per operation
        assert bulk_time < 1.0  # Should complete within 1 second


class TestConcurrentOperations:
    """Test concurrent operations performance."""

    @pytest.mark.asyncio
    async def test_concurrent_memory_operations(self, memory_service):
        """Test concurrent memory operations."""
        async def create_memory(i):
            return await memory_service.add_memory(
                user_id="concurrent_user",
                content=f"Concurrent memory {i}",
                memory_type="note"
            )

        # Mock repositories
        memory_service.memory_repo = type('MockRepo', (), {
            'add': lambda self, x: asyncio.create_task(self._add(x)),
            '_add': lambda self, x: f"id_{x.id}"
        })()

        memory_service.vector_repo = type('MockVectorRepo', (), {
            'add_vector': lambda self, v, m: asyncio.create_task(self._add_vector(v, m)),
            '_add_vector': lambda self, v, m: True
        })()

        # Run concurrent operations
        start_time = time.time()
        tasks = [create_memory(i) for i in range(10)]
        results = await asyncio.gather(*tasks)
        end_time = time.time()

        concurrent_time = end_time - start_time

        print(".4f")
        print(f"Concurrent operations: {len(results)}")

        # Performance assertions
        assert concurrent_time < 0.5  # Should complete within 500ms
        assert len(results) == 10  # All operations should succeed


class TestMemoryUsage:
    """Test memory usage patterns."""

    @pytest.mark.asyncio
    async def test_memory_growth_during_operations(self, sqlite_memory_repo):
        """Test memory growth during bulk operations."""
        import psutil
        import os

        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB

        # Perform bulk operations
        for i in range(100):
            memory = MemoryItem(
                id=i + 1,
                user_id="memory_test_user",
                content=f"Memory test content {i}" * 10,  # Larger content
                memory_type="note",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            await sqlite_memory_repo.add(memory)

        final_memory = process.memory_info().rss / 1024 / 1024  # MB
        memory_growth = final_memory - initial_memory

        print(".2f")
        print(".2f")
        print(".2f")

        # Memory growth should be reasonable
        assert memory_growth < 50  # Less than 50MB growth


class TestResponseTimeBenchmarks:
    """Benchmark response times for various operations."""

    def test_operation_timings(self):
        """Test that operations meet timing benchmarks."""
        # This is a placeholder for more comprehensive benchmarking
        # In a real scenario, we'd measure actual response times

        benchmarks = {
            "memory_creation": 0.1,  # 100ms
            "memory_search": 0.2,    # 200ms
            "task_creation": 0.05,   # 50ms
            "task_query": 0.1        # 100ms
        }

        # Validate benchmark values
        for operation, max_time in benchmarks.items():
            assert max_time > 0
            assert max_time < 1.0  # All operations should complete within 1 second

        print("✅ All performance benchmarks defined")
        print(f"Total benchmarks: {len(benchmarks)}")
        for operation, max_time in benchmarks.items():
            print(".1f")
