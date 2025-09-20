"""
Configuration management for Eclipse Backend

This module provides centralized configuration management using Pydantic settings.
All environment variables and configuration options are defined here.
"""

import os
from pathlib import Path
from typing import Optional, List
from pydantic import BaseModel, Field, validator
from pydantic_settings import BaseSettings


class DatabaseConfig(BaseSettings):
    """Database configuration settings."""

    # SQLite settings
    sqlite_path: str = Field(default="data/memory.sqlite", env="SQLITE_PATH")
    sqlite_memory_path: str = Field(default="data/memory.sqlite", env="SQLITE_MEMORY_PATH")

    # Redis settings
    redis_host: str = Field(default="localhost", env="REDIS_HOST")
    redis_port: int = Field(default=6379, env="REDIS_PORT")
    redis_db: int = Field(default=0, env="REDIS_DB")
    redis_password: Optional[str] = Field(default=None, env="REDIS_PASSWORD")
    redis_url: Optional[str] = Field(default=None, env="REDIS_URL")

    # Upstash Redis (for production)
    upstash_redis_url: Optional[str] = Field(default=None, env="UPSTASH_REDIS_REST_URL")
    upstash_redis_token: Optional[str] = Field(default=None, env="UPSTASH_REDIS_REST_TOKEN")

    # TTL settings
    session_ttl_seconds: int = Field(default=3600, env="SESSION_TTL_SECONDS")
    chat_history_ttl_seconds: int = Field(default=604800, env="CHAT_HISTORY_TTL_SECONDS")  # 7 days
    chat_cache_ttl_seconds: int = Field(default=120, env="CHAT_CACHE_TTL_SECONDS")

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"  # Allow extra fields for backward compatibility
        extra = "allow"  # Allow extra fields for backward compatibility


class LLMConfig(BaseSettings):
    """LLM configuration settings."""

    # Cerebras settings
    cerebras_api_key: Optional[str] = Field(default=None, env="CEREBRAS_API_KEY")
    model_name: str = Field(default="gpt-oss-120b", env="MODEL_NAME")
    extractor_model: str = Field(default="gpt-oss-120b", env="EXTRACTOR_MODEL")

    # OpenAI settings (for fallback/alternative)
    openai_api_key: Optional[str] = Field(default=None, env="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4", env="OPENAI_MODEL")

    # Generation controls
    max_tokens: int = Field(default=3072, env="LLM_MAX_TOKENS")

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"  # Allow extra fields for backward compatibility


class GitHubConfig(BaseSettings):
    """GitHub integration settings."""

    owner: Optional[str] = Field(default=None, env="GITHUB_OWNER")
    repo: Optional[str] = Field(default=None, env="GITHUB_REPO")
    token: Optional[str] = Field(default=None, env="GITHUB_TOKEN")
    ref: Optional[str] = Field(default=None, env="GITHUB_REF")

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"  # Allow extra fields for backward compatibility


class MemoryConfig(BaseSettings):
    """Memory and performance settings."""

    # Memory limits
    memory_limit_mb: int = Field(default=1024, env="MEMORY_LIMIT_MB")
    memory_warning_mb: int = Field(default=768, env="MEMORY_WARNING_MB")
    memory_critical_mb: int = Field(default=896, env="MEMORY_CRITICAL_MB")

    # Task detection
    smart_task_detection: bool = Field(default=True, env="SMART_TASK_DETECTION")

    # Memory extraction
    auto_memory_extraction: bool = Field(default=True, env="AUTO_MEMORY")

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"  # Allow extra fields for backward compatibility


class APIConfig(BaseSettings):
    """API and server settings."""

    # Server settings
    host: str = Field(default="0.0.0.0", env="HOST")
    port: int = Field(default=8000, env="PORT")
    workers: int = Field(default=1, env="WORKERS")

    # Security
    backend_api_key: Optional[str] = Field(default=None, env="BACKEND_API_KEY")
    cors_origins: List[str] = Field(default=["http://localhost:3000"], env="CORS_ORIGINS")

    # API settings
    api_prefix: str = Field(default="/api", env="API_PREFIX")
    debug: bool = Field(default=False, env="DEBUG")

    @validator('cors_origins', pre=True)
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(',')]
        return v

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"  # Allow extra fields for backward compatibility


class LoggingConfig(BaseSettings):
    """Logging configuration."""

    level: str = Field(default="INFO", env="LOG_LEVEL")
    format: str = Field(
        default="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        env="LOG_FORMAT"
    )
    file_path: Optional[str] = Field(default=None, env="LOG_FILE_PATH")

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"  # Allow extra fields for backward compatibility


class Settings(BaseSettings):
    """Main application settings."""

    # Base paths
    base_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent)
    data_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "data")

    # Sub-configurations
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    github: GitHubConfig = Field(default_factory=GitHubConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"  # Allow extra fields for backward compatibility

    def get_data_path(self, filename: str) -> Path:
        """Get full path for a file in the data directory."""
        return self.data_dir / filename

    def ensure_data_dir(self) -> None:
        """Ensure the data directory exists."""
        self.data_dir.mkdir(parents=True, exist_ok=True)


# Global settings instance
settings = Settings()

# Convenience functions for backward compatibility
def get_database_config() -> DatabaseConfig:
    """Get database configuration."""
    return settings.database

def get_llm_config() -> LLMConfig:
    """Get LLM configuration."""
    return settings.llm

def get_api_config() -> APIConfig:
    """Get API configuration."""
    return settings.api

def get_memory_config() -> MemoryConfig:
    """Get memory configuration."""
    return settings.memory


# Legacy constants for backward compatibility
DATA_DIR = "./data"
INDEX_FAISS = f"{DATA_DIR}/index.faiss"
DOCS_PKL = f"{DATA_DIR}/docs.pkl"

# Memory limits (legacy)
MEMORY_WARNING_MB = 512
MEMORY_LIMIT_MB = 1024
MEMORY_CRITICAL_MB = 1536
