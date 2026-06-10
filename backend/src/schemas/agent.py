"""Agent schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.common import BaseSchema


class AgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    system_prompt: str = Field(default="")
    llm_config: dict[str, Any] = Field(
        alias="model_config",
        default={"provider": "openai", "model": "gpt-4o", "temperature": 0.7, "max_tokens": 4096},
    )
    tools: list[dict[str, Any]] = Field(default_factory=list)
    memory_config: dict[str, Any] = Field(
        default={"short_term": {"max_messages": 20}, "long_term": {"enabled": False}}
    )
    avatar_url: str | None = None

    model_config = ConfigDict(populate_by_name=True)


class AgentUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    system_prompt: str | None = None
    llm_config: dict[str, Any] | None = Field(alias="model_config", default=None)
    tools: list[dict[str, Any]] | None = None
    memory_config: dict[str, Any] | None = None
    avatar_url: str | None = None
    status: str | None = None

    model_config = ConfigDict(populate_by_name=True)


class AgentResponse(BaseSchema):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    tenant_id: UUID
    name: str
    description: str | None
    system_prompt: str
    llm_config: dict[str, Any] = Field(alias="model_config")
    tools: list[dict[str, Any]]
    memory_config: dict[str, Any]
    avatar_url: str | None
    status: str
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


# ── Chat ──────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """Request to start or continue an agent chat."""

    message: str = Field(..., min_length=1)
    conversation_id: UUID | None = None  # None starts a new conversation
    stream: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChatMessageResponse(BaseSchema):
    id: UUID
    conversation_id: UUID
    role: str
    content: str | None
    tool_calls: list[dict] | None
    tokens_used: int
    model_used: str | None
    created_at: datetime


class ConversationResponse(BaseSchema):
    id: UUID
    agent_id: UUID
    title: str | None
    status: str
    created_at: datetime
    updated_at: datetime
