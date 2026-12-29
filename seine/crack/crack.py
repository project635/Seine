"""Cracking layer.

Takes PENDING loot and runs it against the configured wordlist, preferring
hashcat (GPU, mode 22000) and falling back to aircrack-ng for raw .cap files.
Converts handshake captures to 22000 first so hashcat handles both PMKID and
handshake loot uniformly.
"""
from __future__ import annotations

import os
import re

from ..config import Config
from ..core.events import Event, EventBus, EventKind
from ..core.models import LootItem, LootStatus, LootType
from ..loot.convert import to_22000
from ..loot.store import LootStore
from ..runner.base import Runner

# hashcat potfile / stdout line: <hash>:<plain>
_POT_RE = re.compile(r":([^:\r\n]+)\s*$")
_AIRCRACK_RE = re.compile(r"KEY FOUND!\s*\[\s*(.+?)\s*\]")


class Cracker:
    def __init__(self, runner: Runner, config: Config, events: EventBus) -> None:
        self.runner = runner
        self.config = config
        self.events = events
        self.wordlist: str | None = config.wordlist

    def crack_all(self, store: LootStore) -> None:
        for item in store.pending():
            self.crack(item, store)

    def crack(self, item: LootItem, store: LootStore,
              wordlist: str | None = None) -> str | None:
        # Explicit wordlist (Pro mode) wins; else config; else a sim placeholder.
        wordlist = (wordlist or self.config.wordlist
                    or ("sim-wordlist" if self.config.simulate else None))
        if not wordlist:
            self.events.emit(Event(EventKind.LOG,
                                   "no wordlist configured - skipping crack"))
            return None
        self.wordlist = wordlist

        hash_path = item.hash_path
        if not hash_path and item.loot_type == LootType.HANDSHAKE:
            hash_path = to_22000(self.runner, item.source_path)
            item.hash_path = hash_path

        password = None
        if hash_path:
            password = self._hashcat(hash_path)
        if not password and item.source_path.endswith(".cap"):
            password = self._aircrack(item.source_path)

        if password:
            store.mark_cracked(item.key(), password)
            self.events.emit(Event(EventKind.CRACK_RESULT,
                                   f"CRACKED {item.bssid}: {password}",
                                   data={"bssid": item.bssid, "password": password}))
        else:
            store.mark_failed(item.key())
            self.events.emit(Event(EventKind.CRACK_RESULT,
                                   f"not cracked: {item.bssid}"))
        return password

    def _hashcat(self, hash_path: str) -> str | None:
        res = self.runner.run(
            ["hashcat", "-m", "22000", "-a", "0", hash_path, self.wordlist],
            timeout=None,
        )
        if not res.stdout.strip():
            res = self.runner.run(
                ["hashcat", "-m", "22000", "-a", "0", hash_path, self.wordlist,
                 "--show"],
                timeout=None,
            )
        for line in res.stdout.splitlines():
            m = _POT_RE.search(line)
            if m and ":" in line:
                return m.group(1)
        return None

    def _aircrack(self, cap_path: str) -> str | None:
        res = self.runner.run(
            ["aircrack-ng", "-w", self.wordlist, "-b", "", cap_path],
            timeout=None,
        )
        m = _AIRCRACK_RE.search(res.stdout)
        return m.group(1) if m else None
