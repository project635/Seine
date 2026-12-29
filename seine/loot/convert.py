"""Capture -> hashcat 22000 conversion.

PMKID captures arrive already converted; handshake .cap files are run through
hcxpcapngtool here so everything the cracker sees is a uniform 22000 hash.
"""
from __future__ import annotations

import os

from ..runner.base import Runner


def to_22000(runner: Runner, capture_path: str) -> str | None:
    """Convert a .cap/.pcapng to a .22000 hash file. Returns the path or None."""
    if not capture_path or not os.path.exists(capture_path):
        return None
    out = os.path.splitext(capture_path)[0] + ".22000"
    res = runner.run(["hcxpcapngtool", "-o", out, capture_path], timeout=60)
    if res.ok and os.path.exists(out) and os.path.getsize(out) > 0:
        return out
    return None
