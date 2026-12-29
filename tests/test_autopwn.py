"""Auto-Pwn decision engine - policy, skips, loot creation. Uses MockHAL +
SimRunner so the full attack path runs with no hardware."""
import pytest

from seine.attacks.base import AttackContext
from seine.attacks.wps import WpsModule
from seine.config import Config, Scope
from seine.core.autopwn import AutoPwn, PolicyStep
from seine.core.events import EventBus
from seine.core.models import Encryption, Target
from seine.hal.mock import MockHAL
from seine.runner.sim import SimRunner


def build_ctx(tmp_path):
    hal = MockHAL()
    adapter = hal.list_adapters()[0]
    hal.start_monitor(adapter)
    config = Config(workdir=str(tmp_path), simulate=True)
    return AttackContext(hal, SimRunner(), adapter, config, Scope.open_scope(), EventBus())


def test_wpa3_only_is_skipped(tmp_path):
    ctx = build_ctx(tmp_path)
    t = Target(bssid="AA:BB:CC:00:00:04", essid="Secure", encryption=Encryption.WPA3)
    outcome = AutoPwn(ctx).run(t)
    assert outcome.skipped and "WPA3" in outcome.skipped
    assert not outcome.results


def test_open_network_is_skipped(tmp_path):
    ctx = build_ctx(tmp_path)
    t = Target(bssid="AA:BB:CC:00:00:05", essid="Free", encryption=Encryption.OPEN)
    outcome = AutoPwn(ctx).run(t)
    assert outcome.skipped is not None
    assert not outcome.loot


def test_wpa2_autopwn_captures_and_produces_loot(tmp_path):
    ctx = build_ctx(tmp_path)
    t = Target(bssid="AA:BB:CC:00:00:01", essid="HomeLab",
               channel=6, encryption=Encryption.WPA2)
    outcome = AutoPwn(ctx).run(t)
    assert outcome.succeeded
    assert len(outcome.loot) == 1          # stops at first win (PMKID)
    assert outcome.loot[0].hash_path       # converted to 22000


def test_dry_run_transmits_nothing(tmp_path):
    ctx = build_ctx(tmp_path)
    ctx.config.dry_run = True
    t = Target(bssid="AA:BB:CC:00:00:01", essid="HomeLab",
               channel=6, encryption=Encryption.WPA2)
    outcome = AutoPwn(ctx).run(t)
    assert not outcome.succeeded
    assert not outcome.loot


def test_wps_policy_recovers_psk_directly(tmp_path):
    ctx = build_ctx(tmp_path)
    t = Target(bssid="AA:BB:CC:00:00:03", essid="WPS-Lab",
               channel=1, encryption=Encryption.WPA2, wps=True)
    policy = [PolicyStep(WpsModule(), "WPS", lambda tgt: tgt.wps and not tgt.wps_locked)]
    outcome = AutoPwn(ctx, policy=policy).run(t)
    assert outcome.succeeded
    assert outcome.loot[0].password == "simpass123"
