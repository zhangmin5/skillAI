"""Event system for decoupled monitoring and logging."""

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Coroutine
from uuid import UUID

from src.utils.logger import get_logger

logger = get_logger(__name__)


class EventType(str, Enum):
    """Application event types."""

    # Execution events
    EXECUTION_STARTED = "execution.started"
    EXECUTION_COMPLETED = "execution.completed"
    EXECUTION_FAILED = "execution.failed"

    # Model gateway events
    MODEL_CALL_STARTED = "model.call_started"
    MODEL_CALL_COMPLETED = "model.call_completed"
    MODEL_CALL_FAILED = "model.call_failed"

    # Skill events
    SKILL_CREATED = "skill.created"
    SKILL_PUBLISHED = "skill.published"
    SKILL_INVOKED = "skill.invoked"

    # Agent events
    AGENT_MESSAGE = "agent.message"
    AGENT_TOOL_CALL = "agent.tool_call"


class Event:
    """An application event."""

    def __init__(
        self,
        event_type: EventType,
        tenant_id: UUID | None = None,
        data: dict[str, Any] | None = None,
    ):
        self.type = event_type
        self.tenant_id = tenant_id
        self.data = data or {}
        self.timestamp = datetime.now(timezone.utc)

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "tenant_id": str(self.tenant_id) if self.tenant_id else None,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
        }


# Type alias for event handlers
EventHandler = Callable[[Event], Coroutine[Any, Any, None]]


class EventBus:
    """Simple in-process event bus using async handlers."""

    def __init__(self):
        self._handlers: dict[EventType, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Register an async handler for an event type."""
        self._handlers[event_type].append(handler)

    async def publish(self, event: Event) -> None:
        """Publish an event to all registered handlers."""
        handlers = self._handlers.get(event.type, [])
        if not handlers:
            return
        tasks = [handler(event) for handler in handlers]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                logger.error("event_handler_error", event_type=event.type.value, error=str(result))


# Global event bus singleton
event_bus = EventBus()
