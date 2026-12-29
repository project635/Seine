"""Parser tests run against a real airodump CSV fixture - no hardware."""
import os

from seine.core.models import Band, Encryption
from seine.runner.parsers import (
    handshake_in_output, merge_clients, parse_airodump_csv, wps_psk_in_output,
)

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "airodump-01.csv")


def _load():
    with open(FIXTURE, encoding="utf-8") as fh:
        return parse_airodump_csv(fh.read())


def test_parses_all_access_points():
    targets, _ = _load()
    assert len(targets) == 3
    assert {t.bssid for t in targets} == {
        "AA:BB:CC:00:00:01", "AA:BB:CC:00:00:04", "AA:BB:CC:00:00:05",
    }


def test_encryption_and_band_mapping():
    targets, _ = _load()
    by_bssid = {t.bssid: t for t in targets}
    assert by_bssid["AA:BB:CC:00:00:01"].encryption == Encryption.WPA2
    assert by_bssid["AA:BB:CC:00:00:04"].encryption == Encryption.WPA3
    assert by_bssid["AA:BB:CC:00:00:05"].encryption == Encryption.OPEN
    assert by_bssid["AA:BB:CC:00:00:04"].band == Band.GHZ_5
    assert by_bssid["AA:BB:CC:00:00:01"].band == Band.GHZ_24


def test_clients_merge_onto_their_ap():
    targets, clients = _load()
    merge_clients(targets, clients)
    home = next(t for t in targets if t.bssid == "AA:BB:CC:00:00:01")
    assert home.client_count == 1


def test_handshake_detection():
    assert handshake_in_output("WPA (1 handshake)")
    assert not handshake_in_output("WPA (0 handshake)")


def test_wps_psk_extraction():
    assert wps_psk_in_output("[+] WPA PSK: 'secretpass'") == "secretpass"
    assert wps_psk_in_output("nothing here") is None
