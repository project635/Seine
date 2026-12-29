"""Radio scheduler.

One adapter cannot channel-hop for scanning and sit locked on a target at the
same time. The scheduler serializes access: acquiring a channel lock pauses
other radio use until released. v1 is single-adapter; a dual-adapter strategy
can subclass this later without touching the attacks.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from ..hal.base import Adapter, WirelessHAL


class RadioScheduler:
    def __init__(self, hal: WirelessHAL, adapter: Adapter) -> None:
        self.hal = hal
        self.adapter = adapter
        self._lock = threading.Lock()

    @contextmanager
    def locked_to(self, channel: int | None):
        """Exclusive use of the radio, optionally pinned to a channel."""
        with self._lock:
            if channel is not None:
                self.hal.set_channel(self.adapter, channel)
            yield self.adapter
