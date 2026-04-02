import asyncio
import pytest
from app.core.events import EventBus

@pytest.fixture
def bus():
    return EventBus()

class TestEventBus:
    async def test_subscriber_called(self, bus):
        called = []

        async def handler(**kwargs):
            called.append(kwargs)

        bus.subscribe("test_event", handler)
        await bus.publish("test_event", data="hello")
        assert len(called) == 1
        assert called[0]["data"] == "hello"

    async def test_multiple_subscribers(self, bus):
        results = []

        async def h1(**kw): results.append("h1")
        async def h2(**kw): results.append("h2")

        bus.subscribe("ev", h1)
        bus.subscribe("ev", h2)
        await bus.publish("ev")
        assert sorted(results) == ["h1", "h2"]

    async def test_no_subscribers_no_error(self, bus):

        await bus.publish("nonexistent_event", x=1)

    async def test_handler_error_does_not_stop_others(self, bus):
        results = []

        async def bad_handler(**kw):
            raise RuntimeError("Ошибка обработчика")

        async def good_handler(**kw):
            results.append("good")

        bus.subscribe("ev", bad_handler)
        bus.subscribe("ev", good_handler)
        await bus.publish("ev")
        assert "good" in results

    async def test_cascade_events(self, bus):
        received = []

        async def on_first(**kw):
            await bus.publish("second_event", value=42)

        async def on_second(value, **kw):
            received.append(value)

        bus.subscribe("first_event", on_first)
        bus.subscribe("second_event", on_second)
        await bus.publish("first_event")

        await asyncio.sleep(0)
        assert 42 in received
