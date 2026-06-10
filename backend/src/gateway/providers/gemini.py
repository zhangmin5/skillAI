"""Google Gemini provider adapter."""

import json
import time
from typing import AsyncGenerator

import httpx

from src.gateway.providers.base import (
    BaseProvider, ChatChunk, ChatMessage, ChatRequest, ChatResponse,
    EmbeddingRequest, EmbeddingResponse, MessageRole, ModelInfo,
)
from src.utils.exceptions import ProviderError


class GeminiProvider(BaseProvider):
    """Provider adapter for Google Gemini API."""

    provider_type = "gemini"
    DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    DEFAULT_MODELS = [
        ModelInfo("gemini-2.0-flash", "Gemini 2.0 Flash", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 8192, 1048576, {"input_per_1m_tokens": 0.10, "output_per_1m_tokens": 0.40}),
        ModelInfo("gemini-2.0-flash-lite", "Gemini 2.0 Flash Lite", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 8192, 1048576, {"input_per_1m_tokens": 0.075, "output_per_1m_tokens": 0.30}),
        ModelInfo("gemini-1.5-pro", "Gemini 1.5 Pro", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 8192, 2097152, {"input_per_1m_tokens": 1.25, "output_per_1m_tokens": 5.00}),
    ]

    def __init__(self, api_key: str | None = None, base_url: str | None = None, config: dict | None = None):
        super().__init__(api_key, base_url or self.DEFAULT_BASE_URL, config)

    def _convert_messages(self, messages: list[ChatMessage]) -> tuple[str | None, list[dict]]:
        """Convert to Gemini format. Returns (system_instruction, contents)."""
        system_instruction = None
        contents = []
        for msg in messages:
            if msg.role == MessageRole.SYSTEM:
                system_instruction = msg.content
                continue
            role = "user" if msg.role in (MessageRole.USER, MessageRole.TOOL) else "model"
            contents.append({"role": role, "parts": [{"text": msg.content or ""}]})
        return system_instruction, contents

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            system_instruction, contents = self._convert_messages(request.messages)
            payload: dict = {"contents": contents, "generationConfig": {
                "temperature": request.temperature, "maxOutputTokens": request.max_tokens,
                "topP": request.top_p}}
            if system_instruction:
                payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

            url = f"{self.base_url}/models/{request.model}:generateContent?key={self.api_key}"
            async with httpx.AsyncClient(timeout=120) as c:
                resp = await c.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()

            candidates = data.get("candidates", [])
            content = ""
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                content = "".join(p.get("text", "") for p in parts)

            usage = data.get("usageMetadata", {})
            return ChatResponse(
                id=data.get("id", f"gemini-{int(time.time())}"),
                model=request.model,
                choices=[{"index": 0, "message": {"role": "assistant", "content": content},
                          "finish_reason": candidates[0].get("finishReason", "stop") if candidates else "stop"}],
                usage={"prompt_tokens": usage.get("promptTokenCount", 0),
                       "completion_tokens": usage.get("candidatesTokenCount", 0),
                       "total_tokens": usage.get("totalTokenCount", 0)},
            )
        except Exception as e:
            raise ProviderError("gemini", str(e))

    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatChunk, None]:
        try:
            system_instruction, contents = self._convert_messages(request.messages)
            payload: dict = {"contents": contents, "generationConfig": {
                "temperature": request.temperature, "maxOutputTokens": request.max_tokens}}
            if system_instruction:
                payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

            url = f"{self.base_url}/models/{request.model}:streamGenerateContent?alt=sse&key={self.api_key}"
            async with httpx.AsyncClient(timeout=120) as c:
                async with c.stream("POST", url, json=payload) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "): continue
                        data = json.loads(line[6:])
                        candidates = data.get("candidates", [])
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            text = "".join(p.get("text", "") for p in parts)
                            if text:
                                yield ChatChunk(content=text, model=request.model,
                                                finish_reason=candidates[0].get("finishReason"))
        except Exception as e:
            raise ProviderError("gemini", str(e))

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        texts = request.input if isinstance(request.input, list) else [request.input]
        url = f"{self.base_url}/models/{request.model}:embedContent?key={self.api_key}"
        results = []
        total_tokens = 0
        async with httpx.AsyncClient(timeout=60) as c:
            for text in texts:
                resp = await c.post(url, json={"model": f"models/{request.model}", "content": {"parts": [{"text": text}]}})
                resp.raise_for_status()
                d = resp.json()
                emb = d.get("embedding", {})
                results.append({"embedding": emb.get("values", []), "index": len(results)})
                total_tokens += len(text) // 4
        return EmbeddingResponse(model=request.model, data=results,
                                 usage={"prompt_tokens": total_tokens, "total_tokens": total_tokens})

    async def list_models(self) -> list[ModelInfo]:
        return self.DEFAULT_MODELS.copy()
