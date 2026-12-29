"""Target discovery via airodump-ng.

Runs a timed sweep writing a CSV, then parses it into Target/Client objects.
Not a per-target 'attack' (it ignores the target arg); the session calls
`discover()` directly.
"""
from __future__ import annotations

import glob
import os
import time

from ..core.events import Event, EventKind
from ..core.models import AttackResult, AttackType, Target
from ..runner.parsers import merge_clients, parse_airodump_csv
from .base import Attack, AttackContext


class ScanModule(Attack):
    name = "scan"
    required_tools = ("airodump-ng",)

    def discover(self, ctx: AttackContext, duration: int | None = None) -> list[Target]:
        duration = duration or ctx.config.scan_duration
        prefix = os.path.join(ctx.config.ensure_workdir(), f"scan-{int(time.time())}")
        ctx.events.emit(Event(EventKind.ATTACK_STARTED,
                              f"Scanning for {duration}s on {ctx.adapter.iface}"))

        cmd = [
            "airodump-ng",
            "--band", "abg",                 # 2.4 + 5 GHz
            "--output-format", "csv",
            "-w", prefix,
            ctx.adapter.iface,
        ]
        ctx.runner.spawn(cmd, duration,
                         on_line=lambda ln: ctx.events.emit(
                             Event(EventKind.ATTACK_PROGRESS, ln)))

        targets = self._read_latest_csv(prefix)
        for t in targets:
            ctx.events.emit(Event(EventKind.TARGET_FOUND,
                                  f"{t.essid or '<hidden>'} [{t.bssid}] "
                                  f"{t.encryption.value} ch{t.channel} {t.signal}dBm",
                                  data={"bssid": t.bssid}))
        ctx.events.emit(Event(EventKind.ATTACK_FINISHED,
                              f"Scan complete: {len(targets)} AP(s)"))
        return targets

    def _read_latest_csv(self, prefix: str) -> list[Target]:
        matches = sorted(glob.glob(f"{prefix}*.csv"))
        if not matches:
            return []
        with open(matches[-1], "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        targets, clients = parse_airodump_csv(text)
        merge_clients(targets, clients)
        return targets

    def run(self, ctx: AttackContext, target: Target) -> AttackResult:  # pragma: no cover
        # Scan is not a per-target attack; expose a no-op for interface symmetry.
        return AttackResult(AttackType.SCAN, target.bssid, success=False,
                            detail="scan is invoked via discover()")
