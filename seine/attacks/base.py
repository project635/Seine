"""Attack base class + shared context.

Every attack takes the same AttackContext and returns an AttackResult, so the
Auto-Pwn engine can treat them uniformly and new attacks drop in without
touching the engine.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..config import Config, Scope
from ..core.events import EventBus
from ..core.models import AttackResult, Target
from ..hal.base import Adapter, WirelessHAL
from ..runner.base import Runner


@dataclass
class AttackContext:
    hal: WirelessHAL
    runner: Runner
    adapter: Adapter
    config: Config
    scope: Scope
    events: EventBus

    def capture_path(self, *parts: str) -> str:
        path = os.path.join(self.config.ensure_workdir(), "captures", *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path


class Attack(ABC):
    name: str = "attack"
    #: external binaries this attack needs present to run
    required_tools: tuple[str, ...] = ()

    def available(self, ctx: AttackContext) -> bool:
        return all(ctx.runner.which(t) for t in self.required_tools)

    def missing_tools(self, ctx: AttackContext) -> list[str]:
        return [t for t in self.required_tools if not ctx.runner.which(t)]

    @abstractmethod
    def run(self, ctx: AttackContext, target: Target) -> AttackResult:
        ...
