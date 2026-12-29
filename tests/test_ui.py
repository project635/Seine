"""Headless TUI tests via Textual's run_test() harness - no terminal needed.

Drives the Easy/Pro app with simulated keypresses against MockHAL + SimRunner
and asserts on the resulting session state.
"""
import asyncio

from seine.config import Config, Scope
from seine.core.session import Session
from seine.hal.mock import MockHAL
from seine.runner.sim import SimRunner
from seine.ui.app import SeineApp


def _session(tmp_path):
    return Session(MockHAL(), SimRunner(),
                   Config(workdir=str(tmp_path), simulate=True),
                   Scope.open_scope())


async def _wait_idle(app, pilot, timeout=5.0):
    """Wait until no background worker is running."""
    waited = 0.0
    while app._busy and waited < timeout:
        await asyncio.sleep(0.02)
        await pilot.pause()
        waited += 0.02
    await pilot.pause()


def _run(coro):
    asyncio.run(coro)


def test_starts_in_easy_mode(tmp_path):
    async def scenario():
        app = SeineApp(_session(tmp_path))
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.mode == "easy"
            assert app.query_one("#easy").display is True
            assert app.query_one("#pro").display is False
    _run(scenario())


def test_toggle_to_pro_mode(tmp_path):
    async def scenario():
        app = SeineApp(_session(tmp_path))
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p")
            assert app.mode == "pro"
            assert app.query_one("#pro").display is True
    _run(scenario())


def test_pro_scan_populates_targets(tmp_path):
    async def scenario():
        app = SeineApp(_session(tmp_path))
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p")
            await pilot.press("s")
            await _wait_idle(app, pilot)
            assert len(app._rows) == 6          # full sim environment
    _run(scenario())


def test_pro_manual_pmkid_on_selected_target(tmp_path):
    async def scenario():
        sess = _session(tmp_path)
        app = SeineApp(sess)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p")
            await pilot.press("s")
            await _wait_idle(app, pilot)
            # cursor defaults to row 0 = HomeLab-24 (WPA2)
            await pilot.press("1")              # manual PMKID
            await _wait_idle(app, pilot)
            loot = [l for l in sess.loot.items()
                    if l.bssid == "AA:BB:CC:00:00:01"]
            assert loot and loot[0].loot_type.value == "pmkid"
    _run(scenario())


def test_pro_policy_toggle_and_tuning(tmp_path):
    async def scenario():
        sess = _session(tmp_path)
        app = SeineApp(sess)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p")
            assert sess.policy[0].enabled is True
            await pilot.press("space")          # toggle step under cursor (0)
            assert sess.policy[0].enabled is False
            start = sess.config.deauth_bursts
            await pilot.press("w")               # +1 burst
            assert sess.config.deauth_bursts == start + 1
    _run(scenario())


def test_pro_reorder_policy(tmp_path):
    async def scenario():
        sess = _session(tmp_path)
        app = SeineApp(sess)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p")
            first = sess.policy[0].label
            await pilot.press("n")               # move step 0 down
            assert sess.policy[1].label == first
    _run(scenario())
