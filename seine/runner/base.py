"""Runner interface.

Every call to an external binary funnels through a Runner. That gives us one
place to handle timeouts, missing tools, and version drift across Kali builds -
and lets tests/sim swap in a fake with zero changes to the attack modules.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ProcResult:
    cmd: list[str]
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


class Runner(ABC):
    @abstractmethod
    def which(self, binary: str) -> str | None:
        """Absolute path to a binary, or None if unavailable."""

    @abstractmethod
    def run(self, cmd: list[str], timeout: int | None = None) -> ProcResult:
        """Run to completion and capture output."""

    @abstractmethod
    def spawn(
        self,
        cmd: list[str],
        duration: int,
        on_line: Callable[[str], None] | None = None,
    ) -> ProcResult:
        """Run a long-lived capture tool for `duration` seconds, then stop it.

        `on_line` receives each stdout line as it arrives (progress updates).
        """
