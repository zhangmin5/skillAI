"""Tests for src.engine.cost_calculator — Token fee calculation."""

from unittest.mock import patch

import pytest

from src.engine.cost_calculator import CostCalculator, PRICING_TABLE, TokenUsage


# ── tests ─────────────────────────────────────────────────────


def test_known_model_pricing():
    """Exact-match models should use the pricing table values."""
    cost = CostCalculator.calculate("gpt-4o", prompt_tokens=1_000_000, completion_tokens=1_000_000)
    # input: 2.50, output: 10.00 → total 12.50
    assert cost == 12.50


def test_claude_model_pricing():
    cost = CostCalculator.calculate(
        "claude-sonnet-4-6", prompt_tokens=500_000, completion_tokens=500_000
    )
    # input: 3.00/1M * 0.5 = 1.50, output: 15.00/1M * 0.5 = 7.50 → total 9.0
    assert cost == 9.0


def test_unknown_model_uses_default():
    """Unknown models fall back to default pricing (input 1.00, output 3.00)."""
    # Patch logger.warning because cost_calculator uses structlog-style kwargs
    # with a plain stdlib logger in this test context.
    with patch("src.engine.cost_calculator.logger"):
        cost = CostCalculator.calculate(
            "totally-unknown-model-xyz", prompt_tokens=1_000_000, completion_tokens=1_000_000
        )
    assert cost == 4.00  # 1.00 + 3.00


def test_prefix_match_fallback():
    """A model ID like 'gpt-4o-2024-05-13' should match 'gpt-4o'."""
    cost = CostCalculator.calculate("gpt-4o-2024-05-13", prompt_tokens=1_000_000, completion_tokens=0)
    assert cost == 2.50


def test_zero_tokens():
    """Zero tokens should produce zero cost."""
    cost = CostCalculator.calculate("gpt-4o", prompt_tokens=0, completion_tokens=0)
    assert cost == 0.0


def test_calculate_from_usage_dict():
    """calculate_from_usage with a standard usage dict."""
    usage = {"prompt_tokens": 1_000_000, "completion_tokens": 500_000}
    cost = CostCalculator.calculate_from_usage("gpt-4o", usage)
    # input: 2.50, output: 10.00 * 0.5 = 5.00 → 7.50
    assert cost == 7.50


def test_calculate_from_usage_alternate_keys():
    """calculate_from_usage should accept input_tokens / output_tokens keys."""
    usage = {"input_tokens": 1_000_000, "output_tokens": 500_000}
    cost = CostCalculator.calculate_from_usage("gpt-4o", usage)
    assert cost == 7.50


def test_calculate_rounding():
    """Result is rounded to 6 decimal places."""
    cost = CostCalculator.calculate("gpt-4o", prompt_tokens=1, completion_tokens=1)
    # Verify it returns a float rounded to 6 decimal places.
    # The exact value depends on float arithmetic; just check it's small and positive.
    assert isinstance(cost, float)
    assert cost > 0
    # 6 decimal places means the string repr should have at most 6 digits after decimal
    assert round(cost, 6) == cost
