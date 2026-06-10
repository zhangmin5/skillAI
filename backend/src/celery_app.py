"""Celery application configuration."""

from celery import Celery
from celery.schedules import crontab

from src.config import get_settings

settings = get_settings()

celery_app = Celery(
    "skillai",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "src.engine.skill_runner.execute_skill": {"queue": "skills"},
        "src.engine.workflow.executor.execute_workflow": {"queue": "workflows"},
        "src.engine.agent.runner.execute_agent_task": {"queue": "agents"},
        "src.engine.metrics_aggregator.aggregate_metrics": {"queue": "metrics"},
        "src.engine.metrics_aggregator.aggregate_backfill": {"queue": "metrics"},
    },
    # ── Celery Beat schedule ───────────────────────────────────
    beat_schedule={
        "aggregate-metrics-hourly": {
            "task": "src.engine.metrics_aggregator.aggregate_metrics",
            "schedule": crontab(minute=5),  # Run at :05 every hour
            "args": (),
        },
    },
)

celery_app.autodiscover_tasks(["src.engine"])
