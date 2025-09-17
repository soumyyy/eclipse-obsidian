"""
LLM Adapter Implementation

This module provides adapter implementations for Large Language Model services,
providing a consistent interface for different LLM providers.
"""

import asyncio
from typing import List, Dict, Any, Optional, Union
from abc import ABC, abstractmethod

from ..core.config import settings
from ..core.exceptions import LLMException
from ..core.logging import get_logger

logger = get_logger(__name__)


class LLMAdapter(ABC):
    """Abstract base class for LLM adapters."""

    @abstractmethod
    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 800,
        stream: bool = False
    ) -> Union[str, Any]:
        """Generate chat completion."""
        pass

    @abstractmethod
    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the model."""
        pass


class CerebrasAdapter(LLMAdapter):
    """
    Adapter for Cerebras LLM service.

    Provides integration with Cerebras Cloud SDK.
    """

    def __init__(self):
        """Initialize the Cerebras adapter."""
        self._client = None
        self._model = settings.llm.model_name
        self._extractor_model = settings.llm.extractor_model

    def _get_client(self):
        """Get or create Cerebras client."""
        if self._client is not None:
            return self._client

        try:
            # Import here to avoid circular imports
            from clients.llm_cerebras import _client as get_cerebras_client
            self._client = get_cerebras_client()
            return self._client
        except ImportError:
            # Fallback to direct import if the old client is available
            try:
                from cerebras.cloud.sdk import Cerebras

                api_key = settings.llm.cerebras_api_key
                if not api_key:
                    raise LLMException("Cerebras API key not configured")

                self._client = Cerebras(api_key=api_key)
                return self._client
            except ImportError:
                raise LLMException("Cerebras SDK not available")
            except Exception as e:
                raise LLMException(f"Failed to initialize Cerebras client: {e}")

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 800,
        stream: bool = False
    ) -> Union[str, Any]:
        """Generate chat completion using Cerebras."""
        try:
            client = self._get_client()
            loop = asyncio.get_event_loop()

            if stream:
                # For streaming, return the stream object
                stream_response = await loop.run_in_executor(
                    None,
                    lambda: client.chat.completions.create(
                        model=self._model,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        stream=True
                    )
                )
                return stream_response
            else:
                # For non-streaming, return the text response
                response = await loop.run_in_executor(
                    None,
                    lambda: client.chat.completions.create(
                        model=self._model,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        stream=False
                    )
                )

                if hasattr(response, 'choices') and response.choices:
                    return response.choices[0].message.content

                return ""

        except Exception as e:
            logger.error(f"Cerebras API error: {e}")
            raise LLMException(f"Cerebras API call failed: {e}")

    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the Cerebras model."""
        return {
            "provider": "cerebras",
            "model": self._model,
            "extractor_model": self._extractor_model,
            "supports_streaming": True,
            "max_tokens": 8192,  # Typical for Cerebras models
            "context_window": 4096  # Adjust based on actual model
        }


class OpenAIAdapter(LLMAdapter):
    """
    Adapter for OpenAI LLM service.

    Provides integration with OpenAI API as fallback/alternative.
    """

    def __init__(self):
        """Initialize the OpenAI adapter."""
        self._client = None
        self._model = settings.llm.openai_model or "gpt-4"

    def _get_client(self):
        """Get or create OpenAI client."""
        if self._client is not None:
            return self._client

        try:
            import openai

            api_key = settings.llm.openai_api_key
            if not api_key:
                raise LLMException("OpenAI API key not configured")

            self._client = openai.OpenAI(api_key=api_key)
            return self._client
        except ImportError:
            raise LLMException("OpenAI SDK not available")
        except Exception as e:
            raise LLMException(f"Failed to initialize OpenAI client: {e}")

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 800,
        stream: bool = False
    ) -> Union[str, Any]:
        """Generate chat completion using OpenAI."""
        try:
            client = self._get_client()
            loop = asyncio.get_event_loop()

            if stream:
                # For streaming, return the stream object
                stream_response = await loop.run_in_executor(
                    None,
                    lambda: client.chat.completions.create(
                        model=self._model,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        stream=True
                    )
                )
                return stream_response
            else:
                # For non-streaming, return the text response
                response = await loop.run_in_executor(
                    None,
                    lambda: client.chat.completions.create(
                        model=self._model,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        stream=False
                    )
                )

                if hasattr(response, 'choices') and response.choices:
                    return response.choices[0].message.content

                return ""

        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise LLMException(f"OpenAI API call failed: {e}")

    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the OpenAI model."""
        return {
            "provider": "openai",
            "model": self._model,
            "supports_streaming": True,
            "max_tokens": 4096,  # Adjust based on actual model
            "context_window": 8192  # Adjust based on actual model
        }


class MockAdapter(LLMAdapter):
    """Fallback adapter used when no real LLM provider is configured."""

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 800,
        stream: bool = False
    ) -> Any:
        # Create a trivial deterministic reply echoing the last user message
        last_user = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        prefix = "(mock) Response: "
        return prefix + (last_user[: max_tokens] if last_user else "Hello!")

    async def get_model_info(self) -> Dict[str, Any]:
        return {
            "provider": "mock",
            "model": "mock-echo",
            "supports_streaming": False,
            "max_tokens": 1024,
            "context_window": 2048
        }

class LLMAdapterFactory:
    """Factory for creating LLM adapters."""

    @staticmethod
    def create_adapter(provider: str = "cerebras") -> LLMAdapter:
        """
        Create an LLM adapter instance.

        Args:
            provider: The LLM provider to use ("cerebras" or "openai")

        Returns:
            LLMAdapter instance

        Raises:
            LLMException: If provider is not supported or configuration is missing
        """
        if provider.lower() == "cerebras":
            return CerebrasAdapter()
        elif provider.lower() == "openai":
            return OpenAIAdapter()
        else:
            raise LLMException(f"Unsupported LLM provider: {provider}")

    @staticmethod
    def get_available_providers() -> List[str]:
        """Get list of available LLM providers."""
        providers = []

        if settings.llm.cerebras_api_key:
            providers.append("cerebras")

        if settings.llm.openai_api_key:
            providers.append("openai")

        return providers

    @staticmethod
    def get_default_adapter() -> LLMAdapter:
        """Get the default LLM adapter based on configuration."""
        available = LLMAdapterFactory.get_available_providers()

        if not available:
            # Return a mock adapter in development/non-configured environments
            logger.warning("No LLM providers configured; using MockAdapter")
            return MockAdapter()

        # Prefer Cerebras if available, otherwise use first available
        if "cerebras" in available:
            return CerebrasAdapter()
        else:
            return LLMAdapterFactory.create_adapter(available[0])
