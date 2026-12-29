"""Loot store - add, de-dupe, status transitions, persistence."""
from seine.core.models import LootItem, LootStatus, LootType
from seine.loot.store import LootStore


def _hs(bssid="AA:BB:CC:00:00:01", status=LootStatus.PENDING):
    return LootItem(LootType.HANDSHAKE, bssid, "HomeLab", "x.cap", status=status)


def test_add_and_list(tmp_path):
    store = LootStore(str(tmp_path))
    assert store.add(_hs())
    assert len(store.items()) == 1
    assert len(store.pending()) == 1


def test_cracked_entry_not_downgraded(tmp_path):
    store = LootStore(str(tmp_path))
    store.add(_hs(status=LootStatus.CRACKED))
    # a later pending capture for the same target must not overwrite the win
    assert store.add(_hs(status=LootStatus.PENDING)) is False
    assert store.items()[0].status == LootStatus.CRACKED


def test_mark_cracked_and_persist(tmp_path):
    store = LootStore(str(tmp_path))
    item = _hs()
    store.add(item)
    store.mark_cracked(item.key(), "hunter2")
    # reload from disk -> state survived
    reloaded = LootStore(str(tmp_path))
    assert reloaded.cracked()[0].password == "hunter2"
