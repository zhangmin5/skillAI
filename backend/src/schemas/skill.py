"""Skill schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.schemas.common import BaseSchema


class SkillCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    type: str = Field(..., pattern="^(workflow|agent|api)$")
    category: str | None = None
    tags: list[str] = Field(default_factory=list)
    icon: str | None = None
    visibility: str = Field(default="private", pattern="^(private|tenant|public)$")


class SkillUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    tags: list[str] | None = None
    icon: str | None = None
    visibility: str | None = None
    status: str | None = None


class SkillResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    name: str
    description: str | None
    type: str
    category: str | None
    tags: list[str]
    icon: str | None
    status: str
    visibility: str
    current_version: int
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


class SkillVersionCreate(BaseModel):
    config: dict[str, Any]
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    changelog: str | None = None


class SkillVersionResponse(BaseSchema):
    id: UUID
    skill_id: UUID
    version: int
    config: dict[str, Any]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    changelog: str | None
    created_by: UUID | None
    created_at: datetime


class SkillInvokeRequest(BaseModel):
    """Request to invoke a skill."""

    input: dict[str, Any] = Field(default_factory=dict)
    version: int | None = None  # Use latest if None
    async_mode: bool = False  # When true, dispatch to Celery and return execution_id
    stream: bool = False


class SkillInvokeResponse(BaseModel):
    execution_id: UUID
    output: dict[str, Any] | None = None
    status: str
