"""Parsers for external-tool output.

Kept separate from the attack modules so they can be unit-tested against
captured fixtures with no hardware. The airodump-ng CSV parser is the main
one; WPS and handshake checks are simpler line scans.
"""
from __future__ import annotations

from ..core.models import Band, Client, Encryption, Target


def _channel_to_band(channel: int | None) -> Band:
    if channel is None:
        return Band.UNKNOWN
    return Band.GHZ_5 if channel > 14 else Band.GHZ_24


def _parse_privacy(privacy: str, auth: str) -> Encryption:
    """Map airodump Privacy/Authentication columns to our Encryption enum."""
    p = privacy.upper().replace(".", " ").split()
    has = lambda tok: any(tok in part for part in p)  # noqa: E731
    if has("WPA3") and has("WPA2"):
        return Encryption.WPA2_WPA3
    if has("WPA3") or "SAE" in auth.upper():
        return Encryption.WPA3
    if has("WPA2"):
        return Encryption.WPA2
    if has("WPA"):
        return Encryption.WPA
    if has("WEP"):
        return Encryption.WEP
    if has("OPN") or has("OPEN"):
        return Encryption.OPEN
    return Encryption.UNKNOWN


def _to_int(value: str) -> int | None:
    value = value.strip()
    try:
        return int(value)
    except ValueError:
        return None


def parse_airodump_csv(text: str) -> tuple[list[Target], list[Client]]:
    """Parse an airodump-ng ``-w prefix --output-format csv`` dump.

    The file has two CSV sections separated by a blank line: access points
    first, then stations. Returns (targets, clients); callers merge clients
    onto their targets.
    """
    targets: list[Target] = []
    clients: list[Client] = []

    lines = text.splitlines()
    section = 0  # 0 = APs, 1 = stations
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("BSSID,"):
            section = 0
            continue
        if line.startswith("Station MAC,"):
            section = 1
            continue

        cols = [c.strip() for c in line.split(",")]
        if section == 0:
            if len(cols) < 14 or not _looks_like_mac(cols[0]):
                continue
            channel = _to_int(cols[3])
            target = Target(
                bssid=cols[0],
                channel=channel,
                band=_channel_to_band(channel),
                encryption=_parse_privacy(cols[5], cols[7]),
                signal=_to_int(cols[8]),
                essid=cols[13] or None,
            )
            targets.append(target)
        else:
            if len(cols) < 6 or not _looks_like_mac(cols[0]):
                continue
            assoc = cols[5] if _looks_like_mac(cols[5]) else None
            clients.append(
                Client(mac=cols[0], bssid=assoc, signal=_to_int(cols[3]))
            )

    return targets, clients


def merge_clients(targets: list[Target], clients: list[Client]) -> None:
    """Attach each associated station to its AP (mutates targets in place)."""
    by_bssid = {t.bssid.lower(): t for t in targets}
    for client in clients:
        if client.bssid and client.bssid.lower() in by_bssid:
            by_bssid[client.bssid.lower()].clients.append(client)


def handshake_in_output(text: str) -> bool:
    """True if aircrack-ng / cowpatty output confirms a valid 4-way handshake."""
    lowered = text.lower()
    return ("1 handshake" in lowered
            or "valid handshake" in lowered
            or "wpa (1 handshake)" in lowered)


def wps_psk_in_output(text: str) -> str | None:
    """Extract the WPA PSK from reaver/bully output, if present."""
    for line in text.splitlines():
        low = line.lower()
        if "wpa psk" in low or "psk:" in low or "ap ssid" in low and "psk" in low:
            if ":" in line:
                candidate = line.split(":", 1)[1].strip().strip("'\"")
                if candidate:
                    return candidate
    return None


def _looks_like_mac(token: str) -> bool:
    parts = token.split(":")
    return len(parts) == 6 and all(len(p) == 2 for p in parts)
