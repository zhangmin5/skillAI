"""Workflow schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.schemas.common import BaseSchema


class WorkflowCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    trigger_type: str = Field(default="manual", pattern="^(manual|api|schedule|webhook)$")
    trigger_config: dict[str, Any] = Field(default_factory=dict)
    icon: str | None = None


class WorkflowUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    trigger_type: str | None = None
    trigger_config: dict[str, Any] | None = None
    icon: str | None = None
    status: str | None = None


class WorkflowResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    name: str
    description: str | None
    status: str
    trigger_type: str
    trigger_config: dict[str, Any]
    icon: str | None
    current_version: int
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


class NodeConfig(BaseModel):
    """A single node in the workflow DAG."""

    id: str
    type: str  # llm, tool, condition, transform, code, io
    position: dict[str, float]
    config: dict[str, Any]


class EdgeConfig(BaseModel):
    """A single edge in the workflow DAG."""

    id: str
    source: str
    target: str
    source_handle: str | None = None
    condition: dict[str, Any] | None = None


class DAGConfig(BaseModel):
    """Complete DAG configuration."""

    nodes: list[NodeConfig]
    edges: list[EdgeConfig]


class WorkflowVersionCreate(BaseModel):
    dag_config: DAGConfig
    changelog: str | None = None


class WorkflowVersionResponse(BaseSchema):
    id: UUID
    workflow_id: UUID
    version: int
    dag_config: dict[str, Any]
    changelog: str | None
    created_by: UUID | None
    created_at: datetime


class WorkflowRunRequest(BaseModel):
    """Request to trigger a workflow run."""

    input_data: dict[str, Any] = Field(default_factory=dict)
    version: int | None = None
    stream: bool = False


class WorkflowRunResponse(BaseModel):
    execution_id: UUID
    status: str
    output_data: dict[str, Any] | None = None
