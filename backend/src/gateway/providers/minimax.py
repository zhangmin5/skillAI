"""MiniMax provider adapter — OpenAI-compatible API."""

from src.gateway.providers.base import ChatMessage, EmbeddingRequest, ModelInfo
from src.gateway.providers.openai_compatible import OpenAICompatibleProvider


class MiniMaxProvider(OpenAICompatibleProvider):
    """Provider adapter for MiniMax via OpenAI-compatible endpoint."""

    provider_type = "minimax"
    DEFAULT_BASE_URL = "https://api.minimax.chat/v1"

    DEFAULT_MODELS = [
        ModelInfo("MiniMax-Text-01", "MiniMax Text 01", {"text": True, "code": True, "function_calling": True, "streaming": True}, 8192, 1048576, {"input_per_1m_tokens": 1.0, "output_per_1m_tokens": 2.0}),
        ModelInfo("abab6.5s-chat", "ABAB 6.5s Chat", {"text": True, "code": True, "function_calling": True, "streaming": True}, 4096, 24576, {"input_per_1k_tokens": 0.001, "output_per_1k_tokens": 0.002}),
        ModelInfo("embo-01", "Embo 01", {"embedding": True}, 8192, 8192, {"input_per_1k_tokens": 0.0005}),
    ]

    def __init__(self, api_key: str | None = None, base_url: str | None = None, config: dict | None = None):
        super().__init__(api_key, base_url, config)
        self.group_id = (config or {}).get("group_id", "")

    # MiniMax omits the "name" field from messages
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

    # MiniMax uses a different chat endpoint path with optional GroupId
    def _build_chat_url(self) -> str:
        url = f"{self.base_url}/text/chatcompletion_v2"
        if self.group_id:
            url += f"?GroupId={self.group_id}"
        return url

    # MiniMax adds "type" field to embed payload
    def _build_embed_payload(self, request: EmbeddingRequest) -> dict:
        payload = super()._build_embed_payload(request)
        texts = request.input if isinstance(request.input, list) else [request.input]
        payload["type"] = "db" if len(texts) > 1 else "query"
        return payload
