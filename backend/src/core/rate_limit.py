"""Rate limiting middleware using Redis."""

import time
from typing import Annotated

from fastapi import Depends, Request
from redis import asyncio as aioredis

from src.config import get_settings
from src.utils.exceptions import RateLimitError

settings = get_settings()


class RateLimiter:
    """Token bucket rate limiter using Redis."""

    def __init__(self, redis: aioredis.Redis, key_prefix: str = "ratelimit"):
        self.redis = redis
        self.key_prefix = key_prefix

    async def is_rate_limited(self, identifier: str, limit: int, window_seconds: int = 60) -> bool:
        """Check if the identifier has exceeded the rate limit.

        Uses a sliding window counter in Redis.
        Returns True if rate limited (should reject), False if allowed.
        """
        key = f"{self.key_prefix}:{identifier}"
        now = time.time()
        window_start = now - window_seconds

        pipe = self.redis.pipeline()
        # Remove old entries outside the window
        pipe.zremrangebyscore(key, 0, window_start)
        # Count current entries
        pipe.zcard(key)
        # Add current request
        pipe.zadd(key, {str(now): now})
        # Set expiry on the key
        pipe.expire(key, window_seconds + 1)

        results = await pipe.execute()
        current_count = results[1]

        if current_count >= limit:
            return True
        return False


async def get_rate_limiter(request: Request) -> RateLimiter:
    """FastAPI dependency to get a RateLimiter instance."""
    redis: aioredis.Redis = request.app.state.redis
    return RateLimiter(redis)


async def check_rate_limit(
    request: Request,
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> None:
    """Check rate limit based on client IP or API key."""
    # Use API key or IP as identifier
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer sk-"):
        identifier = auth_header[7:15]  # Use API key prefix
    else:
        identifier = request.client.host if request.client else "unknown"

    if await limiter.is_rate_limited(identifier, limit=settings.rate_limit_per_minute):
        raise RateLimitError()
