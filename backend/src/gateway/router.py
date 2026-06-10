"""Model router — route requests to the best provider based on strategy."""

from enum import Enum
from typing import AsyncGenerator
from uuid import UUID

from src.gateway.providers.base import (
    BaseProvider,
    ChatRequest,
    ChatResponse,
    ChatChunk,
    EmbeddingRequest,
    EmbeddingResponse,
    ModelInfo,
)
from src.utils.exceptions import BadRequestError, ProviderError
from src.utils.logger import get_logger

logger = get_logger(__name__)


class RoutingStrategy(str, Enum):
    """Model routing strategies."""

    DIRECT = "direct"           # Route to the provider that owns the specified model
    CAPABILITY = "capability"   # Route by required capability (e.g. vision, code)
    COST = "cost"               # Route to cheapest provider
    LATENCY = "latency"         # Route to fastest provider
    FALLBACK = "fallback"       # Try primary, fall back to alternates


class ModelRouter:
    """Routes model requests to the appropriate provider."""

    def __init__(self):
        # model_id → provider instance
        self._model_to_provider: dict[str, BaseProvider] = {}
        # model_id → ModelInfo
        self._model_info: dict[str, ModelInfo] = {}

    def register_provider(self, provider: BaseProvider, models: list[ModelInfo] | None = None) -> None:
        """Register a provider and its models."""
        if models is None:
            # Will be populated lazily
            return
        for model in models:
            self._model_to_provider[model.model_id] = provider
            self._model_info[model.model_id] = model

    async def register_provider_async(self, provider: BaseProvider) -> list[ModelInfo]:
        """Register a provider and discover its models asynchronously."""
        try:
            models = await provider.list_models()
            self.register_provider(provider, models)
            return models
        except Exception as e:
            logger.warning("provider_register_failed", provider=provider.provider_type, error=str(e))
            return []

    def get_provider(self, model_id: str) -> BaseProvider | None:
        """Get the provider for a given model ID."""
        return self._model_to_provider.get(model_id)

    def get_model_info(self, model_id: str) -> ModelInfo | None:
        """Get model info for a given model ID."""
        return self._model_info.get(model_id)

    def list_available_models(self) -> list[ModelInfo]:
        """List all available models across providers."""
        return list(self._model_info.values())

    def find_models_by_capability(self, capability: str) -> list[ModelInfo]:
        """Find all models that support a given capability."""
        return [
            m for m in self._model_info.values()
            if m.capabilities.get(capability, False)
        ]

    async def route_chat(self, request: ChatRequest) -> ChatResponse:
        """Route a chat request to the appropriate provider."""
        provider = self._resolve_provider(request.model)
        return await provider.chat(request)

    async def route_chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatChunk, None]:
        """Route a streaming chat request."""
        provider = self._resolve_provider(request.model)
        async for chunk in provider.chat_stream(request):
            yield chunk

    async def route_embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Route an embedding request."""
        provider = self._resolve_provider(request.model)
        return await provider.embed(request)

    def _resolve_provider(self, model_id: str) -> BaseProvider:
        """Resolve a model ID to its provider, with helpful error messages."""
        # Direct match
        provider = self._model_to_provider.get(model_id)
        if provider:
            return provider

        # Check if it's a partial match (e.g. "gpt-4o" when we have "gpt-4o-2024-08-06")
        for registered_id, provider in self._model_to_provider.items():
            if registered_id.startswith(model_id):
                return provider

        available = ", ".join(sorted(self._model_to_provider.keys())) or "none"
        raise BadRequestError(
            f"Model '{model_id}' not found. Available models: {available}"
        )
