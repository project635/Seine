"""Wireless hardware abstraction.

All radio access goes through a WirelessHAL. The real implementation shells
out to iw/airmon-ng; the mock returns scripted adapters so every layer above
is testable with no hardware.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Adapter:
    name: str                         # e.g. wlan0
    phy: str | None = None            # e.g. phy0
    driver: str | None = None
    chipset: str | None = None
    supports_monitor: bool = False
    supports_injection: bool = False
    supports_5ghz: bool = False
    mode: str = "managed"             # managed | monitor
    monitor_name: str | None = None   # interface name once in monitor mode

    @property
    def iface(self) -> str:
        """Interface to hand to capture tools (monitor name if active)."""
        return self.monitor_name or self.name


class WirelessHAL(ABC):
    @abstractmethod
    def list_adapters(self) -> list[Adapter]:
        ...

    @abstractmethod
    def start_monitor(self, adapter: Adapter) -> Adapter:
        """Put the adapter into monitor mode; return the updated Adapter."""

    @abstractmethod
    def stop_monitor(self, adapter: Adapter) -> Adapter:
        """Restore managed mode and return the updated Adapter."""

    @abstractmethod
    def set_channel(self, adapter: Adapter, channel: int) -> None:
        ...

    @abstractmethod
    def test_injection(self, adapter: Adapter) -> bool:
        """Whether packet injection works (aireplay-ng --test)."""
