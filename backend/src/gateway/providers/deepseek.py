"""DeepSeek provider adapter — OpenAI-compatible API."""

from src.gateway.providers.base import ChatMessage, ChatRequest, ModelInfo
from src.gateway.providers.openai_compatible import OpenAICompatibleProvider


class DeepSeekProvider(OpenAICompatibleProvider):
    """Provider adapter for DeepSeek — uses OpenAI-compatible API."""

    provider_type = "deepseek"

    DEFAULT_BASE_URL = "https://api.deepseek.com/v1"

    DEFAULT_MODELS = [
        ModelInfo("deepseek-chat", "DeepSeek Chat", {"text": True, "code": True, "function_calling": True, "streaming": True}, 8192, 64000, {"input_per_1m_tokens": 0.27, "output_per_1m_tokens": 1.10}),
        ModelInfo("deepseek-reasoner", "DeepSeek Reasoner", {"text": True, "code": True, "reasoning": True, "streaming": True}, 8192, 64000, {"input_per_1m_tokens": 0.55, "output_per_1m_tokens": 2.19}),
    ]

    # DeepSeek includes the "name" field in messages
    def _convert_messages(self, messages: list[ChatMessage]) -> list[dict]:
        return [
            {
                "role": m.role.value,
                "content": m.content or "",
                **({"name": m.name} if m.name else {}),
                **({"tool_calls": m.tool_calls} if m.tool_calls else {}),
                **({"tool_call_id": m.tool_call_id} if m.tool_call_id else {}),
            }
            for m in messages
        ]

    # DeepSeek passes the "stop" parameter
    def _build_chat_payload(self, request: ChatRequest, *, stream: bool) -> dict:
        payload = super()._build_chat_payload(request, stream=stream)
        if request.stop:
            payload["stop"] = request.stop
        return payload
