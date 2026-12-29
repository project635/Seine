"""Scope guardrail tests - closed by default, opt-in by BSSID/ESSID, ALL."""
from seine.config import Scope
from seine.core.models import Target


def _t(bssid="AA:BB:CC:00:00:01", essid="HomeLab"):
    return Target(bssid=bssid, essid=essid)


def test_closed_scope_allows_nothing():
    assert Scope().allows(_t()) is False


def test_open_scope_allows_everything():
    assert Scope.open_scope().allows(_t()) is True


def test_bssid_opt_in(tmp_path):
    f = tmp_path / "scope.conf"
    f.write_text("AA:BB:CC:00:00:01\n")
    scope = Scope.from_file(str(f))
    assert scope.allows(_t(bssid="AA:BB:CC:00:00:01"))
    assert not scope.allows(_t(bssid="FF:FF:FF:FF:FF:FF"))


def test_essid_opt_in_case_insensitive(tmp_path):
    f = tmp_path / "scope.conf"
    f.write_text("# comment\nessid:MyLab\n")
    scope = Scope.from_file(str(f))
    assert scope.allows(_t(bssid="00:00:00:00:00:00", essid="mylab"))


def test_all_keyword(tmp_path):
    f = tmp_path / "scope.conf"
    f.write_text("ALL\n")
    assert Scope.from_file(str(f)).allows(_t())
