"""Core data model shared across every layer.

These are plain dataclasses with no behaviour that touches hardware or
subprocesses, so they are trivially testable and safe to pass between the
engine, the loot store, the reporter, and the UI.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum


class Band(str, Enum):
    GHZ_24 = "2.4GHz"
    GHZ_5 = "5GHz"
    UNKNOWN = "?"


class Encryption(str, Enum):
    OPEN = "OPEN"
    WEP = "WEP"
    WPA = "WPA"
    WPA2 = "WPA2"
    WPA3 = "WPA3"
    WPA2_WPA3 = "WPA2/WPA3"   # transition mode
    UNKNOWN = "UNKNOWN"


class AttackType(str, Enum):
    SCAN = "scan"
    PMKID = "pmkid"
    HANDSHAKE = "handshake"
    WPS_PIXIE = "wps_pixie"


class LootType(str, Enum):
    HANDSHAKE = "handshake"
    PMKID = "pmkid"


class LootStatus(str, Enum):
    PENDING = "pending"     # captured, not yet cracked
    CRACKED = "cracked"
    FAILED = "failed"       # crack attempt exhausted the wordlist


@dataclass
class Client:
    """A station seen associated with (or probing) an AP."""
    mac: str
    bssid: str | None = None
    signal: int | None = None
    last_seen: float = field(default_factory=time.time)


@dataclass
class Target:
    """A discovered access point and everything we know about it."""
    bssid: str
    essid: str | None = None
    channel: int | None = None
    band: Band = Band.UNKNOWN
    encryption: Encryption = Encryption.UNKNOWN
    signal: int | None = None          # dBm (negative; closer to 0 is stronger)
    wps: bool = False
    wps_locked: bool = False
    clients: list[Client] = field(default_factory=list)
    has_handshake: bool = False
    has_pmkid: bool = False
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)

    @property
    def client_count(self) -> int:
        return len(self.clients)

    @property
    def is_wpa3_only(self) -> bool:
        # WPA3-only (SAE) is not attackable in v1; transition mode (WPA2/WPA3)
        # still exposes a crackable WPA2 handshake, so it is NOT treated as
        # WPA3-only here.
        return self.encryption == Encryption.WPA3

    @property
    def is_crackable_wpa(self) -> bool:
        return self.encryption in (
            Encryption.WPA,
            Encryption.WPA2,
            Encryption.WPA2_WPA3,
        )


@dataclass
class AttackResult:
    """Outcome of a single attack module run against one target."""
    attack: AttackType
    bssid: str
    success: bool
    artifact: str | None = None     # path to capture / hash file produced
    detail: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class LootItem:
    """A captured credential artifact and its cracking status."""
    loot_type: LootType
    bssid: str
    essid: str | None
    source_path: str                 # original capture (pcapng/cap)
    hash_path: str | None = None     # hashcat 22000 file
    status: LootStatus = LootStatus.PENDING
    password: str | None = None
    created: float = field(default_factory=time.time)

    def key(self) -> str:
        """Stable identity used for de-duplication in the loot store."""
        return f"{self.loot_type.value}:{self.bssid.lower()}"
