"""Model management and unified Chat API routes."""

import json
import time
from typing import AsyncGenerator
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from src.core.security import get_current_user
from src.core.tenant import get_current_tenant
from src.database import get_db
from src.gateway.providers.base import (
    ChatMessage,
    ChatRequest as GatewayChatRequest,
    EmbeddingRequest as GatewayEmbeddingRequest,
    MessageRole,
)
from src.gateway.resolver import build_provider
from src.gateway.router import ModelRouter
from src.gateway.tracker import TokenTracker
from src.models.model_provider import Model, ModelProvider
from src.models.tenant import Tenant, User
from src.schemas.common import ApiResponse
from src.schemas.model_provider import (
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionChoice,
    ChatMessageSchema,
    EmbeddingRequest,
    EmbeddingResponseSchema,
    ModelListResponse,
    ModelResponse,
    ProviderCreate,
    ProviderResponse,
    ProviderValidateResponse,
)
from src.utils.exceptions import BadRequestError, NotFoundError, ProviderError

router = APIRouter(tags=["Models"])


# ── Provider helpers ──────────────────────────────────────────


def _build_provider(p: ModelProvider) -> object:
    """Instantiate a provider adapter from a DB record."""
    return build_provider(
        p.provider_type,
        api_key=p.api_key,
        base_url=p.base_url,
        config=p.config,
    )


# ── Provider CRUD ─────────────────────────────────────────────

@router.get("/providers", response_model=ApiResponse[list[ProviderResponse]])
async def list_providers(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all model providers for the current tenant."""
    result = await db.execute(
        select(ModelProvider)
        .where(ModelProvider.tenant_id == user.tenant_id)
        .order_by(ModelProvider.priority.desc())
    )
    providers = result.scalars().all()
    return ApiResponse(data=[ProviderResponse.model_validate(p) for p in providers])


@router.post("/providers", response_model=ApiResponse[ProviderResponse])
async def create_provider(
    body: ProviderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a new model provider."""
    provider = ModelProvider(
        tenant_id=user.tenant_id,
        name=body.name,
        provider_type=body.provider_type,
        base_url=body.base_url,
        config=body.config,
        priority=body.priority,
    )
    provider.api_key = body.api_key
    db.add(provider)
    await db.flush()

    # Auto-discover models
    try:
        adapter = _build_provider(provider)
        models_info = await adapter.list_models()
        for info in models_info:
            model = Model(
                provider_id=provider.id,
                model_id=info.model_id,
                display_name=info.display_name,
                capabilities=info.capabilities,
                pricing=info.pricing,
                max_tokens=info.max_tokens,
                context_window=info.context_window,
            )
            db.add(model)
        await db.flush()
        provider.last_validated_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    except Exception:
        provider.status = "error"

    return ApiResponse(data=ProviderResponse.model_validate(provider), message="Provider created")


@router.post("/providers/{provider_id}/validate", response_model=ApiResponse[ProviderValidateResponse])
async def validate_provider(
    provider_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Validate a provider's API key by listing models."""
    result = await db.execute(
        select(ModelProvider).where(
            ModelProvider.id == provider_id,
            ModelProvider.tenant_id == user.tenant_id,
        )
    )
    provider = result.scalar_one_or_none()
    if not provider:
        raise NotFoundError("Provider", str(provider_id))

    try:
        adapter = _build_provider(provider)
        models = await adapter.list_models()
        provider.status = "active"
        provider.last_validated_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return ApiResponse(data=ProviderValidateResponse(valid=True, models_count=len(models)))
    except Exception as e:
        provider.status = "error"
        return ApiResponse(data=ProviderValidateResponse(valid=False, error=str(e)))


# ── Model listing ─────────────────────────────────────────────

@router.get("/available", response_model=ApiResponse[ModelListResponse])
async def list_available_models(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all available models across providers for the current tenant."""
    result = await db.execute(
        select(Model, ModelProvider)
        .join(ModelProvider, Model.provider_id == ModelProvider.id)
        .where(
            ModelProvider.tenant_id == user.tenant_id,
            Model.status == "active",
            ModelProvider.status == "active",
        )
        .order_by(Model.display_name)
    )
    rows = result.all()
    models = []
    for model, provider in rows:
        resp = ModelResponse.model_validate(model)
        resp.provider_type = provider.provider_type
        models.append(resp)
    return ApiResponse(data=ModelListResponse(models=models, total=len(models)))


# ── Unified Chat API ──────────────────────────────────────────

@router.post("/chat/completions")
async def chat_completions(
    body: ChatCompletionRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """OpenAI-compatible unified chat completion endpoint.

    Supports streaming (SSE) and non-streaming modes.
    Routes to the correct provider based on the model parameter.
    """
    # Find the provider for this model
    result = await db.execute(
        select(ModelProvider)
        .join(Model, Model.provider_id == ModelProvider.id)
        .where(
            ModelProvider.tenant_id == user.tenant_id,
            Model.model_id == body.model,
            ModelProvider.status == "active",
        )
    )
    provider = result.scalar_one_or_none()
    if not provider:
        raise BadRequestError(f"Model '{body.model}' not found or no active provider configured")

    adapter = _build_provider(provider)

    # Convert messages
    messages = [
        ChatMessage(
            role=MessageRole(m.role),
            content=m.content,
            name=m.name,
            tool_calls=m.tool_calls,
            tool_call_id=m.tool_call_id,
        )
        for m in body.messages
    ]

    gateway_request = GatewayChatRequest(
        messages=messages,
        model=body.model,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        top_p=body.top_p,
        stream=body.stream,
        tools=body.tools,
        tool_choice=body.tool_choice,
        stop=body.stop,
    )

    tracker: TokenTracker = request.app.state.token_tracker

    if body.stream:
        return EventSourceResponse(_stream_chat(adapter, gateway_request, user.tenant_id, provider.provider_type, tracker))
    else:
        response = await adapter.chat(gateway_request)
        tracker.track_chat_usage(user.tenant_id, response, provider.provider_type)

        return ChatCompletionResponse(
            id=response.id or f"chatcmpl-{int(time.time())}",
            created=int(time.time()),
            model=response.model or body.model,
            choices=[
                ChatCompletionChoice(
                    index=i,
                    message=ChatMessageSchema(
                        role=c.get("message", {}).get("role", "assistant"),
                        content=c.get("message", {}).get("content"),
                        tool_calls=c.get("message", {}).get("tool_calls"),
                    ),
                    finish_reason=c.get("finish_reason"),
                )
                for i, c in enumerate(response.choices)
            ],
            usage=response.usage,
        )


async def _stream_chat(
    adapter,
    request: GatewayChatRequest,
    tenant_id: UUID,
    provider_type: str,
    tracker: TokenTracker,
) -> AsyncGenerator[dict, None]:
    """Generate SSE events from a streaming chat response."""
    chunks = []
    model_id = request.model

    async for chunk in adapter.chat_stream(request):
        chunks.append(chunk)

        sse_chunk = ChatCompletionChunk(
            id=chunk.id or f"chatcmpl-{int(time.time())}",
            created=int(time.time()),
            model=chunk.model or model_id,
            choices=[{
                "index": 0,
                "delta": {"content": chunk.content} if chunk.content else {},
                "finish_reason": chunk.finish_reason,
            }],
        )
        yield {"event": "message", "data": sse_chunk.model_dump_json()}

        if chunk.finish_reason:
            break

    # Track usage from collected chunks
    tracker.track_streaming_usage(tenant_id, model_id, chunks, provider_type)

    yield {"event": "message", "data": "[DONE]"}


# ── Embeddings ────────────────────────────────────────────────

@router.post("/embeddings", response_model=EmbeddingResponseSchema)
async def create_embeddings(
    body: EmbeddingRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Unified embedding endpoint."""
    result = await db.execute(
        select(ModelProvider)
        .join(Model, Model.provider_id == ModelProvider.id)
        .where(
            ModelProvider.tenant_id == user.tenant_id,
            Model.model_id == body.model,
            ModelProvider.status == "active",
        )
    )
    provider = result.scalar_one_or_none()
    if not provider:
        raise BadRequestError(f"Model '{body.model}' not found or no active provider")

    adapter = _build_provider(provider)
    response = await adapter.embed(GatewayEmbeddingRequest(input=body.input, model=body.model))

    return EmbeddingResponseSchema(
        model=response.model,
        data=response.data,
        usage=response.usage,
    )
