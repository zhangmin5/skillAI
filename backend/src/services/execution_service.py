"""Execution service — track and query execution history."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.execution import Execution, ExecutionLog, MetricsHourly
from src.schemas.common import PaginatedResponse
from src.utils.exceptions import NotFoundError


class ExecutionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_executions(
        self,
        tenant_id: UUID,
        page: int = 1,
        page_size: int = 20,
        target_type: str | None = None,
        status: str | None = None,
    ) -> PaginatedResponse:
        query = select(Execution).where(Execution.tenant_id == tenant_id)
        count_q = select(func.count()).select_from(Execution).where(Execution.tenant_id == tenant_id)

        if target_type:
            query = query.where(Execution.target_type == target_type)
            count_q = count_q.where(Execution.target_type == target_type)
        if status:
            query = query.where(Execution.status == status)
            count_q = count_q.where(Execution.status == status)

        total = (await self.db.execute(count_q)).scalar() or 0
        executions = (await self.db.execute(
            query.order_by(Execution.started_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )).scalars().all()

        return PaginatedResponse.create(
            items=executions, total=total, page=page, page_size=page_size,
        )

    async def get_execution(self, execution_id: UUID, tenant_id: UUID) -> Execution:
        result = await self.db.execute(
            select(Execution).where(Execution.id == execution_id, Execution.tenant_id == tenant_id)
        )
        execution = result.scalar_one_or_none()
        if not execution:
            raise NotFoundError("Execution", str(execution_id))
        return execution

    async def get_logs(self, execution_id: UUID, tenant_id: UUID) -> list[ExecutionLog]:
        # Verify tenant ownership
        await self.get_execution(execution_id, tenant_id)
        result = await self.db.execute(
            select(ExecutionLog).where(ExecutionLog.execution_id == execution_id).order_by(ExecutionLog.timestamp)
        )
        return result.scalars().all()

    async def get_dashboard_stats(self, tenant_id: UUID) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        # Total stats
        total_calls = (await self.db.execute(
            select(func.count()).select_from(Execution).where(Execution.tenant_id == tenant_id)
        )).scalar() or 0

        total_tokens = (await self.db.execute(
            select(func.coalesce(func.sum(Execution.tokens_used), 0)).where(Execution.tenant_id == tenant_id)
        )).scalar() or 0

        total_cost = (await self.db.execute(
            select(func.coalesce(func.sum(Execution.cost), 0.0)).where(Execution.tenant_id == tenant_id)
        )).scalar() or 0.0

        success_count = (await self.db.execute(
            select(func.count()).select_from(Execution)
            .where(Execution.tenant_id == tenant_id, Execution.status == "success")
        )).scalar() or 0

        success_rate = (success_count / total_calls * 100) if total_calls > 0 else 0.0

        # Today
        calls_today = (await self.db.execute(
            select(func.count()).select_from(Execution)
            .where(Execution.tenant_id == tenant_id, Execution.started_at >= today_start)
        )).scalar() or 0

        tokens_today = (await self.db.execute(
            select(func.coalesce(func.sum(Execution.tokens_used), 0))
            .where(Execution.tenant_id == tenant_id, Execution.started_at >= today_start)
        )).scalar() or 0

        cost_today = (await self.db.execute(
            select(func.coalesce(func.sum(Execution.cost), 0.0))
            .where(Execution.tenant_id == tenant_id, Execution.started_at >= today_start)
        )).scalar() or 0.0

        return {
            "total_calls": total_calls, "total_tokens": total_tokens,
            "total_cost": round(total_cost, 4), "success_rate": round(success_rate, 2),
            "calls_today": calls_today, "tokens_today": tokens_today,
            "cost_today": round(cost_today, 4),
        }

    async def get_metrics(
        self,
        tenant_id: UUID,
        target_type: str | None = None,
        target_id: UUID | None = None,
        days: int = 7,
    ) -> list[dict]:
        since = datetime.now(timezone.utc) - timedelta(days=days)
        query = select(MetricsHourly).where(
            MetricsHourly.tenant_id == tenant_id, MetricsHourly.hour >= since,
        )
        if target_type:
            query = query.where(MetricsHourly.target_type == target_type)
        if target_id:
            query = query.where(MetricsHourly.target_id == target_id)

        metrics = (await self.db.execute(query.order_by(MetricsHourly.hour))).scalars().all()
        return [
            {"hour": str(m.hour), "target_type": m.target_type,
             "call_count": m.call_count, "success_count": m.success_count,
             "total_tokens": m.total_tokens, "total_cost": m.total_cost}
            for m in metrics
        ]
