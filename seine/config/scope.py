"""Authorization scope - the safety guardrail.

Seine refuses to attack any target not covered by the scope. The default is a
*closed* scope (nothing allowed) so the tool fails safe: you must explicitly
opt a network in, or pass ALL for open testing on networks you own/are
authorized to test. Dry-run plans attacks without ever transmitting.

Scope file format (one entry per line, '#' comments allowed):
    ALL                      # authorize everything (use with care)
    AA:BB:CC:DD:EE:FF        # a BSSID
    essid:MyHomeNetwork      # an ESSID (case-insensitive)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class Scope:
    allow_all: bool = False
    bssids: set[str] = field(default_factory=set)        # lower-case
    essids: set[str] = field(default_factory=set)        # lower-case

    @classmethod
    def open_scope(cls) -> "Scope":
        """Authorize everything. Caller is asserting authorization."""
        return cls(allow_all=True)

    @classmethod
    def from_file(cls, path: str) -> "Scope":
        scope = cls()
        with open(path, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.upper() == "ALL":
                    scope.allow_all = True
                elif line.lower().startswith("essid:"):
                    scope.essids.add(line.split(":", 1)[1].strip().lower())
                else:
                    scope.bssids.add(line.lower())
        return scope

    def allows(self, target) -> bool:
        """Is this Target authorized for attack?"""
        if self.allow_all:
            return True
        if target.bssid and target.bssid.lower() in self.bssids:
            return True
        if target.essid and target.essid.lower() in self.essids:
            return True
        return False

    def describe(self) -> str:
        if self.allow_all:
            return "ALL (open - authorized testing only)"
        n = len(self.bssids) + len(self.essids)
        return f"{n} authorized target(s)" if n else "EMPTY (nothing authorized)"
