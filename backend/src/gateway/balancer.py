"""Load balancer with failover support for model providers."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import AsyncGenerator

from src.gateway.providers.base import BaseProvider, ChatChunk, ChatRequest, ChatResponse, ModelInfo
from src.utils.exceptions import ProviderError
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ProviderHealth:
    """Track health state for a provider."""

    provider: BaseProvider
    healthy: bool = True
    consecutive_failures: int = 0
    last_failure_time: float = 0
    avg_latency_ms: float = 0
    total_calls: int = 0
    total_failures: int = 0


class LoadBalancer:
    """Load balancer with circuit-breaker style failover.

    Routes requests across multiple providers for the same model type.
    Falls back to alternate providers on failure.
    """

    FAILURE_THRESHOLD = 3       # Consecutive failures before marking unhealthy
    RECOVERY_TIMEOUT = 60       # Seconds before retrying an unhealthy provider
    MAX_LATENCY_MS = 30000      # Timeout for a single request

    def __init__(self):
        # model_group → list of ProviderHealth
        self._providers: dict[str, list[ProviderHealth]] = {}

    def register(self, model_group: str, provider: BaseProvider) -> None:
        """Register a provider for a model group (e.g. 'gpt4-class', 'embedding')."""
        if model_group not in self._providers:
            self._providers[model_group] = []
        self._providers[model_group].append(ProviderHealth(provider=provider))

    async def call(self, model_group: str, request: ChatRequest) -> ChatResponse:
        """Execute a chat request with failover."""
        providers = self._providers.get(model_group)
        if not providers:
            raise ProviderError("balancer", f"No providers for model group: {model_group}")

        # Sort: healthy first, then by latency
        candidates = sorted(
            [p for p in providers if self._is_available(p)],
            key=lambda p: p.avg_latency_ms,
        )

        if not candidates:
            # All unhealthy — try the least-recently-failed one
            candidates = sorted(providers, key=lambda p: p.last_failure_time)

        last_error = None
        for health in candidates:
            start = time.monotonic()
            try:
                response = await asyncio.wait_for(
                    health.provider.chat(request),
                    timeout=self.MAX_LATENCY_MS / 1000,
                )
                latency = (time.monotonic() - start) * 1000
                self._record_success(health, latency)
                return response
            except Exception as e:
                latency = (time.monotonic() - start) * 1000
                self._record_failure(health)
                last_error = e
                logger.warning(
                    "provider_failover",
                    provider=health.provider.provider_type,
                    error=str(e),
                    latency_ms=latency,
                )
                continue

        raise ProviderError("balancer", f"All providers failed. Last error: {last_error}")

    def _is_available(self, health: ProviderHealth) -> bool:
        """Check if a provider is available (healthy or recovered)."""
        if health.healthy:
            return True
        if time.time() - health.last_failure_time > self.RECOVERY_TIMEOUT:
            return True  # Give it another chance
        return False

    def _record_success(self, health: ProviderHealth, latency_ms: float) -> None:
        """Record a successful call."""
        health.consecutive_failures = 0
        health.healthy = True
        health.total_calls += 1
        # Exponential moving average for latency
        alpha = 0.3
        health.avg_latency_ms = alpha * latency_ms + (1 - alpha) * health.avg_latency_ms

    def _record_failure(self, health: ProviderHealth) -> None:
        """Record a failed call."""
        health.consecutive_failures += 1
        health.total_calls += 1
        health.total_failures += 1
        health.last_failure_time = time.time()
        if health.consecutive_failures >= self.FAILURE_THRESHOLD:
            health.healthy = False
            logger.warning(
                "provider_marked_unhealthy",
                provider=health.provider.provider_type,
                consecutive_failures=health.consecutive_failures,
            )
