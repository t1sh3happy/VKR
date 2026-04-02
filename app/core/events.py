from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Callable, Coroutine, Any

logger = logging.getLogger(__name__)

EventHandler = Callable[..., Coroutine[Any, Any, None]]

class EventBus:

    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event: str, handler: EventHandler) -> None:
        self._subscribers[event].append(handler)
        logger.debug("Subscribed %s to event '%s'", handler.__name__, event)

    async def publish(self, event: str, **kwargs) -> None:
        handlers = self._subscribers.get(event, [])
        if not handlers:
            return
        tasks = [self._safe_call(h, **kwargs) for h in handlers]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _safe_call(self, handler: EventHandler, **kwargs) -> None:
        try:
            await handler(**kwargs)
        except Exception as e:
            logger.error(
                "EventBus: handler '%s' raised %s: %s",
                handler.__name__, type(e).__name__, e,
            )

event_bus = EventBus()

class Events:
    SURVEY_COMPLETED   = "survey_completed"
    ANOMALY_DETECTED   = "anomaly_detected"
    INCIDENT_CREATED   = "incident_created"
    INCIDENT_UPDATED   = "incident_updated"
    ROTATION_EXECUTED  = "rotation_executed"
    SLA_OVERDUE        = "sla_overdue"
