"""Seine command-line entrypoint.

Subcommands:
  doctor   check adapters + which attack tools are present
  run      headless Auto-Pwn over every in-scope target, then report
  ui       launch the Easy-mode TUI

Global flags wire the real stack or the simulation stack (--sim), set the
authorization scope, workdir, wordlist, and dry-run.
"""
from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .attacks.base import AttackContext
from .attacks.preflight import preflight
from .config import Config, Scope
from .core.events import Event, EventBus
from .core.session import Session
from .hal.base import Adapter
from .hal.mock import MockHAL
from .hal.real import RealHAL
from .runner.real import RealRunner
from .runner.sim import SimRunner


def _build(args) -> Session:
    config = Config(
        workdir=args.workdir,
        simulate=args.sim,
        dry_run=args.dry_run,
    )
    if args.wordlist:
        # An explicit single list turns off auto-merge.
        config.wordlist = args.wordlist
        config.merge_wordlists = False

    if args.sim:
        runner = SimRunner()
        hal = MockHAL()
    else:
        runner = RealRunner()
        hal = RealHAL(runner)

    if args.scope:
        scope = Scope.from_file(args.scope)
    elif args.all:
        scope = Scope.open_scope()
    else:
        scope = Scope()  # closed: nothing authorized until opted in

    events = EventBus()
    events.subscribe(lambda e: print(f"  {e.message}") if e.message else None)
    return Session(hal, runner, config, scope, events)


def _cmd_doctor(args) -> int:
    session = _build(args)
    print(f"Seine {__version__} - doctor ({'sim' if args.sim else 'real'})\n")
    adapters = session.hal.list_adapters()
    print("Adapters:")
    if not adapters:
        print("  (none found)")
    for a in adapters:
        print(f"  {a.name}: monitor={a.supports_monitor} "
              f"injection={a.supports_injection} 5GHz={a.supports_5ghz} "
              f"[{a.chipset or a.driver or '?'}]")
    placeholder = adapters[0] if adapters else Adapter(name="none")
    ctx = AttackContext(session.hal, session.runner, placeholder,
                        session.config, session.scope, session.events)
    report = preflight(ctx)
    print("\nTools:")
    for tool, present in sorted(report.tools.items()):
        print(f"  [{'x' if present else ' '}] {tool}")
    print("\nAttacks:")
    for name, ok in report.modules.items():
        gap = "" if ok else f" (missing: {', '.join(report.missing.get(name, []))})"
        print(f"  [{'x' if ok else ' '}] {name}{gap}")

    print("\nWordlists:")
    lists = session.available_wordlists()
    if lists:
        mode = "auto-merge (all)" if session.config.merge_wordlists else f"single: {session.config.wordlist}"
        print(f"  mode: {mode}")
        for w in lists:
            print(f"  - {w}")
    else:
        print(f"  (none discovered; default: {session.config.wordlist or 'none'})")
    return 0


def _cmd_run(args) -> int:
    session = _build(args)
    if session.select_adapter() is None:
        print("No wireless adapter available.", file=sys.stderr)
        return 2
    if not session.scope.allow_all and not (session.scope.bssids or session.scope.essids):
        print("Scope is empty - nothing is authorized. Pass --scope FILE or "
              "--all (own/authorized networks only).", file=sys.stderr)
        return 3
    summary = session.run()
    print(f"\nDone. {len(summary.in_scope)} target(s) attacked, "
          f"{len(summary.loot)} loot item(s), "
          f"{sum(1 for l in summary.loot if l.password)} cracked.")
    if summary.report_html:
        print(f"Report: {summary.report_html}")
    return 0


def _cmd_gui(args) -> int:
    session = _build(args)
    session.inspect()   # adapter + tool status for the dashboard (no monitor yet)
    if not args.sim and getattr(os, "geteuid", lambda: 0)() != 0:
        print("note: attacks need root - run `sudo seine gui` for live use.", file=sys.stderr)
    try:
        from .web.server import serve
    except Exception as exc:  # noqa: BLE001
        print(f"web GUI unavailable ({exc}). Install with: pip install 'fastapi' 'uvicorn[standard]'",
              file=sys.stderr)
        return 1
    url = f"http://{args.host}:{args.port}/"
    print(f"Seine GUI on {url}  (Ctrl-C to stop)")
    serve(session, host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


def _cmd_ui(args) -> int:
    session = _build(args)
    try:
        from .ui.app import launch
    except Exception as exc:  # noqa: BLE001
        print(f"TUI unavailable ({exc}). Install with: pip install textual",
              file=sys.stderr)
        return 1
    launch(session)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="seine", description=__doc__)
    parser.add_argument("--version", action="version", version=f"seine {__version__}")
    parser.add_argument("--sim", action="store_true",
                        help="simulation mode: no radio/binaries (demo + CI)")
    parser.add_argument("--dry-run", action="store_true",
                        help="plan attacks but never transmit")
    parser.add_argument("--scope", metavar="FILE", help="authorization scope file")
    parser.add_argument("--all", action="store_true",
                        help="authorize ALL targets (own/authorized networks only)")
    parser.add_argument("--workdir", default="./seine-session",
                        help="output dir for captures/loot/reports")
    parser.add_argument("--wordlist", help="override wordlist path for cracking")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="check adapters and attack tools")
    sub.add_parser("run", help="headless Auto-Pwn over in-scope targets")
    sub.add_parser("ui", help="launch the Easy/Pro TUI")
    gui = sub.add_parser("gui", help="launch the web GUI (desktop browser)")
    gui.add_argument("--host", default="127.0.0.1", help="bind address (localhost only by default)")
    gui.add_argument("--port", type=int, default=8765, help="port (default 8765)")
    gui.add_argument("--no-browser", action="store_true", help="don't auto-open the browser")

    args = parser.parse_args(argv)
    return {
        "doctor": _cmd_doctor,
        "run": _cmd_run,
        "ui": _cmd_ui,
        "gui": _cmd_gui,
    }[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
