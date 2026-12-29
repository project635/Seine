"""A tiny synchronous publish/subscribe bus.

The engine emits events; the UI (or a logger, or a test) subscribes. Keeping
it synchronous and dependency-free means the core never imports the UI and the
whole pipeline stays unit-testable by subscribing a list-appending callback.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable
import time


class EventKind(str, Enum):
    LOG = "log"
    TARGET_FOUND = "target_found"
    TARGET_UPDATED = "target_updated"
    ATTACK_STARTED = "attack_started"
    ATTACK_PROGRESS = "attack_progress"
    ATTACK_FINISHED = "attack_finished"
    LOOT_ADDED = "loot_added"
    CRACK_RESULT = "crack_result"


@dataclass
class Event:
    kind: EventKind
    message: str = ""
    data: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


class EventBus:
    """Fan-out to any number of subscribers. Subscriber exceptions are
    swallowed so a misbehaving UI widget can never crash the engine."""

    def __init__(self) -> None:
        self._subscribers: list[Callable[[Event], None]] = []

    def subscribe(self, callback: Callable[[Event], None]) -> None:
        self._subscribers.append(callback)

    def emit(self, event: Event) -> None:
        for cb in list(self._subscribers):
            try:
                cb(event)
            except Exception:  # noqa: BLE001 - UI errors must not kill attacks
                pass

    # convenience helpers -------------------------------------------------
    def log(self, message: str) -> None:
        self.emit(Event(EventKind.LOG, message))
