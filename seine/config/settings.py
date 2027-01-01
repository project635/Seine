"""Runtime settings for a Seine session.

Defaults are chosen to be sane on a Kali live boot. Nothing here reaches out
to hardware; it is just a typed bag of knobs the engine and attacks read.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


# Single-file default, first existing wins. The curated merge (baked into the
# Seine live ISO) leads; rockyou is only a fallback for a plain Kali box.
_DEFAULT_WORDLISTS = [
    "/opt/seine/wordlists/trawl-curated.txt",
    "/usr/share/wordlists/rockyou.txt",
    "/usr/share/wordlists/rockyou.txt.gz",
    "/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt",
]

# Directories searched for wordlists, in priority order (curated -> USB drop-in
# -> encrypted persistence). See crack/wordlists.py.
_DEFAULT_WORDLIST_DIRS = [
    "/opt/seine/wordlists",            # curated, baked into the ISO (read-only)
    "/mnt/seine-wordlists",            # plain USB data partition root (drop-in)
    "/mnt/seine-wordlists/wordlists",  # ...or its wordlists/ subfolder
    "/var/lib/seine/wordlists",        # user lists on encrypted persistence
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
    wordlist_dirs: list[str] = field(default_factory=lambda: list(_DEFAULT_WORDLIST_DIRS))
    merge_wordlists: bool = True          # True: crack against every discovered
                                          #   list (curated-first). False: use
                                          #   just `wordlist` (Pro single-pick).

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
