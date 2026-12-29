"""Simulation runner - a fake radio environment.

Lets the entire pipeline (scan -> Auto-Pwn -> capture -> convert -> crack ->
report) run end-to-end on any machine with no wireless hardware and no attack
binaries installed. Used for development, demos (`seine --sim`), and CI.

It writes the same artifact files the real tools would (csv dumps, .cap,
.pcapng, .22000) so the real parsing/loot code paths are exercised, not
bypassed.
"""
from __future__ import annotations

import os
import re
from typing import Callable

from .base import Runner, ProcResult

SIM_PASSWORD = "simpass123"

# Known wireless binaries - reported "present" so preflight passes in sim.
_KNOWN_BINARIES = {
    "iw", "ip", "airmon-ng", "airodump-ng", "aireplay-ng", "aircrack-ng",
    "hcxdumptool", "hcxpcapngtool", "reaver", "bully", "cowpatty",
    "hashcat", "john", "wash",
}

# A small fake network environment (airodump CSV AP + station sections).
SIM_AIRODUMP_CSV = """\
BSSID, First time seen, Last time seen, channel, Speed, Privacy, Cipher, Authentication, Power, # beacons, # IV, LAN IP, ID-length, ESSID, Key

AA:BB:CC:00:00:01, 2026-12-28 16:00:00, 2026-12-28 16:05:00, 6, 130, WPA2, CCMP, PSK, -45, 220, 0, 0.0.0.0, 9, HomeLab-24,
AA:BB:CC:00:00:02, 2026-12-28 16:00:00, 2026-12-28 16:05:00, 11, 130, WPA2, CCMP, PSK, -52, 180, 0, 0.0.0.0, 8, TestAP-PMKID,
AA:BB:CC:00:00:03, 2026-12-28 16:00:00, 2026-12-28 16:05:00, 1, 130, WPA2, CCMP, PSK, -58, 160, 0, 0.0.0.0, 7, WPS-Lab,
AA:BB:CC:00:00:04, 2026-12-28 16:00:00, 2026-12-28 16:05:00, 36, 866, WPA3, CCMP, SAE, -60, 90, 0, 0.0.0.0, 9, Secure-5G,
AA:BB:CC:00:00:05, 2026-12-28 16:00:00, 2026-12-28 16:05:00, 3, 54, OPN, , , -55, 70, 0, 0.0.0.0, 9, FreeWiFi-Cafe,
AA:BB:CC:00:00:06, 2026-12-28 16:00:00, 2026-12-28 16:05:00, 9, 130, WPA2, CCMP, PSK, -82, 40, 0, 0.0.0.0, 11, FarAway-Weak,

Station MAC, First time seen, Last time seen, Power, # packets, BSSID, Probed ESSIDs

11:22:33:44:55:01, 2026-12-28 16:00:00, 2026-12-28 16:05:00, -48, 140, AA:BB:CC:00:00:01,
11:22:33:44:55:02, 2026-12-28 16:00:00, 2026-12-28 16:05:00, -60, 90, AA:BB:CC:00:00:03,
"""


def _basename(cmd: list[str]) -> str:
    return os.path.basename(cmd[0]) if cmd else ""


def _arg_after(cmd: list[str], flags: tuple[str, ...]) -> str | None:
    for i, token in enumerate(cmd):
        if token in flags and i + 1 < len(cmd):
            return cmd[i + 1]
    return None


class SimRunner(Runner):
    """Deterministic fake. Recognizes each wrapped tool and fabricates
    plausible output + artifact files."""

    def which(self, binary: str) -> str | None:
        return f"/usr/sbin/{binary}" if binary in _KNOWN_BINARIES else None

    def run(self, cmd: list[str], timeout: int | None = None) -> ProcResult:
        return self._dispatch(cmd)

    def spawn(self, cmd, duration, on_line: Callable[[str], None] | None = None) -> ProcResult:
        if on_line:
            on_line(f"[sim] running {_basename(cmd)} for ~{duration}s")
        return self._dispatch(cmd)

    # ------------------------------------------------------------------
    def _dispatch(self, cmd: list[str]) -> ProcResult:
        tool = _basename(cmd)
        if tool == "airodump-ng":
            return self._airodump(cmd)
        if tool == "aireplay-ng":
            return ProcResult(cmd, 0, "Sending 64 directed DeAuth (code 7)...")
        if tool == "hcxdumptool":
            return self._write_file(cmd, ("-o", "-w"), b"\x0a\x0d\x0d\x0asim-pcapng",
                                    "PMKID captured (sim)")
        if tool == "hcxpcapngtool":
            out = _arg_after(cmd, ("-o",))
            if out:
                self._write(out, f"WPA*02*deadbeef*{SIM_PASSWORD_HASH()}\n")
            return ProcResult(cmd, 0, "1 PMKID written (sim)")
        if tool in ("reaver", "bully"):
            return ProcResult(cmd, 0,
                              f"[+] WPS PIN: '12345670'\n[+] WPA PSK: '{SIM_PASSWORD}'\n"
                              f"[+] AP SSID: 'WPS-Lab'")
        if tool == "cowpatty":
            return ProcResult(cmd, 0, "Collected all necessary data... 1 handshake")
        if tool == "aircrack-ng":
            return self._aircrack(cmd)
        if tool == "hashcat":
            return ProcResult(cmd, 0, f"deadbeef:{SIM_PASSWORD}\nStatus...Cracked")
        return ProcResult(cmd, 0, "")

    def _airodump(self, cmd: list[str]) -> ProcResult:
        prefix = _arg_after(cmd, ("-w",))
        if not prefix:
            return ProcResult(cmd, 0, "")
        if "csv" in " ".join(cmd):
            # discovery sweep -> write the CSV our parser reads
            self._write(f"{prefix}-01.csv", SIM_AIRODUMP_CSV)
        else:
            # targeted capture -> write a fake .cap containing a handshake
            self._write_bytes(f"{prefix}-01.cap", b"SIMCAP-handshake")
        return ProcResult(cmd, 0, "")

    def _aircrack(self, cmd: list[str]) -> ProcResult:
        # Two uses: verifying a handshake, or cracking with a wordlist (-w).
        if _arg_after(cmd, ("-w",)):
            return ProcResult(cmd, 0, f"KEY FOUND! [ {SIM_PASSWORD} ]")
        return ProcResult(cmd, 0, "WPA (1 handshake)\n  AA:BB:CC:00:00:01")

    def _write_file(self, cmd, flags, data: bytes, msg: str) -> ProcResult:
        out = _arg_after(cmd, flags)
        if out:
            self._write_bytes(out, data)
        return ProcResult(cmd, 0, msg)

    @staticmethod
    def _write(path: str, text: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    @staticmethod
    def _write_bytes(path: str, data: bytes) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)


def SIM_PASSWORD_HASH() -> str:  # noqa: N802 - tiny helper, kept readable
    return "a1b2c3d4e5f6"
