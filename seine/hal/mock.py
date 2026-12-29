"""Mock HAL - scripted adapters, no hardware.

Pairs with SimRunner for `seine --sim` and for CI. Reports one fully-capable
adapter by default so the happy path runs; construct with your own list to
exercise "no injection" / "no 5GHz" warning paths.
"""
from __future__ import annotations

from .base import Adapter, WirelessHAL


class MockHAL(WirelessHAL):
    def __init__(self, adapters: list[Adapter] | None = None) -> None:
        self._adapters = adapters or [
            Adapter(
                name="wlan0",
                phy="phy0",
                driver="sim88xxau",
                chipset="Simulated RTL8812AU",
                supports_monitor=True,
                supports_injection=True,
                supports_5ghz=True,
            )
        ]
        self.channel: int | None = None

    def list_adapters(self) -> list[Adapter]:
        return list(self._adapters)

    def start_monitor(self, adapter: Adapter) -> Adapter:
        adapter.mode = "monitor"
        adapter.monitor_name = f"{adapter.name}mon"
        return adapter

    def stop_monitor(self, adapter: Adapter) -> Adapter:
        adapter.mode = "managed"
        adapter.monitor_name = None
        return adapter

    def set_channel(self, adapter: Adapter, channel: int) -> None:
        self.channel = channel

    def test_injection(self, adapter: Adapter) -> bool:
        return adapter.supports_injection
