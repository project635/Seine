"""Runtime settings for a Seine session.

Defaults are chosen to be sane on a Kali live boot. Nothing here reaches out
to hardware; it is just a typed bag of knobs the engine and attacks read.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


# Common wordlist locations on Kali, first existing one wins.
_DEFAULT_WORDLISTS = [
    "/usr/share/wordlists/rockyou.txt",
    "/usr/share/wordlists/rockyou.txt.gz",
    "/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt",
]


def _first_existing(paths: list[str]) -> str | None:
    for p in paths:
        if os.path.exists(p):
            return p
    return None


@dataclass
class Config:
    # I/O
    workdir: str = "./seine-session"      # captures, loot, reports live here
    wordlist: str | None = field(default_factory=lambda: _first_existing(_DEFAULT_WORDLISTS))

    # Behaviour
    simulate: bool = False                # sim mode: no real radio / binaries
    dry_run: bool = False                 # plan attacks but never transmit
    auto_crack: bool = True               # hand loot to the cracker automatically

    # Timing (seconds)
    scan_duration: int = 20               # per scan sweep
    pmkid_timeout: int = 30
    handshake_timeout: int = 60
    wps_timeout: int = 180
    deauth_bursts: int = 4                # aireplay deauth packets per burst

    # Target selection for Auto-Pwn batch runs
    min_signal: int = -75                 # ignore APs weaker than this (dBm)

    def ensure_workdir(self) -> str:
        os.makedirs(self.workdir, exist_ok=True)
        return self.workdir
