"""Agents API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import get_current_user
from src.database import get_db
from src.models.agent import Agent, Conversation, Message
from src.models.tenant import User
from src.schemas.agent import (
    AgentCreate,
    AgentResponse,
    AgentUpdate,
    ChatMessageResponse,
    ChatRequest,
    ConversationResponse,
)
from src.schemas.common import ApiResponse, PaginatedResponse
from src.utils.exceptions import NotFoundError

router = APIRouter(tags=["Agents"])


@router.get("", response_model=ApiResponse[PaginatedResponse])
async def list_agents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List agents for the current tenant."""
    query = select(Agent).where(Agent.tenant_id == user.tenant_id)
    count_query = select(func.count()).select_from(Agent).where(Agent.tenant_id == user.tenant_id)

    if status:
        query = query.where(Agent.status == status)
        count_query = count_query.where(Agent.status == status)

    total = (await db.execute(count_query)).scalar() or 0
    agents = (await db.execute(
        query.order_by(Agent.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()

    return ApiResponse(data=PaginatedResponse.create(
        items=[AgentResponse.model_validate(a) for a in agents],
        total=total, page=page, page_size=page_size,
    ))


@router.post("", response_model=ApiResponse[AgentResponse])
async def create_agent(
    body: AgentCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new agent."""
    agent = Agent(
        tenant_id=user.tenant_id,
        name=body.name,
        description=body.description,
        system_prompt=body.system_prompt,
        model_config=body.llm_config,
        tools=body.tools,
        memory_config=body.memory_config,
        avatar_url=body.avatar_url,
        created_by=user.id,
    )
    db.add(agent)
    await db.flush()
    return ApiResponse(data=AgentResponse.model_validate(agent), message="Agent created")


@router.get("/{agent_id}", response_model=ApiResponse[AgentResponse])
async def get_agent(
    agent_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get agent details."""
    result = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == user.tenant_id)
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise NotFoundError("Agent", str(agent_id))
    return ApiResponse(data=AgentResponse.model_validate(agent))


@router.put("/{agent_id}", response_model=ApiResponse[AgentResponse])
async def update_agent(
    agent_id: UUID,
    body: AgentUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update an agent."""
    result = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == user.tenant_id)
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise NotFoundError("Agent", str(agent_id))

    update_data = body.model_dump(exclude_unset=True)
    if "llm_config" in update_data:
        update_data["model_config"] = update_data.pop("llm_config")
    for k, v in update_data.items():
        setattr(agent, k, v)
    await db.flush()
    await db.refresh(agent)
    return ApiResponse(data=AgentResponse.model_validate(agent), message="Agent updated")


@router.delete("/{agent_id}", response_model=ApiResponse)
async def delete_agent(
    agent_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete an agent."""
    result = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == user.tenant_id)
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise NotFoundError("Agent", str(agent_id))
    await db.delete(agent)
    return ApiResponse(message="Agent deleted")


# ── Conversations ─────────────────────────────────────────────

@router.post("/{agent_id}/chat", response_model=ApiResponse)
async def chat(
    agent_id: UUID,
    body: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Chat with an agent using the ReAct engine."""
    result = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == user.tenant_id)
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise NotFoundError("Agent", str(agent_id))

    from src.engine.agent.runner import ReActRunner
    runner = ReActRunner(db)
    events = await runner.run(
        agent_id=agent_id,
        tenant_id=user.tenant_id,
        user_message=body.message,
        conversation_id=body.conversation_id,
        created_by=user.id,
    )

    # Extract final answer and conversation info
    if isinstance(events, list):
        final = next((e for e in reversed(events) if e.get("type") == "final_answer"), {})
        conversation_id = body.conversation_id
        # Find conversation ID from the runner's created conversation
    elif isinstance(events, dict):
        final = events
        conversation_id = body.conversation_id
    else:
        final = {}
        conversation_id = body.conversation_id

    # Get the conversation that was created/used
    if not conversation_id:
        # Find the most recent conversation for this agent
        conv_result = await db.execute(
            select(Conversation)
            .where(Conversation.agent_id == agent_id, Conversation.tenant_id == user.tenant_id)
            .order_by(Conversation.created_at.desc())
            .limit(1)
        )
        conv = conv_result.scalar_one_or_none()
        conversation_id = conv.id if conv else None

    return ApiResponse(
        data={
            "conversation_id": str(conversation_id) if conversation_id else None,
            "content": final.get("content", ""),
            "tokens_used": final.get("tokens_used", 0),
            "iterations": final.get("iterations", 0),
            "events": events if isinstance(events, list) else [events],
        },
        message="Chat completed",
    )


@router.get("/{agent_id}/conversations", response_model=ApiResponse[list[ConversationResponse]])
async def list_conversations(
    agent_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List conversations for an agent."""
    conversations = (await db.execute(
        select(Conversation)
        .where(Conversation.agent_id == agent_id, Conversation.tenant_id == user.tenant_id)
        .order_by(Conversation.updated_at.desc())
    )).scalars().all()
    return ApiResponse(data=[ConversationResponse.model_validate(c) for c in conversations])


@router.get("/{agent_id}/conversations/{conversation_id}/messages", response_model=ApiResponse[list[ChatMessageResponse]])
async def get_messages(
    agent_id: UUID,
    conversation_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get messages in a conversation."""
    messages = (await db.execute(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Conversation.id == conversation_id,
            Conversation.agent_id == agent_id,
            Conversation.tenant_id == user.tenant_id,
        )
        .order_by(Message.created_at)
    )).scalars().all()
    return ApiResponse(data=[ChatMessageResponse.model_validate(m) for m in messages])
