"""Seine TUI - Easy and Pro modes in one app (toggle with `p`).

Easy mode:  one-key Auto-Pwn over every in-scope target (press `r`).
Pro mode:   a target list + action side-panel for full manual control -
            run individual attacks on the selected target, manual deauth,
            edit the Auto-Pwn policy (order/enable), tune attack parameters,
            crack a target's loot, and export a report on demand.

Both modes drive the same Session; long operations run on a worker thread so
the UI stays responsive. Everything is keyboard-driven and verified headlessly
with Textual's run_test() harness.
"""
from __future__ import annotations

import os

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, Header, RichLog, Static

from ..core.events import Event, EventKind
from ..core.session import Session

_COLUMNS = ("ESSID", "BSSID", "Enc", "Ch", "Sig", "Cl", "Loot")

EASY_HELP = "EASY  |  r run Auto-Pwn   y dry-run   e export   p Pro mode   q quit"
PRO_HELP = ("PRO  |  arrows select   s scan   a auto   1 pmkid 2 handshake 3 wps   "
            "x deauth   c crack   l wordlist   j/u policy  space toggle  m/n move   "
            "w/z bursts  t/g timeout   y dry-run  e export  p Easy  q quit")


class SeineApp(App):
    CSS = """
    #easy, #pro { height: 1fr; }
    #easy-targets, #pro-targets { width: 60%; }
    #pro-side { width: 40%; border-left: solid $panel; }
    #detail, #policy, #tuning { border-bottom: solid $panel; padding: 0 1; }
    #help { height: 1; color: $accent; }
    #log { height: 12; border-top: solid $panel; }
    """

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session
        self.session.events.subscribe(self._event_from_worker)
        self.mode = "easy"
        self._busy = False
        self._rows: list = []            # targets in table display order
        self.policy_cursor = 0

    # ------------------------------------------------------------------ UI
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(id="body"):
            with Horizontal(id="easy"):
                yield DataTable(id="easy-targets")
            with Horizontal(id="pro"):
                yield DataTable(id="pro-targets")
                with Vertical(id="pro-side"):
                    yield Static(id="detail")
                    yield Static(id="policy")
                    yield Static(id="tuning")
            yield Static(EASY_HELP, id="help")
            yield RichLog(id="log", highlight=True, markup=True)
        yield Footer()

    def on_mount(self) -> None:
        for tid in ("#easy-targets", "#pro-targets"):
            t = self.query_one(tid, DataTable)
            t.add_columns(*_COLUMNS)
            t.cursor_type = "row"
        self._apply_mode()
        self._refresh_panels()
        self._log(f"Seine ready. Scope: {self.session.scope.describe()}. "
                  f"[b]r[/b] = Auto-Pwn, [b]p[/b] = Pro mode.")

    # --------------------------------------------------------------- keys
    def on_key(self, event) -> None:
        key = event.key
        if key == "q":
            self.exit(); return
        if key == "p":
            self.mode = "pro" if self.mode == "easy" else "easy"
            self._apply_mode(); return
        if key == "y":
            self.session.config.dry_run = not self.session.config.dry_run
            self._log(f"dry-run = {self.session.config.dry_run}"); self._refresh_panels()
            return
        if key == "e":
            self._bg(self._do_export); return

        if self.mode == "easy":
            if key == "r":
                self._bg(self._do_run_all)
            return

        # ---- Pro-mode keys ----
        if key == "s":
            self._bg(self._do_scan)
        elif key == "a":
            self._bg(lambda: self._do_target(self.session.autopwn_target))
        elif key == "1":
            self._bg(lambda: self._do_attack("pmkid"))
        elif key == "2":
            self._bg(lambda: self._do_attack("handshake"))
        elif key == "3":
            self._bg(lambda: self._do_attack("wps"))
        elif key == "x":
            self._bg(lambda: self._do_target(self.session.manual_deauth))
        elif key == "c":
            self._bg(self._do_crack_selected)
        elif key == "l":
            self._cycle_wordlist()
        elif key in ("j", "u"):
            self._move_policy_cursor(1 if key == "j" else -1)
        elif key == "space":
            self._toggle_policy_step()
        elif key in ("m", "n"):
            self._reorder_policy(-1 if key == "m" else 1)
        elif key in ("w", "z"):
            self._tune("deauth_bursts", 1 if key == "w" else -1, lo=1, hi=64)
        elif key in ("t", "g"):
            self._tune("handshake_timeout", 10 if key == "t" else -10, lo=10, hi=600)

    # --------------------------------------------------------- operations
    def _do_run_all(self) -> None:
        summary = self.session.run()
        self.call_from_thread(self._set_rows, summary.targets)

    def _do_scan(self) -> None:
        if not self.session.prepare():
            return
        targets = self.session.scan_once()
        self.call_from_thread(self._set_rows, targets)

    def _do_target(self, fn) -> None:
        target = self._selected_target()
        if target is None:
            self._log("no target selected"); return
        if not self.session.prepare():
            return
        fn(target)

    def _do_attack(self, name: str) -> None:
        target = self._selected_target()
        if target is None:
            self._log("no target selected"); return
        if not self.session.prepare():
            return
        self.session.attack_target(target, name)

    def _do_crack_selected(self) -> None:
        target = self._selected_target()
        if target is None:
            self._log("no target selected"); return
        pending = [l for l in self.session.loot.pending()
                   if l.bssid.lower() == target.bssid.lower()]
        if not pending:
            self._log("no pending loot for this target - capture first"); return
        for item in pending:
            self.session.crack_item(item)

    def _do_export(self) -> None:
        if not self.session.targets:
            self._log("nothing to export yet"); return
        _json, html = self.session.generate_report()
        self._log(f"report written: {html}")

    # ------------------------------------------------------ policy / tune
    def _move_policy_cursor(self, delta: int) -> None:
        n = len(self.session.policy)
        if n:
            self.policy_cursor = (self.policy_cursor + delta) % n
            self._refresh_panels()

    def _toggle_policy_step(self) -> None:
        pol = self.session.policy
        if pol:
            step = pol[self.policy_cursor]
            step.enabled = not step.enabled
            self._log(f"policy: {step.label} {'enabled' if step.enabled else 'disabled'}")
            self._refresh_panels()

    def _reorder_policy(self, delta: int) -> None:
        pol = self.session.policy
        i = self.policy_cursor
        j = i + delta
        if 0 <= j < len(pol):
            pol[i], pol[j] = pol[j], pol[i]
            self.policy_cursor = j
            self._log(f"policy reordered: {pol[j].label} now #{j + 1}")
            self._refresh_panels()

    def _cycle_wordlist(self) -> None:
        options = ["ALL"] + self.session.available_wordlists()
        cfg = self.session.config
        cur = "ALL" if cfg.merge_wordlists else (cfg.wordlist or "ALL")
        try:
            i = options.index(cur)
        except ValueError:
            i = 0
        choice = options[(i + 1) % len(options)]
        if choice == "ALL":
            cfg.merge_wordlists = True
            self._log("wordlist = ALL (auto-merge, curated-first)")
        else:
            cfg.merge_wordlists = False
            cfg.wordlist = choice
            self._log(f"wordlist = {os.path.basename(choice)}")
        self._refresh_panels()

    def _tune(self, field: str, delta: int, lo: int, hi: int) -> None:
        cur = getattr(self.session.config, field)
        new = max(lo, min(hi, cur + delta))
        setattr(self.session.config, field, new)
        self._log(f"{field} = {new}")
        self._refresh_panels()

    # --------------------------------------------------------- rendering
    def _apply_mode(self) -> None:
        self.query_one("#easy").display = self.mode == "easy"
        self.query_one("#pro").display = self.mode == "pro"
        self.query_one("#help", Static).update(
            EASY_HELP if self.mode == "easy" else PRO_HELP)
        if self.mode == "pro":
            self._refresh_panels()

    def _set_rows(self, targets: list) -> None:
        self._rows = list(targets)
        for tid in ("#easy-targets", "#pro-targets"):
            table = self.query_one(tid, DataTable)
            table.clear()
            for t in self._rows:
                loot = self._loot_label(t)
                table.add_row(t.essid or "<hidden>", t.bssid, t.encryption.value,
                              str(t.channel or "-"), str(t.signal or "-"),
                              str(t.client_count), loot)
        self._refresh_panels()

    def _loot_label(self, target) -> str:
        items = [l for l in self.session.loot.items()
                 if l.bssid.lower() == target.bssid.lower()]
        if not items:
            return ""
        for l in items:
            if l.password:
                return l.password
        return "captured"

    def _selected_target(self):
        if not self._rows:
            return None
        row = self.query_one("#pro-targets", DataTable).cursor_row
        if row is None:
            row = 0
        if row < 0 or row >= len(self._rows):
            return None
        return self._rows[row]

    def _refresh_panels(self) -> None:
        if self.mode != "pro":
            return
        self.query_one("#detail", Static).update(self._detail_text())
        self.query_one("#policy", Static).update(self._policy_text())
        self.query_one("#tuning", Static).update(self._tuning_text())

    def _detail_text(self) -> str:
        t = self._selected_target()
        if t is None:
            return "[b]Target[/b]\n(none selected)"
        loot = self._loot_label(t) or "none"
        return (f"[b]Target[/b]\n"
                f"{t.essid or '<hidden>'}  [dim]{t.bssid}[/dim]\n"
                f"{t.encryption.value}  ch{t.channel or '?'}  {t.band.value}  "
                f"{t.signal or '?'}dBm  clients={t.client_count}\n"
                f"handshake={'y' if t.has_handshake else 'n'}  "
                f"pmkid={'y' if t.has_pmkid else 'n'}  loot={loot}")

    def _policy_text(self) -> str:
        lines = ["[b]Auto-Pwn policy[/b]  (space toggle, m/n move)"]
        for i, step in enumerate(self.session.policy):
            cursor = ">" if i == self.policy_cursor else " "
            box = "[x]" if step.enabled else "[ ]"
            lines.append(f"{cursor} {box} {i + 1}. {step.label}")
        return "\n".join(lines)

    def _tuning_text(self) -> str:
        c = self.session.config
        if c.merge_wordlists:
            n = len(self.session.available_wordlists())
            wl = f"ALL ({n} list{'s' if n != 1 else ''}, curated-first)" if n else "ALL (none found)"
        else:
            wl = os.path.basename(c.wordlist) if c.wordlist else "none"
        return (f"[b]Tuning[/b]  (w/z bursts, t/g timeout, l wordlist)\n"
                f"deauth bursts   : {c.deauth_bursts}\n"
                f"handshake t/o   : {c.handshake_timeout}s\n"
                f"pmkid t/o       : {c.pmkid_timeout}s   wps t/o: {c.wps_timeout}s\n"
                f"wordlist        : {wl}\n"
                f"dry-run         : {c.dry_run}")

    # ------------------------------------------------------------ plumbing
    def _bg(self, fn) -> None:
        if self._busy:
            self._log("busy - wait for the current action to finish"); return
        self._busy = True
        self.run_worker(lambda: self._worker(fn), thread=True, exclusive=True)

    def _worker(self, fn) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - surface, never crash the UI
            self.call_from_thread(self._log, f"[red]error: {exc}[/red]")
        finally:
            self._busy = False
            self.call_from_thread(self._refresh_after)

    def _refresh_after(self) -> None:
        # refresh loot marks on existing rows + panels
        if self._rows:
            self._set_rows(self._rows)
        else:
            self._refresh_panels()

    def _event_from_worker(self, event: Event) -> None:
        self.call_from_thread(self._on_event, event)

    def _on_event(self, event: Event) -> None:
        tag = {
            EventKind.LOOT_ADDED: "[green]",
            EventKind.CRACK_RESULT: "[bold green]",
            EventKind.TARGET_FOUND: "[cyan]",
        }.get(event.kind, "")
        if event.message:
            self._log(f"{tag}{event.message}")

    def _log(self, message: str) -> None:
        self.query_one("#log", RichLog).write(message)


def launch(session: Session) -> None:
    SeineApp(session).run()
