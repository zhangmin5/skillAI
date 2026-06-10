"""Token usage and cost tracker."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import AsyncGenerator
from uuid import UUID

from src.gateway.providers.base import ChatChunk, ChatRequest, ChatResponse, EmbeddingResponse
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class UsageRecord:
    """A single usage record for tracking."""

    tenant_id: UUID
    model: str
    provider: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost: float = 0.0
    request_id: str = ""
    target_type: str = ""  # workflow/agent/skill
    target_id: UUID | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class TokenTracker:
    """Tracks token usage and calculates costs.

    In production, this would write to a time-series DB or metrics system.
    For now, it accumulates in memory and logs.
    """

    def __init__(self, buffer_size_limit: int = 1000):
        # In production, replace with Redis counters or TimescaleDB
        self._usage_buffer: list[UsageRecord] = []
        self._pricing: dict[str, dict] = {}  # model_id → pricing info
        self._buffer_size_limit = buffer_size_limit

    def set_pricing(self, model_id: str, pricing: dict) -> None:
        """Set pricing for a model.

        pricing: {"input_per_1k_tokens": float, "output_per_1k_tokens": float, "currency": "USD"}
        """
        self._pricing[model_id] = pricing

    def calculate_cost(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        """Calculate cost in USD for a request."""
        pricing = self._pricing.get(model, {})
        input_rate = pricing.get("input_per_1k_tokens", 0) / 1000
        output_rate = pricing.get("output_per_1k_tokens", 0) / 1000
        # Some providers use per-million pricing
        if pricing.get("input_per_1m_tokens"):
            input_rate = pricing["input_per_1m_tokens"] / 1_000_000
        if pricing.get("output_per_1m_tokens"):
            output_rate = pricing["output_per_1m_tokens"] / 1_000_000
        return prompt_tokens * input_rate + completion_tokens * output_rate

    def track_chat_usage(
        self,
        tenant_id: UUID,
        response: ChatResponse,
        provider_type: str,
        target_type: str = "",
        target_id: UUID | None = None,
    ) -> UsageRecord:
        """Track usage from a chat response."""
        usage = response.usage or {}
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens)

        cost = self.calculate_cost(response.model, prompt_tokens, completion_tokens)

        record = UsageRecord(
            tenant_id=tenant_id,
            model=response.model,
            provider=provider_type,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost=cost,
            request_id=response.id,
            target_type=target_type,
            target_id=target_id,
        )

        self._usage_buffer.append(record)
        self._check_buffer()
        logger.info(
            "token_usage_tracked",
            model=response.model,
            provider=provider_type,
            total_tokens=total_tokens,
            cost_usd=round(cost, 6),
        )
        return record

    def track_streaming_usage(
        self,
        tenant_id: UUID,
        model: str,
        chunks: list[ChatChunk],
        provider_type: str,
        target_type: str = "",
        target_id: UUID | None = None,
    ) -> UsageRecord | None:
        """Track usage from a streaming response (collected chunks)."""
        # Find the final chunk with usage data
        usage_data = None
        request_id = ""
        for chunk in reversed(chunks):
            if chunk.usage:
                usage_data = chunk.usage
            if chunk.id:
                request_id = chunk.id
            if usage_data:
                break

        if not usage_data:
            # Estimate from content length (rough approximation)
            total_content = sum(len(c.content) for c in chunks)
            estimated_tokens = total_content // 4  # ~4 chars per token
            usage_data = {"prompt_tokens": 0, "completion_tokens": estimated_tokens, "total_tokens": estimated_tokens}

        prompt_tokens = usage_data.get("prompt_tokens", 0)
        completion_tokens = usage_data.get("completion_tokens", 0)
        total_tokens = usage_data.get("total_tokens", prompt_tokens + completion_tokens)
        cost = self.calculate_cost(model, prompt_tokens, completion_tokens)

        record = UsageRecord(
            tenant_id=tenant_id,
            model=model,
            provider=provider_type,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost=cost,
            request_id=request_id,
            target_type=target_type,
            target_id=target_id,
        )

        self._usage_buffer.append(record)
        self._check_buffer()
        logger.info(
            "streaming_usage_tracked",
            model=model,
            provider=provider_type,
            total_tokens=total_tokens,
            cost_usd=round(cost, 6),
        )
        return record

    def get_tenant_usage(self, tenant_id: UUID, since: datetime | None = None) -> dict:
        """Get aggregated usage for a tenant."""
        records = self._usage_buffer
        if since:
            records = [r for r in records if r.timestamp >= since]
        records = [r for r in records if r.tenant_id == tenant_id]

        return {
            "total_calls": len(records),
            "total_tokens": sum(r.total_tokens for r in records),
            "total_cost": round(sum(r.cost for r in records), 4),
            "by_model": self._aggregate_by(records, "model"),
            "by_provider": self._aggregate_by(records, "provider"),
        }

    def _aggregate_by(self, records: list[UsageRecord], key: str) -> dict:
        """Aggregate usage records by a field."""
        result: dict[str, dict] = {}
        for r in records:
            k = getattr(r, key, "unknown")
            if k not in result:
                result[k] = {"calls": 0, "tokens": 0, "cost": 0.0}
            result[k]["calls"] += 1
            result[k]["tokens"] += r.total_tokens
            result[k]["cost"] += r.cost
        return result

    def _check_buffer(self) -> None:
        """Check buffer size and trigger flush if limit is exceeded."""
        if len(self._usage_buffer) >= self._buffer_size_limit:
            self.flush()

    def flush(self) -> list[UsageRecord]:
        """Flush the buffer: remove oldest records beyond the limit.

        Returns the flushed records. In production, this would persist to a database.
        """
        if len(self._usage_buffer) <= self._buffer_size_limit:
            return []
        overflow = len(self._usage_buffer) - self._buffer_size_limit
        flushed = self._usage_buffer[:overflow]
        self._usage_buffer = self._usage_buffer[overflow:]
        logger.info(
            "tracker_buffer_flushed",
            flushed_count=len(flushed),
            remaining=len(self._usage_buffer),
        )
        return flushed
