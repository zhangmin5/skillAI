"""Cost calculation service — compute execution cost based on model pricing."""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Pricing per 1M tokens (USD).
# Reference: https://openai.com/pricing, https://www.anthropic.com/pricing, etc.
# Update these as providers change their pricing.
PRICING_TABLE: dict[str, dict[str, float]] = {
    # ── OpenAI ──────────────────────────────────────────────────
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4-turbo": {"input": 10.00, "output": 30.00},
    "gpt-4": {"input": 30.00, "output": 60.00},
    "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
    "o1": {"input": 15.00, "output": 60.00},
    "o1-mini": {"input": 3.00, "output": 12.00},
    # ── Anthropic ───────────────────────────────────────────────
    "claude-opus-4-8": {"input": 15.00, "output": 75.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5-20251001": {"input": 0.80, "output": 4.00},
    # ── DeepSeek ────────────────────────────────────────────────
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek-reasoner": {"input": 0.55, "output": 2.19},
    # ── 通义千问 (Tongyi/Qwen) ─────────────────────────────────
    "qwen-max": {"input": 1.60, "output": 6.40},
    "qwen-plus": {"input": 0.40, "output": 1.20},
    "qwen-turbo": {"input": 0.10, "output": 0.30},
    # ── 智谱 (Zhipu/GLM) ───────────────────────────────────────
    "glm-4": {"input": 1.80, "output": 1.80},
    "glm-4-flash": {"input": 0.10, "output": 0.10},
    # ── 百度文心 (Wenxin) ───────────────────────────────────────
    "ernie-4.0": {"input": 1.80, "output": 1.80},
    "ernie-3.5": {"input": 0.12, "output": 0.12},
    # ── MiniMax ─────────────────────────────────────────────────
    "abab6.5-chat": {"input": 0.40, "output": 0.40},
    # ── Google Gemini ───────────────────────────────────────────
    "gemini-2.0-flash": {"input": 0.10, "output": 0.40},
    "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
}

# Fallback pricing for unknown models
_DEFAULT_PRICING: dict[str, float] = {"input": 1.00, "output": 3.00}


@dataclass
class TokenUsage:
    """Token usage breakdown."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class CostCalculator:
    """Calculate execution cost based on model pricing and token usage."""

    @staticmethod
    def get_pricing(model_id: str) -> dict[str, float]:
        """Look up pricing for a model, with fuzzy matching fallback."""
        # Exact match
        if model_id in PRICING_TABLE:
            return PRICING_TABLE[model_id]

        # Try prefix match (e.g. "gpt-4o-2024-05-13" → "gpt-4o")
        # Sort by key length descending to ensure longest prefix wins
        model_lower = model_id.lower()
        for key, pricing in sorted(PRICING_TABLE.items(), key=lambda x: len(x[0]), reverse=True):
            if model_lower.startswith(key):
                return pricing

        # Unknown model → use default
        logger.warning("unknown_model_pricing", model_id=model_id, fallback="default")
        return _DEFAULT_PRICING

    @classmethod
    def calculate(
        cls,
        model_id: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
    ) -> float:
        """Calculate cost in USD for a single request.

        Args:
            model_id: The model identifier (e.g. "gpt-4o").
            prompt_tokens: Number of input/prompt tokens.
            completion_tokens: Number of output/completion tokens.

        Returns:
            Cost in USD, rounded to 6 decimal places.
        """
        pricing = cls.get_pricing(model_id)
        input_cost = (prompt_tokens / 1_000_000) * pricing["input"]
        output_cost = (completion_tokens / 1_000_000) * pricing["output"]
        return round(input_cost + output_cost, 6)

    @classmethod
    def calculate_from_usage(cls, model_id: str, usage: dict) -> float:
        """Calculate cost from a usage dict (as returned by providers).

        Expected keys: prompt_tokens, completion_tokens (or input_tokens, output_tokens).
        """
        prompt = usage.get("prompt_tokens") or usage.get("input_tokens", 0)
        completion = usage.get("completion_tokens") or usage.get("output_tokens", 0)
        return cls.calculate(model_id, prompt, completion)
