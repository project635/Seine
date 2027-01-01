"""FastAPI backend for the Seine web GUI.

Wraps one Session. REST endpoints map 1:1 to the session building blocks; a
WebSocket streams EventBus events live to the browser. Long operations run in a
threadpool guarded by a single lock, so the one radio is never driven
concurrently (same discipline as the TUI worker).

Security: the CLI binds this to 127.0.0.1 only - the attack console is never
exposed on the network.
"""
from __future__ import annotations

import asyncio
import os
import webbrowser
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from ..core.events import Event
from ..core.models import LootItem, Target
from ..core.session import Session

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


# ---- serialization -------------------------------------------------------
def target_dict(t: Target, session: Session) -> dict:
    loot = [l for l in session.loot.items() if l.bssid.lower() == t.bssid.lower()]
    password = next((l.password for l in loot if l.password), None)
    return {
        "bssid": t.bssid, "essid": t.essid, "channel": t.channel,
        "band": t.band.value, "encryption": t.encryption.value,
        "signal": t.signal, "clients": t.client_count, "wps": t.wps,
        "has_handshake": t.has_handshake, "has_pmkid": t.has_pmkid,
        "in_scope": session.scope.allows(t),
        "loot": ("cracked:" + password) if password else ("captured" if loot else ""),
    }


def loot_dict(l: LootItem) -> dict:
    return {"type": l.loot_type.value, "bssid": l.bssid, "essid": l.essid,
            "status": l.status.value, "password": l.password}


def state_dict(session: Session) -> dict:
    pre = session.preflight_report
    return {
        "adapter": _adapter_dict(session),
        "tools": pre.tools if pre else {},
        "modules": pre.modules if pre else {},
        "scope": session.scope.describe(),
        "targets": [target_dict(t, session) for t in session.targets],
        "loot": [loot_dict(l) for l in session.loot.items()],
        "policy": [{"label": s.label, "enabled": s.enabled} for s in session.policy],
        "config": {
            "deauth_bursts": session.config.deauth_bursts,
            "handshake_timeout": session.config.handshake_timeout,
            "pmkid_timeout": session.config.pmkid_timeout,
            "wps_timeout": session.config.wps_timeout,
            "dry_run": session.config.dry_run,
            "wordlist": session.config.wordlist,
            "merge_wordlists": session.config.merge_wordlists,
            "wordlists_available": session.available_wordlists(),
            "simulate": session.config.simulate,
        },
    }


def _adapter_dict(session: Session) -> dict | None:
    a = session.adapter
    if a is None:
        return None
    return {"name": a.name, "chipset": a.chipset or a.driver,
            "monitor": a.supports_monitor, "injection": a.supports_injection,
            "band5": a.supports_5ghz}


# ---- event hub (thread -> asyncio fan-out) -------------------------------
class EventHub:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queues: set[asyncio.Queue] = set()

    def on_event(self, ev: Event) -> None:
        if self.loop is None:
            return
        payload = {"kind": ev.kind.value, "message": ev.message,
                   "data": ev.data, "ts": ev.timestamp}
        for q in list(self.queues):
            try:
                self.loop.call_soon_threadsafe(q.put_nowait, payload)
            except Exception:  # noqa: BLE001
                pass


# ---- app factory ---------------------------------------------------------
def create_app(session: Session) -> FastAPI:
    hub = EventHub()
    session.events.subscribe(hub.on_event)
    run_lock = asyncio.Lock()   # serialize radio operations

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        hub.loop = asyncio.get_running_loop()
        yield

    app = FastAPI(title="Seine", docs_url=None, redoc_url=None, lifespan=lifespan)

    def _find(bssid: str) -> Target:
        for t in session.targets:
            if t.bssid.lower() == bssid.lower():
                return t
        raise HTTPException(404, f"unknown target {bssid}")

    async def _locked(fn, *args):
        """Run a blocking session op in a threadpool under the radio lock."""
        async with run_lock:
            return await run_in_threadpool(fn, *args)

    # ---- state ----
    @app.get("/api/state")
    async def get_state() -> dict:
        return state_dict(session)

    # ---- scanning / auto-pwn ----
    @app.post("/api/scan")
    async def scan() -> dict:
        def work():
            if not session.prepare():
                return
            session.scan_once()
        await _locked(work)
        return state_dict(session)

    @app.post("/api/run")
    async def run_all() -> dict:
        """Easy mode: scan + Auto-Pwn every in-scope target + crack (radio stays up)."""
        def work():
            if not session.prepare():
                return
            session.scan_once()
            for t in session.in_scope_targets():
                session.autopwn_target(t)
            if session.config.auto_crack:
                from ..crack.crack import Cracker
                Cracker(session.runner, session.config, session.events).crack_all(session.loot)
            session.generate_report()
        await _locked(work)
        return state_dict(session)

    @app.post("/api/autopwn/{bssid}")
    async def autopwn_one(bssid: str) -> dict:
        t = _find(bssid)

        def work():
            if session.prepare():
                session.autopwn_target(t)
        await _locked(work)
        return state_dict(session)

    @app.post("/api/attack/{bssid}/{name}")
    async def attack(bssid: str, name: str) -> dict:
        if name not in ("pmkid", "handshake", "wps"):
            raise HTTPException(400, "attack must be pmkid|handshake|wps")
        t = _find(bssid)

        def work():
            if session.prepare():
                session.attack_target(t, name)
        await _locked(work)
        return state_dict(session)

    @app.post("/api/deauth/{bssid}")
    async def deauth(bssid: str) -> dict:
        t = _find(bssid)

        def work():
            if session.prepare():
                session.manual_deauth(t)
        await _locked(work)
        return state_dict(session)

    @app.post("/api/crack/{bssid}")
    async def crack(bssid: str) -> dict:
        t = _find(bssid)

        def work():
            pending = [l for l in session.loot.pending()
                       if l.bssid.lower() == t.bssid.lower()]
            for item in pending:
                session.crack_item(item)
        await _locked(work)
        return state_dict(session)

    # ---- policy / config (Pro) ----
    @app.post("/api/policy")
    async def set_policy(body: dict) -> dict:
        order = body.get("order")          # list of labels, new order
        enabled = body.get("enabled", {})  # {label: bool}
        by_label = {s.label: s for s in session.policy}
        if order:
            try:
                session.policy[:] = [by_label[label] for label in order]
            except KeyError:
                raise HTTPException(400, "unknown policy label in order")
        for label, on in enabled.items():
            if label in by_label:
                by_label[label].enabled = bool(on)
        return state_dict(session)

    @app.post("/api/config")
    async def set_config(body: dict) -> dict:
        c = session.config
        for field, lo, hi in (("deauth_bursts", 1, 64),
                              ("handshake_timeout", 10, 600),
                              ("pmkid_timeout", 10, 600),
                              ("wps_timeout", 30, 1200)):
            if field in body:
                try:
                    setattr(c, field, max(lo, min(hi, int(body[field]))))
                except (TypeError, ValueError):
                    pass
        if "dry_run" in body:
            c.dry_run = bool(body["dry_run"])
        if "merge_wordlists" in body:
            c.merge_wordlists = bool(body["merge_wordlists"])
        if "wordlist" in body:
            # Selecting a specific list implies single mode; empty clears it.
            c.wordlist = body["wordlist"] or None
            if c.wordlist:
                c.merge_wordlists = False
        return state_dict(session)

    @app.post("/api/report")
    async def report() -> dict:
        if not session.targets:
            raise HTTPException(400, "nothing to report yet")
        j, h = await run_in_threadpool(session.generate_report)
        return {"json": j, "html": h}

    # ---- live events ----
    @app.websocket("/ws/events")
    async def ws_events(ws: WebSocket) -> None:
        await ws.accept()
        q: asyncio.Queue = asyncio.Queue()
        hub.queues.add(q)
        try:
            while True:
                payload = await q.get()
                await ws.send_json(payload)
        except WebSocketDisconnect:
            pass
        finally:
            hub.queues.discard(q)

    # ---- static SPA ----
    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def serve(session: Session, host: str = "127.0.0.1", port: int = 8765,
          open_browser: bool = True) -> None:
    import uvicorn
    app = create_app(session)
    if open_browser:
        try:
            webbrowser.open(f"http://{host}:{port}/")
        except Exception:  # noqa: BLE001
            pass
    uvicorn.run(app, host=host, port=port, log_level="warning")
