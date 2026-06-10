"""Model provider and model schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.schemas.common import BaseSchema


# ── Model Provider ────────────────────────────────────────────

class ProviderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    provider_type: str = Field(..., pattern="^(openai|anthropic|gemini|tongyi|wenxin|zhipu|deepseek|minimax|custom)$")
    api_key: str | None = None
    base_url: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=0, ge=0)


class ProviderUpdate(BaseModel):
    name: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    config: dict[str, Any] | None = None
    status: str | None = None
    priority: int | None = None


class ProviderResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    name: str
    provider_type: str
    base_url: str | None
    config: dict[str, Any]
    status: str
    priority: int
    last_validated_at: datetime | None
    created_at: datetime


class ProviderValidateResponse(BaseModel):
    valid: bool
    models_count: int = 0
    error: str | None = None


# ── Model ─────────────────────────────────────────────────────

class ModelResponse(BaseSchema):
    id: UUID
    provider_id: UUID
    model_id: str
    display_name: str
    capabilities: dict[str, bool]
    pricing: dict[str, Any]
    max_tokens: int
    context_window: int
    status: str
    is_default: bool
    provider_type: str | None = None


class ModelListResponse(BaseModel):
    """Available models grouped by provider."""
    models: list[ModelResponse]
    total: int


# ── Chat API (OpenAI-compatible) ──────────────────────────────

class ChatMessageSchema(BaseModel):
    role: str = Field(..., pattern="^(system|user|assistant|tool)$")
    content: str | None = None
    name: str | None = None
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None


class ChatCompletionRequest(BaseModel):
    """OpenAI-compatible chat completion request."""

    model: str
    messages: list[ChatMessageSchema] = Field(..., min_length=1)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=4096, ge=1)
    top_p: float = Field(default=1.0, ge=0, le=1)
    stream: bool = False
    tools: list[dict] | None = None
    tool_choice: str | dict | None = None
    stop: list[str] | None = None


class ChatCompletionChoice(BaseModel):
    index: int
    message: ChatMessageSchema
    finish_reason: str | None


class ChatCompletionResponse(BaseModel):
    """OpenAI-compatible chat completion response."""

    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[ChatCompletionChoice]
    usage: dict


class ChatCompletionChunk(BaseModel):
    """OpenAI-compatible streaming chunk."""

    id: str
    object: str = "chat.completion.chunk"
    created: int
    model: str
    choices: list[dict]


# ── Embeddings ────────────────────────────────────────────────

class EmbeddingRequest(BaseModel):
    model: str
    input: str | list[str]


class EmbeddingResponseSchema(BaseModel):
    object: str = "list"
    data: list[dict]
    model: str
    usage: dict
