"""OpenAI-compatible provider base class.

Provides shared HTTP/SSE logic for providers that expose an
OpenAI-compatible REST API (/chat/completions, /embeddings, SSE streaming).
Subclasses only need to supply base_url, headers, model list and optionally
override small pieces of behaviour.
"""

import json
from typing import AsyncGenerator

import httpx

from src.gateway.providers.base import (
    BaseProvider,
    ChatChunk,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    EmbeddingRequest,
    EmbeddingResponse,
    ModelInfo,
)
from src.utils.exceptions import ProviderError


class OpenAICompatibleProvider(BaseProvider):
    """Base class for OpenAI-compatible HTTP API providers.

    Subclasses must set:
        provider_type   — str identifier (e.g. "tongyi")
        DEFAULT_BASE_URL — fallback base URL
        DEFAULT_MODELS   — list[ModelInfo]

    And may override:
        _get_headers()           — auth / content-type headers
        _convert_messages()      — message serialisation
        _build_chat_url()        — custom chat endpoint path
        _build_embed_url()       — custom embed endpoint path
        _build_chat_payload()    — extra / different payload fields
        _build_embed_payload()   — extra embed payload fields
    """

    provider_type: str = "openai_compatible"
    DEFAULT_BASE_URL: str = ""
    DEFAULT_MODELS: list[ModelInfo] = []

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        config: dict | None = None,
    ):
        effective_url = base_url or self.DEFAULT_BASE_URL
        super().__init__(api_key, effective_url, config)

    # ------------------------------------------------------------------
    # Overridable hooks
    # ------------------------------------------------------------------

    def _get_headers(self) -> dict:
        """Return HTTP headers for every request."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _convert_messages(self, messages: list[ChatMessage]) -> list[dict]:
        """Convert ChatMessage list to OpenAI-compatible dicts."""
        result: list[dict] = []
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

    def _build_chat_url(self) -> str:  # noqa: ANN101
        """Return the full chat completions URL."""
        return f"{self.base_url}/chat/completions"

    def _build_embed_url(self) -> str:  # noqa: ANN101
        """Return the full embeddings URL."""
        return f"{self.base_url}/embeddings"

    def _build_chat_payload(self, request: ChatRequest, *, stream: bool) -> dict:
        """Build the JSON payload for a chat request."""
        payload: dict = {
            "model": request.model,
            "messages": self._convert_messages(request.messages),
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p,
            "stream": stream,
        }
        if request.tools:
            payload["tools"] = request.tools
        if request.tool_choice:
            payload["tool_choice"] = request.tool_choice
        return payload

    def _build_embed_payload(self, request: EmbeddingRequest) -> dict:
        """Build the JSON payload for an embedding request."""
        texts = request.input if isinstance(request.input, list) else [request.input]
        return {"model": request.model, "input": texts}

    # ------------------------------------------------------------------
    # Core implementations
    # ------------------------------------------------------------------

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            payload = self._build_chat_payload(request, stream=False)
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.post(
                    self._build_chat_url(),
                    headers=self._get_headers(),
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()

            return ChatResponse(
                id=data.get("id", ""),
                model=data.get("model", request.model),
                choices=data.get("choices", []),
                usage=data.get("usage", {}),
            )
        except httpx.HTTPStatusError as e:
            raise ProviderError(
                self.provider_type,
                f"HTTP {e.response.status_code}: {e.response.text}",
            )
        except Exception as e:
            raise ProviderError(self.provider_type, str(e))

    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatChunk, None]:
        try:
            payload = self._build_chat_payload(request, stream=True)
            async with httpx.AsyncClient(timeout=120) as client:
                async with client.stream(
                    "POST",
                    self._build_chat_url(),
                    headers=self._get_headers(),
                    json=payload,
                ) as resp:
                    resp.raise_for_status()
                    async for chunk in self._parse_sse_stream(resp):
                        yield chunk
        except Exception as e:
            raise ProviderError(self.provider_type, str(e))

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        try:
            payload = self._build_embed_payload(request)
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    self._build_embed_url(),
                    headers=self._get_headers(),
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()

            return EmbeddingResponse(
                model=data.get("model", request.model),
                data=data.get("data", []),
                usage=data.get("usage", {}),
            )
        except Exception as e:
            raise ProviderError(self.provider_type, str(e))

    async def list_models(self) -> list[ModelInfo]:
        return self.DEFAULT_MODELS.copy()

    # ------------------------------------------------------------------
    # Shared SSE parser (also reusable by non-subclassing providers)
    # ------------------------------------------------------------------

    @staticmethod
    async def parse_sse_stream(
        response: httpx.Response,
    ) -> AsyncGenerator[ChatChunk, None]:
        """Parse an SSE stream from any httpx streaming response.

        This is a standalone utility so that providers like Wenxin that
        cannot inherit from this class can still reuse the SSE logic.
        """
        async for line in response.aiter_lines():
            if not line.startswith("data: "):
                continue
            data_str = line[6:]
            if data_str.strip() == "[DONE]":
                break
            data = json.loads(data_str)
            if data.get("choices"):
                choice = data["choices"][0]
                delta = choice.get("delta", {})
                yield ChatChunk(
                    id=data.get("id", ""),
                    model=data.get("model", ""),
                    content=delta.get("content", ""),
                    tool_calls=delta.get("tool_calls"),
                    finish_reason=choice.get("finish_reason"),
                )

    async def _parse_sse_stream(
        self, response: httpx.Response
    ) -> AsyncGenerator[ChatChunk, None]:
        """Instance-level convenience wrapper."""
        async for chunk in self.parse_sse_stream(response):
            yield chunk
