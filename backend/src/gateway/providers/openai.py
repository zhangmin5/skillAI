"""OpenAI provider adapter using the official SDK."""

import json
from typing import AsyncGenerator

import httpx
from openai import AsyncOpenAI

from src.gateway.providers.base import (
    BaseProvider,
    ChatChunk,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    EmbeddingRequest,
    EmbeddingResponse,
    MessageRole,
    ModelInfo,
)
from src.utils.exceptions import ProviderError


class OpenAIProvider(BaseProvider):
    """Provider adapter for OpenAI-compatible APIs (OpenAI, Azure, and any compatible endpoint)."""

    provider_type = "openai"

    # Default models with their capabilities
    DEFAULT_MODELS = [
        ModelInfo("gpt-4o", "GPT-4o", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 16384, 128000, {"input_per_1k_tokens": 0.0025, "output_per_1k_tokens": 0.01}),
        ModelInfo("gpt-4o-mini", "GPT-4o Mini", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 16384, 128000, {"input_per_1k_tokens": 0.00015, "output_per_1k_tokens": 0.0006}),
        ModelInfo("gpt-4-turbo", "GPT-4 Turbo", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 4096, 128000, {"input_per_1k_tokens": 0.01, "output_per_1k_tokens": 0.03}),
        ModelInfo("o1", "o1", {"text": True, "code": True, "reasoning": True, "streaming": True}, 32768, 200000, {"input_per_1k_tokens": 0.015, "output_per_1k_tokens": 0.06}),
        ModelInfo("text-embedding-3-small", "Embedding 3 Small", {"embedding": True}, 8191, 8191, {"input_per_1k_tokens": 0.00002}),
        ModelInfo("text-embedding-3-large", "Embedding 3 Large", {"embedding": True}, 8191, 8191, {"input_per_1k_tokens": 0.00013}),
    ]

    def __init__(self, api_key: str | None = None, base_url: str | None = None, config: dict | None = None):
        super().__init__(api_key, base_url, config)
        self._client: AsyncOpenAI | None = None

    @property
    def client(self) -> AsyncOpenAI:
        if self._client is None:
            kwargs = {"api_key": self.api_key or "dummy"}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            self._client = AsyncOpenAI(**kwargs)
        return self._client

    def _convert_messages(self, messages: list[ChatMessage]) -> list[dict]:
        """Convert unified messages to OpenAI format."""
        result = []
        for msg in messages:
            d: dict = {"role": msg.role.value, "content": msg.content or ""}
            if msg.name:
                d["name"] = msg.name
            if msg.tool_calls:
                d["tool_calls"] = msg.tool_calls
            if msg.tool_call_id:
                d["tool_call_id"] = msg.tool_call_id
            result.append(d)
        return result

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            kwargs: dict = {
                "model": request.model,
                "messages": self._convert_messages(request.messages),
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "top_p": request.top_p,
                "stream": False,
            }
            if request.tools:
                kwargs["tools"] = request.tools
            if request.tool_choice:
                kwargs["tool_choice"] = request.tool_choice
            if request.stop:
                kwargs["stop"] = request.stop

            response = await self.client.chat.completions.create(**kwargs)

            return ChatResponse(
                id=response.id,
                model=response.model,
                choices=[choice.model_dump() for choice in response.choices],
                usage=response.usage.model_dump() if response.usage else {},
            )
        except Exception as e:
            raise ProviderError("openai", str(e))

    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatChunk, None]:
        try:
            kwargs: dict = {
                "model": request.model,
                "messages": self._convert_messages(request.messages),
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "top_p": request.top_p,
                "stream": True,
            }
            if request.tools:
                kwargs["tools"] = request.tools
            if request.tool_choice:
                kwargs["tool_choice"] = request.tool_choice

            stream = await self.client.chat.completions.create(**kwargs)
            async for chunk in stream:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta is None:
                    continue

                tool_calls = None
                if delta.tool_calls:
                    tool_calls = [tc.model_dump() for tc in delta.tool_calls]

                yield ChatChunk(
                    id=chunk.id,
                    model=chunk.model,
                    content=delta.content or "",
                    tool_calls=tool_calls,
                    finish_reason=chunk.choices[0].finish_reason if chunk.choices else None,
                )
        except Exception as e:
            raise ProviderError("openai", str(e))

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        try:
            input_texts = request.input if isinstance(request.input, list) else [request.input]
            response = await self.client.embeddings.create(
                model=request.model,
                input=input_texts,
            )
            return EmbeddingResponse(
                model=response.model,
                data=[item.model_dump() for item in response.data],
                usage=response.usage.model_dump() if response.usage else {},
            )
        except Exception as e:
            raise ProviderError("openai", str(e))

    async def list_models(self) -> list[ModelInfo]:
        return self.DEFAULT_MODELS.copy()
