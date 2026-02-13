from __future__ import annotations

from collections import defaultdict
from threading import RLock
from typing import Any, Callable

EventHandler = Callable[[Any], None]


class EventBus:
    """Simple in-process publish/subscribe event bus."""

    def __init__(self) -> None:
        self._subs: dict[str, list[EventHandler]] = defaultdict(list)
        self._lock = RLock()

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        with self._lock:
            self._subs[event_name].append(handler)

    def publish(self, event_name: str, payload: Any) -> None:
        with self._lock:
            handlers = list(self._subs.get(event_name, []))
        for handler in handlers:
            handler(payload)
