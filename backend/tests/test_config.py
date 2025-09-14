"""
Test configuration management
"""

import pytest
from src.core.config import Settings, get_database_config, get_llm_config, get_api_config


def test_settings_creation():
    """Test that settings can be created successfully."""
    settings = Settings()
    assert settings is not None
    assert settings.database.sqlite_path is not None
    assert settings.api.host is not None


def test_database_config():
    """Test database configuration."""
    config = get_database_config()
    assert config.sqlite_path is not None
    assert config.redis_host is not None
    assert config.session_ttl_seconds > 0


def test_llm_config():
    """Test LLM configuration."""
    config = get_llm_config()
    assert config.model_name is not None
    assert config.extractor_model is not None


def test_api_config():
    """Test API configuration."""
    config = get_api_config()
    assert config.host is not None
    assert config.port > 0
    assert config.api_prefix is not None


def test_data_path_generation():
    """Test data path generation."""
    settings = Settings()
    path = settings.get_data_path("test.db")
    assert "test.db" in str(path)
    assert "data" in str(path)
