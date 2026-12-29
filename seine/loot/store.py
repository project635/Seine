"""The loot store.

Tracks captured handshakes/PMKIDs across a session, de-duplicates by target,
and persists to loot.json in the workdir. On the live USB that workdir lives
on the LUKS persistence partition, so loot is encrypted at rest.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict

from ..core.events import Event, EventBus, EventKind
from ..core.models import LootItem, LootStatus, LootType


class LootStore:
    def __init__(self, workdir: str, events: EventBus | None = None) -> None:
        self.dir = os.path.join(workdir, "loot")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "loot.json")
        self.events = events
        self._items: dict[str, LootItem] = {}
        self._load()

    # public API ---------------------------------------------------------
    def add(self, item: LootItem) -> bool:
        """Add loot. Returns False if a better/equal entry already exists."""
        existing = self._items.get(item.key())
        if existing and existing.status == LootStatus.CRACKED:
            return False  # never downgrade a cracked entry
        self._items[item.key()] = item
        self._save()
        if self.events:
            self.events.emit(Event(EventKind.LOOT_ADDED,
                                   f"{item.loot_type.value} {item.bssid} "
                                   f"({item.essid or '?'})",
                                   data={"bssid": item.bssid}))
        return True

    def mark_cracked(self, key: str, password: str) -> None:
        if key in self._items:
            self._items[key].status = LootStatus.CRACKED
            self._items[key].password = password
            self._save()

    def mark_failed(self, key: str) -> None:
        if key in self._items and self._items[key].status != LootStatus.CRACKED:
            self._items[key].status = LootStatus.FAILED
            self._save()

    def items(self) -> list[LootItem]:
        return list(self._items.values())

    def pending(self) -> list[LootItem]:
        return [i for i in self._items.values() if i.status == LootStatus.PENDING]

    def cracked(self) -> list[LootItem]:
        return [i for i in self._items.values() if i.status == LootStatus.CRACKED]

    # persistence --------------------------------------------------------
    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, OSError):
            return
        for raw in data:
            item = LootItem(
                loot_type=LootType(raw["loot_type"]),
                bssid=raw["bssid"],
                essid=raw.get("essid"),
                source_path=raw.get("source_path", ""),
                hash_path=raw.get("hash_path"),
                status=LootStatus(raw.get("status", "pending")),
                password=raw.get("password"),
                created=raw.get("created", 0.0),
            )
            self._items[item.key()] = item

    def _save(self) -> None:
        serializable = []
        for item in self._items.values():
            d = asdict(item)
            d["loot_type"] = item.loot_type.value
            d["status"] = item.status.value
            serializable.append(d)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(serializable, fh, indent=2)
