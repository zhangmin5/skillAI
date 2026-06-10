"""Zhipu GLM (智谱) provider adapter — OpenAI-compatible API."""

from src.gateway.providers.base import ChatMessage, ModelInfo
from src.gateway.providers.openai_compatible import OpenAICompatibleProvider


class ZhipuProvider(OpenAICompatibleProvider):
    """Provider adapter for Zhipu GLM via OpenAI-compatible endpoint."""

    provider_type = "zhipu"
    DEFAULT_BASE_URL = "https://open.bigmodel.cn/api/paas/v4"

    DEFAULT_MODELS = [
        ModelInfo("glm-4-plus", "GLM-4 Plus", {"text": True, "code": True, "function_calling": True, "streaming": True}, 4096, 128000, {"input_per_1m_tokens": 50.0, "output_per_1m_tokens": 50.0}),
        ModelInfo("glm-4-flash", "GLM-4 Flash", {"text": True, "code": True, "function_calling": True, "streaming": True}, 4096, 128000, {"input_per_1m_tokens": 0.0, "output_per_1m_tokens": 0.0}),
        ModelInfo("glm-4-long", "GLM-4 Long", {"text": True, "code": True, "function_calling": True, "streaming": True}, 4096, 1048576, {"input_per_1m_tokens": 1.0, "output_per_1m_tokens": 1.0}),
        ModelInfo("embedding-3", "Embedding 3", {"embedding": True}, 8192, 8192, {"input_per_1m_tokens": 0.5}),
    ]

    # Zhipu omits the "name" field from messages
    def _convert_messages(self, messages: list[ChatMessage]) -> list[dict]:
        return [
            {
                "role": m.role.value,
                "content": m.content or "",
                **({"tool_calls": m.tool_calls} if m.tool_calls else {}),
                **({"tool_call_id": m.tool_call_id} if m.tool_call_id else {}),
            }
            for m in messages
        ]
