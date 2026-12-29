"""Preflight - check which external tools are present and which attacks are
therefore available. Lets Seine degrade gracefully instead of crashing when a
binary is missing on a given system.
"""
from __future__ import annotations

from dataclasses import dataclass

from .base import AttackContext
from .handshake import HandshakeModule
from .pmkid import PmkidModule
from .scan import ScanModule
from .wps import WpsModule

ALL_MODULES = [ScanModule, HandshakeModule, PmkidModule, WpsModule]


@dataclass
class PreflightReport:
    tools: dict[str, bool]            # binary -> present
    modules: dict[str, bool]          # module name -> runnable
    missing: dict[str, list[str]]     # module name -> missing binaries

    @property
    def can_scan(self) -> bool:
        return self.modules.get("scan", False)


def preflight(ctx: AttackContext) -> PreflightReport:
    tools: dict[str, bool] = {}
    modules: dict[str, bool] = {}
    missing: dict[str, list[str]] = {}

    for cls in ALL_MODULES:
        module = cls()
        gaps = module.missing_tools(ctx)
        for t in module.required_tools:
            tools[t] = ctx.runner.which(t) is not None
        modules[module.name] = not gaps
        if gaps:
            missing[module.name] = gaps

    return PreflightReport(tools=tools, modules=modules, missing=missing)
