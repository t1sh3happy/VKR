import asyncio
import pytest
from app.core.events import EventBus

@pytest.fixture
def bus():
    return EventBus()

async def test_subscriber_called(bus):
    called = []
    async def h(**kw): called.append(kw)
    bus.subscribe("ev", h)
    await bus.publish("ev", x=1)
    assert called == [{"x": 1}]

async def test_multiple_subscribers(bus):
    log = []
    async def h1(**kw): log.append("h1")
    async def h2(**kw): log.append("h2")
    bus.subscribe("ev", h1)
    bus.subscribe("ev", h2)
    await bus.publish("ev")
    assert sorted(log) == ["h1", "h2"]

async def test_no_subscribers_no_error(bus):
    await bus.publish("nonexistent")

async def test_handler_error_isolated(bus):
    log = []
    async def bad(**kw): raise RuntimeError("crash")
    async def good(**kw): log.append("ok")
    bus.subscribe("ev", bad)
    bus.subscribe("ev", good)
    await bus.publish("ev")
    assert "ok" in log

async def test_cascade_events(bus):
    received = []
    async def on_first(**kw):
        await bus.publish("second", val=42)
    async def on_second(val, **kw):
        received.append(val)
    bus.subscribe("first", on_first)
    bus.subscribe("second", on_second)
    await bus.publish("first")
    await asyncio.sleep(0)
    assert 42 in received
