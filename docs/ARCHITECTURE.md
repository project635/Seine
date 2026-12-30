# Seine — Architecture

## Guiding principles

- **Orchestrator, not reimplementation.** Seine wraps the proven binaries
  (airodump-ng/aireplay-ng/aircrack-ng, hcxdumptool/hcxpcapngtool,
  reaver/bully, hashcat/john). It owns the engine and the UX, not the crypto.
- **Testable without a radio.** All hardware access is behind a HAL with a mock
  backend, and all external-tool calls go through a Runner with a simulation
  backend. The engine, loot handling, conversion, cracking, and reporting are
  fully unit-tested and CI-able with no adapter.
- **Easy/Pro is a UI concern only.** Same engine underneath.
- **Degrade gracefully.** A missing wrapped tool disables that module with a
  clear message instead of crashing (see preflight).
- **Fail safe.** Scope is closed by default; nothing is attacked unless opted in.

## Layers

| Layer | Package | Responsibility |
|-------|---------|----------------|
| UI | `seine.ui` | Textual TUI - Easy (one-key Auto-Pwn) + Pro (manual control, policy editor, tuning, manual crack), toggled with `p`; CLI in `__main__` |
| Web | `seine.web` | FastAPI backend (REST + WebSocket) wrapping the same Session + a no-build SPA (`static/`); Easy+Pro in a browser, localhost-bound, `seine gui` |
| Core | `seine.core` | models, event bus, radio scheduler, Auto-Pwn engine, session |
| Attacks | `seine.attacks` | scan, handshake, pmkid, wps + preflight |
| HAL | `seine.hal` | adapter detect, monitor mode, channel, injection test (real + mock) |
| Runner | `seine.runner` | the single subprocess choke point + output parsers (real + sim) |
| Loot | `seine.loot` | capture store, 22000 conversion, de-dupe, status, persistence |
| Crack | `seine.crack` | hashcat / aircrack handoff |
| Report | `seine.report` | per-session JSON + dark-mode-aware HTML |
| Config | `seine.config` | runtime settings + authorization scope |

## Auto-Pwn decision engine

Given a target, pick the best path and stop at the first success:

```
1. WPA3-only (SAE)          -> skip, flagged unsupported in v1
2. not crackable + no WPS   -> skip (OPEN; WEP intentionally unsupported)
3. PMKID                    -> clientless, fast, no deauth   [tried first]
4. Handshake                -> deauth-driven 4-way capture
5. WPS Pixie-Dust           -> if WPS advertised and unlocked
```

The policy is an ordered list of `(attack, predicate)` pairs — data, not
control flow — so Pro mode can reorder or disable steps.

## Radio scheduler

One adapter cannot channel-hop (scan) and sit locked on a target at once. The
scheduler serializes radio access. **Consequence on a single adapter:** live
scanning pauses during an active attack. Dual-adapter support (one scans, one
attacks) can subclass the scheduler later without touching the attacks.

## Testability model

- `hal.MockHAL` returns scripted adapters.
- `runner.SimRunner` fabricates a small fake network environment and writes the
  same artifact files the real tools would (csv/cap/pcapng/22000), so the real
  parse/convert/crack code paths run — not stubs.
- `seine --sim` wires both, giving a full no-hardware demo and the CI smoke
  test. 24 unit/integration tests cover parsers, scope, loot, Auto-Pwn policy,
  and a full simulated session.

## Easy / Pro modes

Both modes are the same `SeineApp` driving the same `Session`; `p` toggles
between them. The split is purely presentational — the engine is identical.

- **Easy** calls `Session.run()` (full sweep) on a worker thread.
- **Pro** calls the session building blocks directly against the selected
  target: `prepare`, `scan_once`, `attack_target(name)`, `autopwn_target`,
  `manual_deauth`, `crack_item`, `generate_report`. The Auto-Pwn policy is a
  live-editable `list[PolicyStep]` on the session (reorder / enable-disable),
  and attack tuning mutates the shared `Config`. The UI is verified headlessly
  with Textual's `run_test()` pilot (see `tests/test_ui.py`).

### Web GUI (`seine.web`)

The browser GUI is a third front-end over the identical `Session`, so it adds
no attack logic. `server.py` exposes REST endpoints that map 1:1 to the
building blocks plus `WS /ws/events` that streams the `EventBus` live (a thread
-> asyncio hub forwards events to every connected socket). Blocking operations
run in a threadpool under a single `asyncio.Lock`, so the one radio is never
driven concurrently - the same discipline as the TUI worker. The frontend
(`static/`) is dependency-free vanilla JS/CSS (no build step), dark-mode by
default. It is localhost-bound and desktop-only (needs a browser); it does not
run on the headless auto-boot path, which stays on the TUI. Verified with
FastAPI's `TestClient` against MockHAL + SimRunner, WebSocket included
(`tests/test_web.py`).

## Build phases

1. **Core app** (this repo) — the Python tool; runs inside Trawl's Kali too.
2. **Standalone packages** — a PyInstaller single binary
   (`packaging/binary/`) and a `.deb` that declares the wireless stack as deps
   (`packaging/deb/`). Both built + verified.
3. **Standalone ISO** — Kali `live-build` image that boots into Seine Easy mode
   with LUKS-encrypted persistence for loot, installing the Phase 2 `.deb`. The
   config is a reviewable `config/` tree (package lists, install + autostart
   hooks, includes); `build-iso.sh` overlays it and runs the build,
   `setup-persistence.sh` creates the encrypted loot volume (`packaging/iso/`).
   The ISO bake runs only on a Kali host (root + live-build), not in CI.

## Design decisions (locked in review)

- Base image: **Kali** (driver/firmware breadth is non-negotiable for WiFi).
- Persistence: **LUKS-encrypted** (loot is sensitive; encrypted at rest).
- Boot: straight into **Seine Easy mode**, drop-to-shell escape.
- The plain Python tool stays a first-class deliverable; the ISO wraps it.
- **Evil Twin / captive portal** and **WPA3/SAE attacks**: deferred to v2.
- **WEP**: cut.

## Known limitations / untested-here

- Hardware (injection-capable adapter) required for real attacks; RF behaviour
  can only be verified on the Trawl hardware, not in CI/sandbox.
- WPA3/SAE is detected and flagged, not attacked (v1).
- WPS capability isn't parsed from the scan yet (needs `wash`/airodump WPS
  column) — WPS attacks run when a target is flagged `wps`; wiring detection
  into scan is a small follow-up.
- The ISO build can't run on hosted CI (needs a Kali host + root).

## Implementation note vs. the review sketch

The engine is **synchronous** with the TUI running the session on a worker
thread, rather than a fully async core. This is simpler and more robust for
subprocess orchestration in v1; the layering leaves an async core as a drop-in
later change if the dashboard needs finer-grained concurrency.
