"""Agent memory management — short-term (context window) and long-term (vector DB)."""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.agent import Message, Conversation
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ShortTermMemory:
    """Manages conversation context within a token budget.

    Keeps recent messages up to max_messages or max_tokens.
    """

    def __init__(self, max_messages: int = 20, max_tokens: int = 8000):
        self.max_messages = max_messages
        self.max_tokens = max_tokens

    async def get_context(
        self,
        conversation_id: UUID,
        db: AsyncSession,
        system_prompt: str = "",
    ) -> list[dict[str, Any]]:
        """Get recent conversation messages formatted for LLM."""
        result = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(self.max_messages)
        )
        messages = list(reversed(result.scalars().all()))

        formatted: list[dict[str, Any]] = []
        if system_prompt:
            formatted.append({"role": "system", "content": system_prompt})

        total_tokens = 0
        for msg in messages:
            content = msg.content or ""
            # Rough token estimate: ~4 chars per token
            estimated_tokens = len(content) // 4
            if total_tokens + estimated_tokens > self.max_tokens:
                break
            formatted.append({"role": msg.role, "content": content})
            total_tokens += estimated_tokens

        return formatted


class LongTermMemory:
    """Manages long-term memory using pgvector for semantic search.

    Stores conversation summaries and key facts as embeddings.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def store_memory(
        self,
        tenant_id: UUID,
        agent_id: UUID,
        conversation_id: UUID,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Store a piece of content as a memory entry with embedding.

        In Phase 4 we store as a Message with a special role.
        Full vector search integration in Phase 5.
        """
        # For now, store as a system message tagged as memory
        memory_msg = Message(
            conversation_id=conversation_id,
            role="system",
            content=f"[MEMORY] {content}",
            metadata_=metadata or {"type": "long_term_memory", "agent_id": str(agent_id)},
        )
        self.db.add(memory_msg)
        await self.db.flush()

    async def search_memories(
        self,
        agent_id: UUID,
        query: str,
        limit: int = 5,
    ) -> list[str]:
        """Search for relevant memories.

        Full vector similarity search in Phase 5 with pgvector.
        For now, returns recent memories for the agent.
        """
        result = await self.db.execute(
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(
                Conversation.agent_id == agent_id,
                Message.content.like("[MEMORY]%"),
            )
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        messages = result.scalars().all()
        return [msg.content.replace("[MEMORY] ", "") for msg in messages]

    async def summarize_conversation(
        self,
        conversation_id: UUID,
        db: AsyncSession,
    ) -> str:
        """Generate a summary of a conversation for long-term storage.

        Returns the last few messages as a simple summary.
        A real implementation would use an LLM to summarize.
        """
        result = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(10)
        )
        messages = list(reversed(result.scalars().all()))

        summary_parts = []
        for msg in messages:
            if msg.role in ("user", "assistant"):
                content = (msg.content or "")[:200]
                summary_parts.append(f"{msg.role}: {content}")

        return " | ".join(summary_parts)
