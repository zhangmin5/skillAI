"""Quota checking middleware — enforces tenant API call and token limits."""

from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.execution import Execution
from src.models.tenant import Tenant
from src.utils.exceptions import QuotaExceededError
from src.utils.logger import get_logger

logger = get_logger(__name__)


async def check_tenant_quota(tenant: Tenant, db: AsyncSession) -> None:
    """Check if a tenant has exceeded their monthly quota.

    Raises QuotaExceededError if either call or token limit is exceeded.
    """
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # Count monthly calls
    monthly_calls = (await db.execute(
        select(func.count()).select_from(Execution)
        .where(Execution.tenant_id == tenant.id, Execution.started_at >= month_start)
    )).scalar() or 0

    if monthly_calls >= tenant.quota:
        raise QuotaExceededError(f"Monthly API call limit reached ({tenant.quota})")

    # Count monthly tokens
    monthly_tokens = (await db.execute(
        select(func.coalesce(func.sum(Execution.tokens_used), 0))
        .where(Execution.tenant_id == tenant.id, Execution.started_at >= month_start)
    )).scalar() or 0

    if monthly_tokens >= tenant.tokens_quota:
        raise QuotaExceededError(f"Monthly token limit reached ({tenant.tokens_quota})")

    logger.debug(
        "quota_check_passed",
        tenant_id=str(tenant.id),
        calls_used=monthly_calls,
        calls_limit=tenant.quota,
        tokens_used=monthly_tokens,
        tokens_limit=tenant.tokens_quota,
    )
