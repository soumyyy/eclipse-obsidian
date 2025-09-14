"""
Dependency injection container for Eclipse Backend

This module provides a simple dependency injection container to manage
service dependencies and provide clean separation of concerns.
"""

from typing import TypeVar, Generic, Dict, Any, Optional, Type
from contextlib import contextmanager
from contextvars import ContextVar

from .logging import get_logger

logger = get_logger(__name__)

T = TypeVar('T')


class DependencyContainer:
    """Simple dependency injection container."""

    def __init__(self):
        self._services: Dict[Type, Any] = {}
        self._factories: Dict[Type, callable] = {}
        self._singletons: Dict[Type, Any] = {}

    def register(self, interface: Type[T], implementation: Type[T], singleton: bool = True):
        """
        Register a service implementation.

        Args:
            interface: The interface/abstract class
            implementation: The concrete implementation
            singleton: Whether to create a singleton instance
        """
        if singleton:
            self._services[interface] = implementation
        else:
            self._factories[interface] = implementation

    def register_instance(self, interface: Type[T], instance: T):
        """
        Register a pre-created instance.

        Args:
            interface: The interface/abstract class
            instance: The instance to register
        """
        self._singletons[interface] = instance

    def resolve(self, interface: Type[T]) -> T:
        """
        Resolve a service instance.

        Args:
            interface: The interface to resolve

        Returns:
            The resolved service instance

        Raises:
            ValueError: If the interface is not registered
        """
        # Check singletons first
        if interface in self._singletons:
            return self._singletons[interface]

        # Check services (singleton factories)
        if interface in self._services:
            if interface not in self._singletons:
                self._singletons[interface] = self._services[interface]()
            return self._singletons[interface]

        # Check factories (transient)
        if interface in self._factories:
            return self._factories[interface]()

        raise ValueError(f"No registration found for {interface}")

    def has_registration(self, interface: Type[T]) -> bool:
        """Check if an interface is registered."""
        return (
            interface in self._singletons or
            interface in self._services or
            interface in self._factories
        )

    def clear(self):
        """Clear all registrations (useful for testing)."""
        self._services.clear()
        self._factories.clear()
        self._singletons.clear()


# Global container instance
_container = DependencyContainer()


def register_service(interface: Type[T], implementation: Type[T], singleton: bool = True):
    """Register a service with the global container."""
    _container.register(interface, implementation, singleton)


def register_instance(interface: Type[T], instance: T):
    """Register an instance with the global container."""
    _container.register_instance(interface, instance)


def resolve(interface: Type[T]) -> T:
    """Resolve a service from the global container."""
    return _container.resolve(interface)


def has_registration(interface: Type[T]) -> bool:
    """Check if an interface is registered in the global container."""
    return _container.has_registration(interface)


def clear_container():
    """Clear the global container (useful for testing)."""
    _container.clear()


# Context manager for scoped dependencies (useful for testing)
@contextmanager
def scoped_container():
    """Create a scoped container for testing."""
    global _container
    original_container = _container
    try:
        _container = DependencyContainer()
        yield _container
    finally:
        _container = original_container


# Service interfaces (abstract base classes)
class IService:
    """Base interface for all services."""
    pass


class IRepository:
    """Base interface for all repositories."""
    pass


class IExternalService:
    """Base interface for external service adapters."""
    pass


# Common service interfaces
class IChatService(IService):
    """Interface for chat service."""
    pass


class IMemoryService(IService):
    """Interface for memory service."""
    pass


class ITaskService(IService):
    """Interface for task service."""
    pass


class ISessionService(IService):
    """Interface for session service."""
    pass


class IRetrievalService(IService):
    """Interface for retrieval service."""
    pass


# Repository interfaces
class IMemoryRepository(IRepository):
    """Interface for memory repository."""
    pass


class ITaskRepository(IRepository):
    """Interface for task repository."""
    pass


class ISessionRepository(IRepository):
    """Interface for session repository."""
    pass


class ICacheRepository(IRepository):
    """Interface for cache repository."""
    pass


class IVectorRepository(IRepository):
    """Interface for vector repository."""
    pass


# External service interfaces
class ILLMAdapter(IExternalService):
    """Interface for LLM service adapter."""
    pass


class IGitHubAdapter(IExternalService):
    """Interface for GitHub service adapter."""
    pass


class IFileAdapter(IExternalService):
    """Interface for file processing adapter."""
    pass


# Factory functions for common services
def create_service_factory():
    """Create and configure the service factory."""
    from ..services.chat_service import ChatService
    from ..services.memory_service import MemoryService
    from ..services.task_service import TaskService
    from ..services.session_service import SessionService

    # Register service implementations
    try:
        register_service(IChatService, ChatService)
        register_service(IMemoryService, MemoryService)
        register_service(ITaskService, TaskService)
        register_service(ISessionService, SessionService)
        logger.info("Service factory configured successfully")
    except Exception as e:
        logger.error(f"Service registration failed: {e}")
        logger.error(f"Available classes: ChatService={ChatService}, MemoryService={MemoryService}, TaskService={TaskService}, SessionService={SessionService}")
        raise  # Re-raise the exception to see what's wrong


def create_repository_factory():
    """Create and configure the repository factory."""
    from ..infrastructure.database.sqlite_repo import SQLiteMemoryRepository, SQLiteTaskRepository
    from ..infrastructure.cache.redis_repo import RedisSessionRepository, RedisCacheRepository
    from ..infrastructure.vector_db.faiss_repo import FAISSSearchRepository

    # Register repositories
    register_service(IMemoryRepository, SQLiteMemoryRepository)
    register_service(ITaskRepository, SQLiteTaskRepository)
    register_service(ISessionRepository, RedisSessionRepository)
    register_service(ICacheRepository, RedisCacheRepository)
    register_service(IVectorRepository, FAISSSearchRepository)

    logger.info("Repository factory configured")


def create_adapter_factory():
    """Create and configure the adapter factory."""
    from ..interfaces.llm_adapter import LLMAdapterFactory
    from ..interfaces.github_adapter import GitHubAdapter
    from ..interfaces.file_adapter import FileProcessingAdapter

    # Register adapters
    register_instance(ILLMAdapter, LLMAdapterFactory.get_default_adapter())
    register_service(IGitHubAdapter, GitHubAdapter)
    register_service(IFileAdapter, FileProcessingAdapter)

    logger.info("Adapter factory configured")


def initialize_dependencies():
    """Initialize all dependencies for the application."""
    logger.info("Initializing application dependencies")

    # Create factories
    create_service_factory()
    create_repository_factory()
    create_adapter_factory()

    logger.info("All dependencies initialized successfully")


# Dependencies will be initialized when first accessed
# initialize_dependencies()  # Removed auto-initialization to prevent circular imports
