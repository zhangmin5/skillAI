"""Anthropic Claude provider adapter."""

from typing import AsyncGenerator

from anthropic import AsyncAnthropic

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


class AnthropicProvider(BaseProvider):
    """Provider adapter for Anthropic Claude API."""

    provider_type = "anthropic"

    DEFAULT_MODELS = [
        ModelInfo("claude-sonnet-4-6", "Claude Sonnet 4", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 16384, 200000, {"input_per_1m_tokens": 3.0, "output_per_1m_tokens": 15.0}),
        ModelInfo("claude-opus-4-8", "Claude Opus 4", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 16384, 200000, {"input_per_1m_tokens": 15.0, "output_per_1m_tokens": 75.0}),
        ModelInfo("claude-haiku-4-5", "Claude Haiku 4.5", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 8192, 200000, {"input_per_1m_tokens": 0.80, "output_per_1m_tokens": 4.0}),
    ]

    def __init__(self, api_key: str | None = None, base_url: str | None = None, config: dict | None = None):
        super().__init__(api_key, base_url, config)
        self._client: AsyncAnthropic | None = None

    @property
    def client(self) -> AsyncAnthropic:
        if self._client is None:
            kwargs: dict = {"api_key": self.api_key or "dummy"}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            self._client = AsyncAnthropic(**kwargs)
        return self._client

    def _convert_messages(self, messages: list[ChatMessage]) -> tuple[str | None, list[dict]]:
        """Convert unified messages to Anthropic format. Returns (system_prompt, messages)."""
        system_prompt = None
        converted = []

        for msg in messages:
            if msg.role == MessageRole.SYSTEM:
                system_prompt = msg.content
                continue

            converted.append({
                "role": msg.role.value if msg.role in (MessageRole.USER, MessageRole.ASSISTANT) else "user",
                "content": msg.content or "",
            })

        return system_prompt, converted

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            system_prompt, messages = self._convert_messages(request.messages)

            kwargs: dict = {
                "model": request.model,
                "messages": messages,
                "max_tokens": request.max_tokens,
            }
            if system_prompt:
                kwargs["system"] = system_prompt
            if request.temperature is not None:
                kwargs["temperature"] = request.temperature
            if request.top_p is not None:
                kwargs["top_p"] = request.top_p
            if request.stop:
                kwargs["stop_sequences"] = request.stop

            if request.tools:
                kwargs["tools"] = [
                    {
                        "name": t["function"]["name"],
                        "description": t["function"].get("description", ""),
                        "input_schema": t["function"].get("parameters", {}),
                    }
                    for t in request.tools
                ]

            response = await self.client.messages.create(**kwargs)

            # Convert Anthropic response to OpenAI-compatible format
            content = ""
            tool_calls = []
            for block in response.content:
                if block.type == "text":
                    content += block.text
                elif block.type == "tool_use":
                    tool_calls.append({
                        "id": block.id,
                        "type": "function",
                        "function": {
                            "name": block.name,
                            "arguments": str(block.input),
                        },
                    })

            choice: dict = {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "finish_reason": response.stop_reason or "stop",
            }
            if tool_calls:
                choice["message"]["tool_calls"] = tool_calls

            return ChatResponse(
                id=response.id,
                model=response.model,
                choices=[choice],
                usage={
                    "prompt_tokens": response.usage.input_tokens,
                    "completion_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
                },
            )
        except Exception as e:
            raise ProviderError("anthropic", str(e))

    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatChunk, None]:
        try:
            system_prompt, messages = self._convert_messages(request.messages)

            kwargs: dict = {
                "model": request.model,
                "messages": messages,
                "max_tokens": request.max_tokens,
                "stream": True,
            }
            if system_prompt:
                kwargs["system"] = system_prompt
            if request.temperature is not None:
                kwargs["temperature"] = request.temperature

            async with self.client.messages.stream(**kwargs) as stream:
                async for text in stream.text_stream:
                    yield ChatChunk(
                        content=text,
                        model=request.model,
                    )
                # Final chunk with usage
                final = await stream.get_final_message()
                yield ChatChunk(
                    finish_reason=final.stop_reason or "stop",
                    model=final.model,
                    usage={
                        "prompt_tokens": final.usage.input_tokens,
                        "completion_tokens": final.usage.output_tokens,
                        "total_tokens": final.usage.input_tokens + final.usage.output_tokens,
                    },
                )
        except Exception as e:
            raise ProviderError("anthropic", str(e))

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        raise ProviderError("anthropic", "Anthropic does not provide an embedding API")

    async def list_models(self) -> list[ModelInfo]:
        return self.DEFAULT_MODELS.copy()
