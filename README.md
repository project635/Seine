# Seine

Guided WiFi auditing and cracking tool — part of the **Trawl** pentesting
toolkit. Seine is a cleaner, more automated take on `wifite`/`airgeddon`: it
orchestrates the proven wireless toolchain (aircrack-ng suite, hcxtools,
reaver, hashcat) behind a one-key **Auto-Pwn** flow, a live dashboard, and an
**Easy/Pro** split — and it ships as its own standalone bootable USB.

> **Authorized use only.** Seine is for testing networks you own or have
> explicit written permission to test. It is *closed by default*: no target is
> attacked unless you opt it in via an authorization scope (or pass `--all` to
> assert authorization for everything in range).

## Status

v1 is in build. **Phase 1 (core engine) is implemented, runs, and is tested**
end-to-end in simulation (no radio required for development/CI).

| Area | State |
|------|-------|
| Core engine, Auto-Pwn, loot, crack, report | ✅ built + tested (24 tests) |
| Attack modules: scan, handshake, PMKID, WPS Pixie-Dust | ✅ built (sim-verified; hardware verification pending) |
| Easy-mode TUI (one-key Auto-Pwn) | ✅ built |
| Pro-mode TUI (manual control, policy editor, tuning, manual crack) | ✅ built + tested (headless) |
| Web GUI (Easy+Pro in a browser, FastAPI + live WebSocket) | ✅ built + tested (headless) |
| Simulation mode (`--sim`) for demos + CI | ✅ |
| Phase 2 — standalone single binary (PyInstaller) | ✅ built + smoke-tested |
| Phase 2 — `.deb` package (deps wired) | ✅ built + verified |
| Phase 3 — live ISO config + LUKS persistence helper | ✅ config tree + scripts ready (ISO bake on your Kali box) |
| Evil Twin / captive portal, WPA3/SAE attacks | ⏭ v2 (deferred by design) |

## Install (dev)

```bash
pip install -e .[dev]
```

## Usage

```bash
# See adapters + which attack tools are present
seine doctor

# Try the whole pipeline with NO hardware (fake radio environment)
seine --sim --all run
seine --sim ui            # the TUI - press p to toggle Easy <-> Pro
seine --sim gui           # the web GUI - opens a browser (localhost only)

# Real run (on Kali, root, injection-capable adapter):
sudo seine --scope packaging/iso/../../seine/config/scope.conf.example run
sudo seine --all ui       # authorize everything in range (your networks only)

# Plan without transmitting:
sudo seine --all --dry-run run
```

### Interfaces

Three front-ends drive the same engine:

- **TUI** (`seine ui`) — press **`p`** to toggle Easy ⟷ Pro. Easy: `r` runs
  Auto-Pwn over every in-scope target, `e` exports a report. Pro: arrows select
  a target; `s` scan, `a` auto-pwn it, `1`/`2`/`3` run PMKID/handshake/WPS, `x`
  deauth, `c` crack, `j`/`u` move the policy cursor, `space` toggle a step,
  `m`/`n` reorder, `w`/`z` deauth bursts, `t`/`g` handshake timeout, `y`
  dry-run, `e` export. Works with no desktop (and on the auto-boot ISO).
- **Web GUI** (`seine gui`) — same Easy + Pro features in the browser with a
  live WebSocket dashboard. Binds `127.0.0.1` only. **Needs the Kali desktop**
  (a browser); run with `sudo` for live attacks. `--port`, `--no-browser`.
- **CLI** (`seine run`) — headless one-shot Auto-Pwn, no UI.

### Authorization scope
Copy `seine/config/scope.conf.example` to `scope.conf` and list the BSSIDs /
ESSIDs you are authorized to test (or `ALL`). Pass it with `--scope scope.conf`.

## How it works

Seine is an **orchestrator**, not a reimplementation — it owns the engine and
UX and shells out to the real tools. The Auto-Pwn engine picks the cheapest
viable path per target (PMKID → handshake → WPS), validates the capture,
converts to hashcat-22000, and hands it to the cracker. All hardware access
sits behind a HAL with a mock backend, so the whole pipeline is testable with
no radio.

See `docs/ARCHITECTURE.md` for the full design.

## Standalone packages

Seine ships three ways beyond the Trawl USB:

- **Single binary** — `packaging/binary/build-binary.sh` produces one
  self-contained `seine` executable (bundles Python + Textual/Rich) that runs
  on any Linux with no Python install. The system wireless tools must be
  present; `seine doctor` reports any gaps.
- **`.deb`** — `packaging/deb/build-deb.sh` builds `seine_<ver>_all.deb`, which
  declares the wireless toolchain as apt dependencies: `sudo apt install
  ./seine_*.deb`.
- **Live ISO** — `packaging/iso/` holds a reviewable `live-build` config tree;
  `build-iso.sh` bakes a Kali-based live image that boots straight into Seine,
  installs the `.deb` above, and supports LUKS-encrypted persistence for loot
  (`setup-persistence.sh` + `PERSISTENCE.md`). Build on a Kali host as root —
  not on CI.

## Repository

`project635/Seine`
