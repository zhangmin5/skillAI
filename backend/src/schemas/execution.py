"""Execution and monitoring schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.schemas.common import BaseSchema


class ExecutionResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    target_type: str
    target_id: UUID
    trigger_type: str
    status: str
    input_data: dict[str, Any]
    output_data: dict[str, Any] | None
    error: str | None
    tokens_used: int
    cost: float
    duration_ms: int
    retry_count: int
    started_at: datetime
    finished_at: datetime | None
    created_by: UUID | None


class ExecutionLogResponse(BaseSchema):
    id: UUID
    execution_id: UUID
    node_id: str | None
    level: str
    message: str
    data: dict[str, Any] | None
    timestamp: datetime


class ExecutionDetailResponse(BaseSchema):
    """Execution detail with embedded logs."""

    id: UUID
    tenant_id: UUID
    target_type: str
    target_id: UUID
    trigger_type: str
    status: str
    input_data: dict[str, Any]
    output_data: dict[str, Any] | None
    error: str | None
    tokens_used: int
    cost: float
    duration_ms: int
    retry_count: int
    config_snapshot: dict[str, Any] | None
    started_at: datetime
    finished_at: datetime | None
    created_by: UUID | None
    logs: list[ExecutionLogResponse]


class ExecutionCancelResponse(BaseModel):
    execution_id: UUID
    status: str
    message: str


class ExecutionRetryResponse(BaseModel):
    execution_id: UUID
    original_execution_id: UUID
    status: str
    message: str


class DashboardResponse(BaseModel):
    """Dashboard overview data."""

    total_calls: int
    total_tokens: int
    total_cost: float
    success_rate: float
    avg_latency_ms: float
    calls_today: int
    tokens_today: int
    cost_today: float
    active_skills: int
    active_workflows: int
    active_agents: int


class MetricsQuery(BaseModel):
    """Query parameters for metrics."""

    target_type: str | None = None
    target_id: UUID | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    granularity: str = Field(default="hour", pattern="^(hour|day)$")


class MetricsResponse(BaseModel):
    metrics: list[dict[str, Any]]
    total: int
