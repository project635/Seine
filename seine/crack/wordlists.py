"""Wordlist discovery and resolution.

Seine can crack against a single wordlist or auto-merge several. Lists are
discovered across a priority-ordered set of directories (config.wordlist_dirs):

  1. /opt/seine/wordlists   - curated lists baked into the live ISO (read-only)
  2. /mnt/seine-wordlists   - a plain data partition on the USB (drop-in from
                              any OS; auto-mounted at boot by the live image)
  3. /var/lib/seine/wordlists - user lists kept on encrypted persistence

Discovery preserves that order (highest-hit-rate curated lists lead), and within
a directory sorts by name. `trawl-curated.txt` is treated specially: it is a
pre-merged convenience list (base+wild+extra folded together) used as the
single-file DEFAULT, so it is excluded from the merged "all" set to avoid
running its own constituents twice.

hashcat (-a 0) accepts multiple dictionaries on one command line and reads them
in order, so merging needs no temp file and the curated-first priority is kept.
"""
from __future__ import annotations

import os

# Derived/merged convenience list - used as the single default, never folded
# into the "all" set (its contents are already covered by the individual lists).
CURATED_MERGE_NAME = "trawl-curated.txt"

_EXTS = (".txt", ".lst")


def discover_wordlists(dirs: list[str], *, include_merge: bool = False) -> list[str]:
    """Existing wordlist files across `dirs`, in priority order, de-duplicated.

    Order: directory order first (curated before USB before persistence), then
    name order within each directory. Real paths are de-duplicated so the same
    file reached via two dirs (or symlinks) is only run once.
    `trawl-curated.txt` is skipped unless include_merge=True.
    """
    found: list[str] = []
    seen: set[str] = set()
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for name in names:
            if not name.lower().endswith(_EXTS):
                continue
            if name == CURATED_MERGE_NAME and not include_merge:
                continue
            path = os.path.join(d, name)
            if not os.path.isfile(path):
                continue
            real = os.path.realpath(path)
            if real in seen:
                continue
            seen.add(real)
            found.append(path)
    return found


def resolve_wordlists(config) -> list[str]:
    """The ordered wordlist set the cracker should run for this config.

    - merge_wordlists (default): every discovered individual list, curated-first.
      Falls back to the single `config.wordlist` if discovery finds nothing
      (e.g. a plain Kali box with only rockyou).
    - else: just `config.wordlist` (the default curated merge, or a Pro-picked
      single list).
    """
    if getattr(config, "merge_wordlists", True):
        found = discover_wordlists(config.wordlist_dirs)
        if found:
            return found
    if config.wordlist:
        return [config.wordlist]
    # last resort: whatever discovery can find, merge list included
    return discover_wordlists(config.wordlist_dirs, include_merge=True)
