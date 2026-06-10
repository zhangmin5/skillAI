"""Agent runner — ReAct loop and Plan-and-Execute patterns."""

import json
import time
from typing import Any, AsyncGenerator
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.events import Event, EventType, event_bus
from src.engine.agent.memory import LongTermMemory, ShortTermMemory
from src.engine.agent.tool_registry import BUILTIN_TOOLS, get_tool
from src.gateway.providers.base import ChatMessage, ChatRequest, ChatResponse, MessageRole
from src.models.agent import Agent, Conversation, Message
from src.models.model_provider import Model, ModelProvider
from src.utils.exceptions import ProviderError
from src.utils.logger import get_logger

logger = get_logger(__name__)

MAX_REACT_ITERATIONS = 15


class ReActRunner:
    """Runs an agent using the ReAct (Reason+Act) pattern.

    Loop: Thought → Action → Observation → repeat → Final Answer
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def run(
        self,
        agent_id: UUID,
        tenant_id: UUID,
        user_message: str,
        conversation_id: UUID | None = None,
        created_by: UUID | None = None,
        stream: bool = False,
    ) -> AsyncGenerator[dict[str, Any], None] | dict[str, Any]:
        """Run the agent and return messages/events."""
        # Load agent config
        result = await self.db.execute(
            select(Agent).where(Agent.id == agent_id, Agent.tenant_id == tenant_id)
        )
        agent = result.scalar_one_or_none()
        if not agent:
            raise ValueError(f"Agent not found: {agent_id}")

        model_config = agent.model_config
        model_id = model_config.get("model", "gpt-4o")
        temperature = model_config.get("temperature", 0.7)
        max_tokens = model_config.get("max_tokens", 4096)

        # Get provider
        provider, adapter = await self._get_provider(tenant_id, model_id)

        # Get or create conversation
        conversation = await self._ensure_conversation(
            agent, conversation_id, tenant_id, created_by, user_message
        )

        # Save user message
        user_msg = Message(
            conversation_id=conversation.id,
            role="user",
            content=user_message,
        )
        self.db.add(user_msg)
        await self.db.flush()

        # Build context from memory
        short_term = ShortTermMemory()
        memory_config = agent.memory_config or {}
        short_term.max_messages = memory_config.get("short_term", {}).get("max_messages", 20)

        # Emit execution started event
        await event_bus.publish(Event(
            event_type=EventType.EXECUTION_STARTED,
            tenant_id=tenant_id,
            data={"target_type": "agent", "target_id": str(agent_id), "agent_name": agent.name},
        ))

        context_messages = await short_term.get_context(
            conversation.id, self.db, system_prompt=agent.system_prompt
        )

        # Add long-term memories if enabled
        if memory_config.get("long_term", {}).get("enabled"):
            long_term = LongTermMemory(self.db)
            memories = await long_term.search_memories(agent.id, user_message)
            if memories:
                memory_text = "\n".join(f"- {m}" for m in memories[:5])
                context_messages.insert(1, {
                    "role": "system",
                    "content": f"Relevant past memories:\n{memory_text}",
                })

        # Build tool definitions
        agent_tool_names = [t.get("function", {}).get("name") for t in agent.tools if t.get("type") == "function"]
        available_tools = [
            BUILTIN_TOOLS[name].to_openai_format()
            for name in agent_tool_names if name in BUILTIN_TOOLS
        ]
        # Also include tools defined inline in agent config
        available_tools.extend(agent.tools)

        # Convert to ChatMessage objects
        chat_messages = [
            ChatMessage(
                role=MessageRole(m["role"]),
                content=m.get("content"),
            )
            for m in context_messages
        ]

        # ReAct loop
        total_tokens = 0
        all_events: list[dict] = []

        for iteration in range(MAX_REACT_ITERATIONS):
            request = ChatRequest(
                messages=chat_messages,
                model=model_id,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=available_tools if available_tools else None,
            )

            response = await adapter.chat(request)
            total_tokens += response.usage.get("total_tokens", 0)

            choice = response.choices[0] if response.choices else {}
            assistant_msg = choice.get("message", {})
            tool_calls = assistant_msg.get("tool_calls")

            # Save assistant message
            assistant_db_msg = Message(
                conversation_id=conversation.id,
                role="assistant",
                content=assistant_msg.get("content"),
                tool_calls=tool_calls,
                tokens_used=response.usage.get("total_tokens", 0),
                model_used=response.model,
            )
            self.db.add(assistant_db_msg)
            await self.db.flush()

            event = {
                "type": "thought" if not tool_calls else "action",
                "content": assistant_msg.get("content"),
                "tool_calls": tool_calls,
                "iteration": iteration,
            }
            all_events.append(event)

            # If no tool calls, we have a final answer
            if not tool_calls:
                # Update conversation title on first response
                if not conversation.title:
                    conversation.title = user_message[:100]
                await self.db.flush()

                final_event = {
                    "type": "final_answer",
                    "content": assistant_msg.get("content", ""),
                    "tokens_used": total_tokens,
                    "iterations": iteration + 1,
                }
                all_events.append(final_event)

                # Emit execution completed event
                await event_bus.publish(Event(
                    event_type=EventType.EXECUTION_COMPLETED,
                    tenant_id=tenant_id,
                    data={"target_type": "agent", "target_id": str(agent_id), "tokens_used": total_tokens, "iterations": iteration + 1},
                ))

                if stream:
                    return final_event
                return all_events

            # Execute tool calls
            chat_messages.append(ChatMessage(
                role=MessageRole.ASSISTANT,
                content=assistant_msg.get("content"),
                tool_calls=tool_calls,
            ))

            for tool_call in tool_calls:
                func = tool_call.get("function", {})
                tool_name = func.get("name", "")
                tool_args_str = func.get("arguments", "{}")
                tool_call_id = tool_call.get("id", str(uuid4()))

                try:
                    tool_args = json.loads(tool_args_str) if isinstance(tool_args_str, str) else tool_args_str
                except json.JSONDecodeError:
                    tool_args = {}

                # Execute the tool
                tool_def = get_tool(tool_name)
                if tool_def:
                    try:
                        observation = await tool_def.handler.execute(**tool_args)
                    except Exception as e:
                        observation = json.dumps({"error": str(e)})
                else:
                    observation = json.dumps({"error": f"Unknown tool: {tool_name}"})

                # Save tool result as a message
                tool_msg = Message(
                    conversation_id=conversation.id,
                    role="tool",
                    content=observation,
                    tool_call_id=tool_call_id,
                )
                self.db.add(tool_msg)
                await self.db.flush()

                # Add observation to context
                chat_messages.append(ChatMessage(
                    role=MessageRole.TOOL,
                    content=observation,
                    tool_call_id=tool_call_id,
                ))

                tool_event = {
                    "type": "observation",
                    "tool_name": tool_name,
                    "tool_args": tool_args,
                    "result": observation[:500],
                    "iteration": iteration,
                }
                all_events.append(tool_event)

                # Emit agent tool call event
                await event_bus.publish(Event(
                    event_type=EventType.AGENT_TOOL_CALL,
                    tenant_id=tenant_id,
                    data={"target_type": "agent", "target_id": str(agent_id), "tool_name": tool_name, "iteration": iteration},
                ))

        # Max iterations reached
        await event_bus.publish(Event(
            event_type=EventType.EXECUTION_FAILED,
            tenant_id=tenant_id,
            data={"target_type": "agent", "target_id": str(agent_id), "reason": "max_iterations_reached", "tokens_used": total_tokens},
        ))
        return {
            "type": "final_answer",
            "content": "I've reached the maximum number of reasoning steps. Let me provide my current best answer.",
            "tokens_used": total_tokens,
            "iterations": MAX_REACT_ITERATIONS,
        }

    async def _get_provider(self, tenant_id: UUID, model_id: str):
        """Get provider adapter for a model."""
        result = await self.db.execute(
            select(ModelProvider, Model)
            .join(Model, Model.provider_id == ModelProvider.id)
            .where(
                ModelProvider.tenant_id == tenant_id,
                Model.model_id == model_id,
                ModelProvider.status == "active",
            )
        )
        row = result.one_or_none()
        if not row:
            raise ProviderError("agent", f"No active provider for model: {model_id}")

        provider, model = row
        from src.gateway.resolver import build_provider
        adapter = build_provider(
            provider.provider_type,
            api_key=provider.api_key,
            base_url=provider.base_url,
            config=provider.config,
        )
        return provider, adapter

    async def _ensure_conversation(
        self,
        agent: Agent,
        conversation_id: UUID | None,
        tenant_id: UUID,
        created_by: UUID | None,
        first_message: str,
    ) -> Conversation:
        """Get existing or create new conversation."""
        if conversation_id:
            result = await self.db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.agent_id == agent.id,
                    Conversation.tenant_id == tenant_id,
                )
            )
            conv = result.scalar_one_or_none()
            if conv:
                return conv

        conversation = Conversation(
            agent_id=agent.id,
            tenant_id=tenant_id,
            user_id=created_by,
            title=first_message[:100],
        )
        self.db.add(conversation)
        await self.db.flush()
        return conversation
