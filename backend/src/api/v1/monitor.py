"""Monitoring API routes."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import get_current_user
from src.database import get_db
from src.models.execution import Execution, ExecutionLog, MetricsHourly
from src.models.skill import Skill
from src.models.workflow import Workflow
from src.models.agent import Agent
from src.models.tenant import User
from src.schemas.common import ApiResponse, PaginatedResponse
from src.schemas.execution import (
    DashboardResponse,
    ExecutionLogResponse,
    ExecutionResponse,
    MetricsQuery,
    MetricsResponse,
)

router = APIRouter(tags=["Monitoring"])


@router.get("/dashboard", response_model=ApiResponse[DashboardResponse])
async def get_dashboard(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get dashboard overview data for the current tenant.

    Optimised: 10 independent queries → 3 aggregate queries.
    """
    tid = user.tenant_id
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # ── Single query: total stats + today stats ────────────────
    stats_row = (await db.execute(
        select(
            func.count().filter(Execution.tenant_id == tid).label("total_calls"),
            func.coalesce(func.sum(Execution.tokens_used).filter(Execution.tenant_id == tid), 0).label("total_tokens"),
            func.coalesce(func.sum(Execution.cost).filter(Execution.tenant_id == tid), 0.0).label("total_cost"),
            func.count().filter(
                Execution.tenant_id == tid, Execution.status == "success"
            ).label("success_count"),
            func.count().filter(
                Execution.tenant_id == tid, Execution.started_at >= today_start
            ).label("calls_today"),
            func.coalesce(func.sum(Execution.tokens_used).filter(
                Execution.tenant_id == tid, Execution.started_at >= today_start
            ), 0).label("tokens_today"),
            func.coalesce(func.sum(Execution.cost).filter(
                Execution.tenant_id == tid, Execution.started_at >= today_start
            ), 0.0).label("cost_today"),
        )
    )).one()

    total_calls = stats_row.total_calls or 0
    success_rate = (stats_row.success_count / total_calls * 100) if total_calls > 0 else 0.0

    # ── Subquery for active resources (3 independent tables, 1 round-trip) ──
    # Using scalar subqueries avoids 3 separate db.execute() calls
    skills_sq = select(func.count()).select_from(Skill).where(
        Skill.tenant_id == tid, Skill.status == "published"
    ).scalar_subquery()
    workflows_sq = select(func.count()).select_from(Workflow).where(
        Workflow.tenant_id == tid, Workflow.status == "published"
    ).scalar_subquery()
    agents_sq = select(func.count()).select_from(Agent).where(
        Agent.tenant_id == tid, Agent.status == "published"
    ).scalar_subquery()

    res_row = (await db.execute(
        select(skills_sq.label("active_skills"), workflows_sq.label("active_workflows"), agents_sq.label("active_agents"))
    )).one()

    active_skills = res_row.active_skills or 0
    active_workflows = res_row.active_workflows or 0
    active_agents = res_row.active_agents or 0

    return ApiResponse(data=DashboardResponse(
        total_calls=total_calls,
        total_tokens=stats_row.total_tokens or 0,
        total_cost=round(stats_row.total_cost or 0.0, 4),
        success_rate=round(success_rate, 2),
        avg_latency_ms=0,  # Computed from metrics
        calls_today=stats_row.calls_today or 0,
        tokens_today=stats_row.tokens_today or 0,
        cost_today=round(stats_row.cost_today or 0.0, 4),
        active_skills=active_skills,
        active_workflows=active_workflows,
        active_agents=active_agents,
    ))


@router.get("/executions", response_model=ApiResponse[PaginatedResponse])
async def list_executions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    target_type: str | None = None,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List execution history."""
    query = select(Execution).where(Execution.tenant_id == user.tenant_id)
    count_query = select(func.count()).select_from(Execution).where(Execution.tenant_id == user.tenant_id)

    if target_type:
        query = query.where(Execution.target_type == target_type)
        count_query = count_query.where(Execution.target_type == target_type)
    if status:
        query = query.where(Execution.status == status)
        count_query = count_query.where(Execution.status == status)

    total = (await db.execute(count_query)).scalar() or 0
    executions = (await db.execute(
        query.order_by(Execution.started_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()

    return ApiResponse(data=PaginatedResponse.create(
        items=[ExecutionResponse.model_validate(e) for e in executions],
        total=total, page=page, page_size=page_size,
    ))


@router.get("/executions/{execution_id}/logs", response_model=ApiResponse[list[ExecutionLogResponse]])
async def get_execution_logs(
    execution_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get logs for a specific execution."""
    logs = (await db.execute(
        select(ExecutionLog)
        .join(Execution, ExecutionLog.execution_id == Execution.id)
        .where(Execution.tenant_id == user.tenant_id, ExecutionLog.execution_id == execution_id)
        .order_by(ExecutionLog.timestamp)
    )).scalars().all()
    return ApiResponse(data=[ExecutionLogResponse.model_validate(log) for log in logs])


@router.get("/metrics", response_model=ApiResponse[MetricsResponse])
async def get_metrics(
    target_type: str | None = None,
    target_id: UUID | None = None,
    days: int = Query(7, ge=1, le=90),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get hourly/daily metrics."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    query = select(MetricsHourly).where(
        MetricsHourly.tenant_id == user.tenant_id,
        MetricsHourly.hour >= since,
    )
    if target_type:
        query = query.where(MetricsHourly.target_type == target_type)
    if target_id:
        query = query.where(MetricsHourly.target_id == target_id)

    metrics = (await db.execute(query.order_by(MetricsHourly.hour))).scalars().all()

    return ApiResponse(data=MetricsResponse(
        metrics=[
            {
                "hour": str(m.hour),
                "target_type": m.target_type,
                "call_count": m.call_count,
                "success_count": m.success_count,
                "avg_latency_ms": m.avg_latency_ms,
                "total_tokens": m.total_tokens,
                "total_cost": m.total_cost,
            }
            for m in metrics
        ],
        total=len(metrics),
    ))
