"""SSE streaming endpoint for agent chat."""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from src.core.security import get_current_user
from src.database import get_db
from src.gateway.providers.base import ChatMessage, ChatRequest, MessageRole
from src.models.agent import Agent, Conversation, Message
from src.models.model_provider import Model, ModelProvider
from src.models.tenant import User
from src.schemas.agent import ChatRequest as ChatRequestSchema
from src.utils.exceptions import NotFoundError
from src.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.post("/{agent_id}/chat/stream")
async def chat_stream(
    agent_id: UUID,
    body: ChatRequestSchema,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stream agent chat responses via SSE.

    Returns real-time thoughts, tool calls, and final answer as SSE events.
    """
    # Load agent
    result = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == user.tenant_id)
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise NotFoundError("Agent", str(agent_id))

    model_config = agent.model_config
    model_id = model_config.get("model", "gpt-4o")
    temperature = model_config.get("temperature", 0.7)
    max_tokens = model_config.get("max_tokens", 4096)

    # Get provider
    prov_result = await db.execute(
        select(ModelProvider, Model)
        .join(Model, Model.provider_id == ModelProvider.id)
        .where(
            ModelProvider.tenant_id == user.tenant_id,
            Model.model_id == model_id,
            ModelProvider.status == "active",
        )
    )
    prov_row = prov_result.one_or_none()
    if not prov_row:
        raise NotFoundError("ModelProvider", model_id)

    provider, model = prov_row
    from src.gateway.resolver import build_provider
    adapter = build_provider(
        provider.provider_type,
        api_key=provider.api_key,
        base_url=provider.base_url,
        config=provider.config,
    )

    # Ensure conversation
    conversation = None
    if body.conversation_id:
        conv_result = await db.execute(
            select(Conversation).where(
                Conversation.id == body.conversation_id,
                Conversation.agent_id == agent_id,
                Conversation.tenant_id == user.tenant_id,
            )
        )
        conversation = conv_result.scalar_one_or_none()

    if not conversation:
        conversation = Conversation(
            agent_id=agent_id,
            tenant_id=user.tenant_id,
            user_id=user.id,
            title=body.message[:100],
        )
        db.add(conversation)
        await db.flush()

    # Save user message
    user_msg = Message(
        conversation_id=conversation.id,
        role="user",
        content=body.message,
    )
    db.add(user_msg)
    await db.flush()

    # Build messages from history
    history = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(20)
    )
    messages = list(reversed(history.scalars().all()))

    chat_messages = []
    if agent.system_prompt:
        chat_messages.append(ChatMessage(role=MessageRole.SYSTEM, content=agent.system_prompt))
    for msg in messages:
        chat_messages.append(ChatMessage(role=MessageRole(msg.role), content=msg.content or ""))

    # Build tools
    tools = agent.tools if agent.tools else None

    return EventSourceResponse(
        _generate_stream(
            adapter=adapter,
            chat_messages=chat_messages,
            model_id=model_id,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
            conversation_id=conversation.id,
            agent_id=agent_id,
            db=db,
        ),
        media_type="text/event-stream",
    )


async def _generate_stream(
    adapter,
    chat_messages: list[ChatMessage],
    model_id: str,
    temperature: float,
    max_tokens: int,
    tools: list[dict] | None,
    conversation_id: UUID,
    agent_id: UUID,
    db: AsyncSession,
):
    """Generate SSE events from the LLM streaming response."""
    request = ChatRequest(
        messages=chat_messages,
        model=model_id,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
        tools=tools,
    )

    total_tokens = 0
    full_content = ""

    # Send start event
    yield {
        "event": "start",
        "data": json.dumps({"conversation_id": str(conversation_id)}),
    }

    try:
        async for chunk in adapter.chat_stream(request):
            if chunk.content:
                full_content += chunk.content
                yield {
                    "event": "content",
                    "data": json.dumps({"content": chunk.content}),
                }

            if chunk.usage:
                total_tokens = chunk.usage.get("total_tokens", 0)

            if chunk.finish_reason:
                yield {
                    "event": "done",
                    "data": json.dumps({
                        "finish_reason": chunk.finish_reason,
                        "tokens": total_tokens,
                    }),
                }

    except Exception as e:
        logger.error("stream_error", error=str(e))
        yield {
            "event": "error",
            "data": json.dumps({"error": str(e)}),
        }

    # Save assistant message
    assistant_msg = Message(
        conversation_id=conversation_id,
        role="assistant",
        content=full_content,
        tokens_used=total_tokens,
        model_used=model_id,
    )
    db.add(assistant_msg)
    await db.commit()

    yield {
        "event": "end",
        "data": json.dumps({"tokens": total_tokens, "message_saved": True}),
    }
