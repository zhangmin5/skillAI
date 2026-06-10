"""Metrics aggregation — Celery Beat task that rolls up execution data into MetricsHourly."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

from celery import shared_task
from sqlalchemy import func, select, text

try:
    from sqlalchemy.dialects.postgresql import insert as pg_insert
except ImportError:
    pg_insert = None

from src.core.events import Event, EventType, event_bus
from src.database import async_session_factory
from src.models.execution import Execution, MetricsHourly
from src.utils.logger import get_logger

logger = get_logger(__name__)


async def _on_execution_completed(event: Event) -> None:
    """Event handler: trigger metrics aggregation for the current hour on execution completion."""
    now = datetime.now(timezone.utc)
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    try:
        count = await _aggregate_hour(current_hour)
        logger.info("metrics_triggered_by_event", hour=current_hour.isoformat(), rows=count, event_type=event.type.value)
    except Exception as e:
        logger.error("metrics_event_handler_error", error=str(e))


# Subscribe the handler to execution completed events
event_bus.subscribe(EventType.EXECUTION_COMPLETED, _on_execution_completed)


async def _aggregate_hour(hour: datetime) -> int:
    """Aggregate execution metrics for a specific hour.

    Groups executions by (tenant_id, target_type, target_id) and upserts
    into metrics_hourly.

    Args:
        hour: The start of the hour to aggregate (must be timezone-aware).

    Returns:
        Number of metric rows upserted.
    """
    hour_start = hour.replace(minute=0, second=0, microsecond=0)
    hour_end = hour_start + timedelta(hours=1)

    async with async_session_factory() as db:
        # Aggregate from executions table
        stmt = (
            select(
                Execution.tenant_id,
                Execution.target_type,
                Execution.target_id,
                func.count().label("call_count"),
                func.count().filter(Execution.status == "success").label("success_count"),
                func.count().filter(Execution.status == "failed").label("error_count"),
                func.coalesce(func.avg(Execution.duration_ms), 0).label("avg_latency_ms"),
                func.coalesce(func.sum(Execution.tokens_used), 0).label("total_tokens"),
                func.coalesce(func.sum(Execution.cost), 0.0).label("total_cost"),
            )
            .where(
                Execution.started_at >= hour_start,
                Execution.started_at < hour_end,
            )
            .group_by(Execution.tenant_id, Execution.target_type, Execution.target_id)
        )

        result = await db.execute(stmt)
        rows = result.all()

        if not rows:
            return 0

        # Upsert into metrics_hourly (dialect-aware for PG vs SQLite compatibility)
        for row in rows:
            values = dict(
                tenant_id=row.tenant_id,
                target_type=row.target_type,
                target_id=row.target_id,
                hour=hour_start,
                call_count=row.call_count,
                success_count=row.success_count,
                error_count=row.error_count,
                avg_latency_ms=round(row.avg_latency_ms, 2),
                total_tokens=row.total_tokens,
                total_cost=round(row.total_cost, 6),
            )

            dialect_name = db.bind.dialect.name

            if dialect_name == "postgresql" and pg_insert is not None:
                # Native PG upsert
                upsert_stmt = pg_insert(MetricsHourly).values(**values)
                upsert_stmt = upsert_stmt.on_conflict_do_update(
                    index_elements=["tenant_id", "target_type", "target_id", "hour"],
                    set_={
                        "call_count": upsert_stmt.excluded.call_count,
                        "success_count": upsert_stmt.excluded.success_count,
                        "error_count": upsert_stmt.excluded.error_count,
                        "avg_latency_ms": upsert_stmt.excluded.avg_latency_ms,
                        "total_tokens": upsert_stmt.excluded.total_tokens,
                        "total_cost": upsert_stmt.excluded.total_cost,
                    },
                )
                await db.execute(upsert_stmt)
            else:
                # SQLite fallback: delete existing + insert new
                await db.execute(
                    MetricsHourly.__table__.delete().where(
                        MetricsHourly.tenant_id == row.tenant_id,
                        MetricsHourly.target_type == row.target_type,
                        MetricsHourly.target_id == row.target_id,
                        MetricsHourly.hour == hour_start,
                    )
                )
                await db.execute(MetricsHourly.__table__.insert().values(**values))

        await db.commit()
        logger.info("metrics_aggregated", hour=hour_start.isoformat(), rows=len(rows))
        return len(rows)


@shared_task(name="src.engine.metrics_aggregator.aggregate_metrics")
def aggregate_metrics() -> dict:
    """Celery Beat task: aggregate execution metrics for the previous hour.

    Runs every hour and rolls up all executions from the previous hour
    into the metrics_hourly table.
    """
    async def _run():
        # Aggregate the previous completed hour
        now = datetime.now(timezone.utc)
        previous_hour = now - timedelta(hours=1)
        count = await _aggregate_hour(previous_hour)
        return {"hour": previous_hour.isoformat(), "rows_aggregated": count}

    return asyncio.run(_run())


@shared_task(name="src.engine.metrics_aggregator.aggregate_backfill")
def aggregate_backfill(hours: int = 24) -> dict:
    """Backfill metrics for the last N hours.

    Useful for initial setup or fixing missing data.
    """
    async def _run():
        now = datetime.now(timezone.utc)
        total_rows = 0
        for i in range(hours):
            target_hour = now - timedelta(hours=i + 1)
            count = await _aggregate_hour(target_hour)
            total_rows += count
        return {"hours_backfilled": hours, "total_rows": total_rows}

    return asyncio.run(_run())
