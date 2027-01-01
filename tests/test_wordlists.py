"""Wordlist discovery, resolution, and multi-list cracking.

Verifies the curated-first ordering, the trawl-curated.txt exclusion from the
merged set, path de-duplication, the merge/single resolve logic, and that the
cracker actually runs the resolved list set.
"""
import os

from seine.config import Config, Scope
from seine.core.session import Session
from seine.crack.crack import Cracker
from seine.crack.wordlists import discover_wordlists, resolve_wordlists
from seine.core.events import EventBus
from seine.hal.mock import MockHAL
from seine.runner.sim import SimRunner


def _mk(d, name, text="pw\n"):
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def test_discovery_order_and_curated_exclusion(tmp_path):
    baked = tmp_path / "opt"
    usb = tmp_path / "usb"
    _mk(str(baked), "trawl-base.txt")
    _mk(str(baked), "probable-10k.txt")
    _mk(str(baked), "trawl-curated.txt")       # derived merge - excluded
    _mk(str(usb), "my-extra.txt")

    found = discover_wordlists([str(baked), str(usb)])
    names = [os.path.basename(p) for p in found]
    # baked dir first (name-sorted), then usb; curated merge excluded
    assert names == ["probable-10k.txt", "trawl-base.txt", "my-extra.txt"]
    # include_merge brings the curated file back
    assert "trawl-curated.txt" in [
        os.path.basename(p) for p in discover_wordlists([str(baked)], include_merge=True)]


def test_discovery_dedupes_by_realpath(tmp_path):
    d = tmp_path / "d"
    _mk(str(d), "a.txt")
    found = discover_wordlists([str(d), str(d)])   # same dir twice
    assert len(found) == 1


def test_resolve_merge_then_fallback(tmp_path):
    baked = tmp_path / "opt"
    _mk(str(baked), "trawl-base.txt")
    cfg = Config(wordlist_dirs=[str(baked)], wordlist="/fallback.txt",
                 merge_wordlists=True)
    # merge finds the list
    assert [os.path.basename(p) for p in resolve_wordlists(cfg)] == ["trawl-base.txt"]
    # merge on, but nothing discovered -> single fallback
    cfg2 = Config(wordlist_dirs=[str(tmp_path / "empty")], wordlist="/fallback.txt",
                  merge_wordlists=True)
    assert resolve_wordlists(cfg2) == ["/fallback.txt"]
    # single mode -> just the configured wordlist, ignoring discovery
    cfg3 = Config(wordlist_dirs=[str(baked)], wordlist="/only.txt",
                  merge_wordlists=False)
    assert resolve_wordlists(cfg3) == ["/only.txt"]


def test_cracker_runs_resolved_set(tmp_path):
    baked = tmp_path / "opt"
    _mk(str(baked), "trawl-base.txt")
    _mk(str(baked), "probable-10k.txt")
    workdir = tmp_path / "work"
    cfg = Config(workdir=str(workdir), simulate=True,
                 wordlist_dirs=[str(baked)], merge_wordlists=True)
    session = Session(MockHAL(), SimRunner(), cfg, Scope.open_scope())
    session.run()
    item = session.loot.items()[0]
    cracker = Cracker(SimRunner(), cfg, EventBus())
    cracker.crack(item, session.loot)
    names = [os.path.basename(w) for w in cracker.wordlists]
    assert names == ["probable-10k.txt", "trawl-base.txt"]


def test_available_wordlists_helper(tmp_path):
    baked = tmp_path / "opt"
    _mk(str(baked), "trawl-base.txt")
    cfg = Config(workdir=str(tmp_path / "w"), simulate=True,
                 wordlist_dirs=[str(baked)])
    session = Session(MockHAL(), SimRunner(), cfg, Scope.open_scope())
    assert [os.path.basename(p) for p in session.available_wordlists()] == ["trawl-base.txt"]
