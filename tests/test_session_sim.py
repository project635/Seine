"""End-to-end integration: a full simulated Auto-Pwn session with no hardware.

This is the empirical check that the whole pipeline - scan, filter, Auto-Pwn,
loot, convert, crack, report - wires together correctly.
"""
import os

from seine.config import Config, Scope
from seine.core.session import Session
from seine.hal.mock import MockHAL
from seine.runner.sim import SimRunner


def run_session(tmp_path):
    config = Config(workdir=str(tmp_path), simulate=True)
    session = Session(MockHAL(), SimRunner(), config, Scope.open_scope())
    assert session.select_adapter() is not None
    return session.run()


def test_full_sim_session(tmp_path):
    summary = run_session(tmp_path)
    # 6 APs in the sim environment; weak one filtered, so 5 in scope.
    assert len(summary.targets) == 6
    assert len(summary.in_scope) == 5


def test_sim_session_cracks_wpa2(tmp_path):
    summary = run_session(tmp_path)
    # three WPA2 APs -> three loot items, all cracked by the sim cracker.
    assert len(summary.loot) == 3
    assert all(l.password == "simpass123" for l in summary.loot)


def test_sim_session_writes_reports(tmp_path):
    summary = run_session(tmp_path)
    assert summary.report_json and os.path.exists(summary.report_json)
    assert summary.report_html and os.path.exists(summary.report_html)
