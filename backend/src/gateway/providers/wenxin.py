"""Baidu Wenxin (文心一言) provider adapter — OpenAI-compatible endpoint.

Wenxin has a slightly simpler message format and may need access_token
management in the future, so it stays independent but reuses the shared
SSE parsing logic from OpenAICompatibleProvider.
"""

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
from src.gateway.providers.openai_compatible import OpenAICompatibleProvider
from src.utils.exceptions import ProviderError


class WenxinProvider(BaseProvider):
    """Provider adapter for Baidu Wenxin (文心一言) via OpenAI-compatible endpoint."""

    provider_type = "wenxin"
    DEFAULT_BASE_URL = "https://qianfan.baidubce.com/v2"

    DEFAULT_MODELS = [
        ModelInfo("ernie-4.0-8k", "ERNIE 4.0 8K", {"text": True, "code": True, "function_calling": True, "streaming": True}, 4096, 8192, {"input_per_1k_tokens": 0.03, "output_per_1k_tokens": 0.09}),
        ModelInfo("ernie-3.5-8k", "ERNIE 3.5 8K", {"text": True, "code": True, "function_calling": True, "streaming": True}, 4096, 8192, {"input_per_1k_tokens": 0.0012, "output_per_1k_tokens": 0.0012}),
        ModelInfo("ernie-speed-8k", "ERNIE Speed 8K", {"text": True, "code": True, "function_calling": True, "streaming": True}, 4096, 8192, {"input_per_1k_tokens": 0.0, "output_per_1k_tokens": 0.0}),
    ]

    def __init__(self, api_key: str | None = None, base_url: str | None = None, config: dict | None = None):
        super().__init__(api_key, base_url or self.DEFAULT_BASE_URL, config)

    # Wenxin only sends role + content (no tool_calls / tool_call_id / name)
    def _convert_messages(self, messages: list[ChatMessage]) -> list[dict]:
        return [{"role": m.role.value, "content": m.content or ""} for m in messages]

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            payload = {"model": request.model, "messages": self._convert_messages(request.messages),
                       "temperature": request.temperature, "max_tokens": request.max_tokens, "stream": False}
            if request.tools:
                payload["tools"] = request.tools
            async with httpx.AsyncClient(timeout=120) as c:
                resp = await c.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=payload)
                resp.raise_for_status()
                data = resp.json()
            return ChatResponse(id=data.get("id", ""), model=data.get("model", request.model),
                                choices=data.get("choices", []), usage=data.get("usage", {}))
        except Exception as e:
            raise ProviderError("wenxin", str(e))

    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatChunk, None]:
        try:
            payload = {"model": request.model, "messages": self._convert_messages(request.messages),
                       "temperature": request.temperature, "max_tokens": request.max_tokens, "stream": True}
            async with httpx.AsyncClient(timeout=120) as c:
                async with c.stream("POST", f"{self.base_url}/chat/completions", headers=self._headers(), json=payload) as resp:
                    resp.raise_for_status()
                    async for chunk in OpenAICompatibleProvider.parse_sse_stream(resp):
                        yield chunk
        except Exception as e:
            raise ProviderError("wenxin", str(e))

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        texts = request.input if isinstance(request.input, list) else [request.input]
        async with httpx.AsyncClient(timeout=60) as c:
            resp = await c.post(f"{self.base_url}/embeddings", headers=self._headers(),
                                json={"model": request.model, "input": texts})
            resp.raise_for_status()
            data = resp.json()
        return EmbeddingResponse(model=data.get("model", request.model), data=data.get("data", []),
                                 usage=data.get("usage", {}))

    async def list_models(self) -> list[ModelInfo]:
        return self.DEFAULT_MODELS.copy()
