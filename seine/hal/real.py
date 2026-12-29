"""Real HAL - drives the actual adapter via iw / airmon-ng / aireplay-ng.

NOTE: validated on Kali hardware, not in the cloud sandbox (no radio there).
Detection is best-effort and degrades gracefully: unknown capabilities are
reported False rather than raising.
"""
from __future__ import annotations

import re

from ..runner.base import Runner
from .base import Adapter, WirelessHAL


class RealHAL(WirelessHAL):
    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def list_adapters(self) -> list[Adapter]:
        adapters: list[Adapter] = []
        res = self.runner.run(["iw", "dev"])
        current: Adapter | None = None
        phy: str | None = None
        for line in res.stdout.splitlines():
            line = line.strip()
            if line.startswith("phy#"):
                phy = "phy" + line[4:]
            elif line.startswith("Interface "):
                if current:
                    adapters.append(current)
                current = Adapter(name=line.split(" ", 1)[1], phy=phy)
        if current:
            adapters.append(current)

        for adapter in adapters:
            self._enrich(adapter)
        return adapters

    def _enrich(self, adapter: Adapter) -> None:
        """Fill driver/chipset and capability flags."""
        if adapter.phy:
            info = self.runner.run(["iw", "phy", adapter.phy, "info"]).stdout
            adapter.supports_monitor = "* monitor" in info
            # crude 5GHz test: any channel number >= 5000 MHz listed
            adapter.supports_5ghz = bool(re.search(r"\b5\d{3} MHz", info))
        # driver via readlink of /sys is handled on-device; left best-effort
        adapter.supports_injection = adapter.supports_monitor  # confirmed later

    def start_monitor(self, adapter: Adapter) -> Adapter:
        # airmon-ng check kill removes NetworkManager/wpa_supplicant interference
        self.runner.run(["airmon-ng", "check", "kill"])
        self.runner.run(["airmon-ng", "start", adapter.name])
        # airmon-ng may rename (wlan0 -> wlan0mon) or keep the name in monitor mode
        monitor = f"{adapter.name}mon"
        if self._iface_exists(monitor):
            adapter.monitor_name = monitor
        else:
            adapter.monitor_name = adapter.name
        adapter.mode = "monitor"
        return adapter

    def stop_monitor(self, adapter: Adapter) -> Adapter:
        iface = adapter.monitor_name or adapter.name
        self.runner.run(["airmon-ng", "stop", iface])
        # bring managed networking back up for the user
        self.runner.run(["systemctl", "restart", "NetworkManager"])
        adapter.mode = "managed"
        adapter.monitor_name = None
        return adapter

    def set_channel(self, adapter: Adapter, channel: int) -> None:
        self.runner.run(["iw", "dev", adapter.iface, "set", "channel", str(channel)])

    def test_injection(self, adapter: Adapter) -> bool:
        res = self.runner.run(["aireplay-ng", "--test", adapter.iface], timeout=20)
        ok = "injection is working" in res.stdout.lower()
        adapter.supports_injection = ok
        return ok

    def _iface_exists(self, name: str) -> bool:
        return name in self.runner.run(["iw", "dev"]).stdout
