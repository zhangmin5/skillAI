"""Tests for src.core.events — Event bus system."""

import asyncio
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.core.events import Event, EventBus, EventType


# ── Event tests ───────────────────────────────────────────────


def test_event_creation():
    data = {"key": "value"}
    evt = Event(EventType.EXECUTION_STARTED, data=data)
    assert evt.type == EventType.EXECUTION_STARTED
    assert evt.data == data
    assert evt.tenant_id is None
    assert evt.timestamp is not None


def test_event_creation_with_tenant():
    tid = uuid4()
    evt = Event(EventType.MODEL_CALL_COMPLETED, tenant_id=tid, data={"model": "gpt-4o"})
    assert evt.tenant_id == tid
    assert evt.data["model"] == "gpt-4o"


def test_event_to_dict():
    tid = uuid4()
    evt = Event(EventType.EXECUTION_FAILED, tenant_id=tid, data={"error": "boom"})
    d = evt.to_dict()
    assert d["type"] == "execution.failed"
    assert d["tenant_id"] == str(tid)
    assert d["data"] == {"error": "boom"}
    assert "timestamp" in d
    # timestamp should be an ISO-format string
    assert d["timestamp"].endswith("+00:00") or "T" in d["timestamp"]


def test_event_to_dict_no_tenant():
    evt = Event(EventType.SKILL_CREATED)
    d = evt.to_dict()
    assert d["tenant_id"] is None
    assert d["data"] == {}


# ── EventBus tests ────────────────────────────────────────────


def test_event_bus_subscribe_and_emit():
    bus = EventBus()
    received = []

    async def handler(event: Event):
        received.append(event)

    bus.subscribe(EventType.AGENT_MESSAGE, handler)
    evt = Event(EventType.AGENT_MESSAGE, data={"msg": "hello"})
    asyncio.run(bus.publish(evt))

    assert len(received) == 1
    assert received[0].data["msg"] == "hello"


def test_event_bus_unsubscribe():
    """After clearing handlers, published events should not trigger callbacks."""
    bus = EventBus()
    received = []

    async def handler(event: Event):
        received.append(event)

    bus.subscribe(EventType.SKILL_INVOKED, handler)
    # Simulate unsubscribe by clearing the handlers list
    bus._handlers[EventType.SKILL_INVOKED].clear()

    evt = Event(EventType.SKILL_INVOKED)
    asyncio.run(bus.publish(evt))
    assert len(received) == 0


def test_event_bus_no_handlers_no_error():
    """Publishing an event with no subscribers should not raise."""
    bus = EventBus()
    evt = Event(EventType.EXECUTION_STARTED)
    asyncio.run(bus.publish(evt))
    # No assertion needed — just ensure no exception


@pytest.mark.asyncio
async def test_event_bus_async_handler():
    """Async handlers work correctly with the event bus."""
    bus = EventBus()
    results = []

    async def slow_handler(event: Event):
        await asyncio.sleep(0.01)
        results.append(event.data.get("val"))

    bus.subscribe(EventType.MODEL_CALL_STARTED, slow_handler)
    evt = Event(EventType.MODEL_CALL_STARTED, data={"val": 42})
    await bus.publish(evt)
    assert results == [42]


def test_event_bus_multiple_handlers():
    """Multiple handlers for the same event type all get called."""
    bus = EventBus()
    call_log = []

    async def handler_a(event: Event):
        call_log.append("a")

    async def handler_b(event: Event):
        call_log.append("b")

    bus.subscribe(EventType.SKILL_PUBLISHED, handler_a)
    bus.subscribe(EventType.SKILL_PUBLISHED, handler_b)

    evt = Event(EventType.SKILL_PUBLISHED)
    asyncio.run(bus.publish(evt))
    assert len(call_log) == 2
    assert "a" in call_log
    assert "b" in call_log


def test_event_bus_handler_exception_does_not_crash():
    """A failing handler should not prevent other handlers from running."""
    bus = EventBus()
    call_log = []

    async def bad_handler(event: Event):
        raise RuntimeError("oh no")

    async def good_handler(event: Event):
        call_log.append("good")

    bus.subscribe(EventType.EXECUTION_COMPLETED, bad_handler)
    bus.subscribe(EventType.EXECUTION_COMPLETED, good_handler)

    evt = Event(EventType.EXECUTION_COMPLETED)
    asyncio.run(bus.publish(evt))
    assert "good" in call_log
