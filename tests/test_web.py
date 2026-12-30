"""Web GUI backend tests - exercise every endpoint + the WebSocket against
MockHAL + SimRunner. No browser, no radio."""
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from seine.config import Config, Scope  # noqa: E402
from seine.core.session import Session  # noqa: E402
from seine.hal.mock import MockHAL  # noqa: E402
from seine.runner.sim import SimRunner  # noqa: E402
from seine.web.server import create_app  # noqa: E402


def _client(tmp_path):
    session = Session(MockHAL(), SimRunner(),
                      Config(workdir=str(tmp_path), simulate=True),
                      Scope.open_scope())
    session.inspect()
    return TestClient(create_app(session)), session


def test_state_shows_adapter_and_tools(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        s = client.get("/api/state").json()
    assert s["adapter"]["injection"] is True
    assert s["tools"]["airodump-ng"] is True
    assert s["policy"][0]["label"].startswith("PMKID")


def test_scan_then_run(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        s = client.post("/api/scan").json()
        assert len(s["targets"]) == 6
        s = client.post("/api/run").json()
        cracked = [l for l in s["loot"] if l["password"]]
        assert len(cracked) == 3


def test_manual_attack_on_target(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        client.post("/api/scan")
        r = client.post("/api/attack/AA:BB:CC:00:00:01/pmkid").json()
        loot = [l for l in r["loot"] if l["bssid"] == "AA:BB:CC:00:00:01"]
        assert loot and loot[0]["type"] == "pmkid"


def test_bad_attack_name_rejected(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        client.post("/api/scan")
        r = client.post("/api/attack/AA:BB:CC:00:00:01/bogus")
        assert r.status_code == 400


def test_policy_toggle_and_reorder(tmp_path):
    client, session = _client(tmp_path)
    with client:
        first = session.policy[0].label
        r = client.post("/api/policy", json={"enabled": {first: False}}).json()
        assert r["policy"][0]["enabled"] is False
        labels = [s["label"] for s in r["policy"]]
        r = client.post("/api/policy", json={"order": labels[::-1]}).json()
        assert [s["label"] for s in r["policy"]] == labels[::-1]


def test_config_update(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        r = client.post("/api/config", json={"deauth_bursts": 9, "dry_run": True,
                                             "wordlist": "/tmp/wl.txt"}).json()
        assert r["config"]["deauth_bursts"] == 9
        assert r["config"]["dry_run"] is True
        assert r["config"]["wordlist"] == "/tmp/wl.txt"


def test_websocket_streams_events(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        with client.websocket_connect("/ws/events") as ws:
            client.post("/api/scan")
            got = None
            for _ in range(50):
                msg = ws.receive_json()
                if msg.get("kind") == "target_found":
                    got = msg
                    break
            assert got is not None and got["data"].get("bssid")


def test_index_served(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        r = client.get("/")
        assert r.status_code == 200 and "Seine" in r.text
