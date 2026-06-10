"""Tongyi Qianwen (通义千问) provider adapter — OpenAI-compatible."""

from src.gateway.providers.base import ModelInfo
from src.gateway.providers.openai_compatible import OpenAICompatibleProvider


class TongyiProvider(OpenAICompatibleProvider):
    """Provider adapter for Tongyi Qianwen (通义千问) using OpenAI-compatible API."""

    provider_type = "tongyi"

    DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    DEFAULT_MODELS = [
        ModelInfo("qwen-turbo", "Qwen Turbo", {"text": True, "code": True, "function_calling": True, "streaming": True}, 8192, 131072, {"input_per_1k_tokens": 0.0003, "output_per_1k_tokens": 0.0006}),
        ModelInfo("qwen-plus", "Qwen Plus", {"text": True, "code": True, "function_calling": True, "streaming": True}, 8192, 131072, {"input_per_1k_tokens": 0.0008, "output_per_1k_tokens": 0.002}),
        ModelInfo("qwen-max", "Qwen Max", {"text": True, "code": True, "function_calling": True, "streaming": True}, 8192, 32768, {"input_per_1k_tokens": 0.02, "output_per_1k_tokens": 0.06}),
        ModelInfo("qwen-vl-plus", "Qwen VL Plus", {"text": True, "code": True, "vision": True, "function_calling": True, "streaming": True}, 8192, 32768, {"input_per_1k_tokens": 0.0008, "output_per_1k_tokens": 0.002}),
        ModelInfo("text-embedding-v3", "Text Embedding V3", {"embedding": True}, 8192, 8192, {"input_per_1k_tokens": 0.0007}),
    ]
