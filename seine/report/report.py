"""Generate a per-session JSON report and an HTML summary.

The HTML respects the OS/browser dark-mode setting via prefers-color-scheme
and keeps text high-contrast in both themes (no light-gray-on-white).
"""
from __future__ import annotations

import html
import json
import os
import time

from ..core.models import LootItem, LootStatus, Target


def write_reports(workdir: str, targets: list[Target], loot: list[LootItem]) -> tuple[str, str]:
    reports_dir = os.path.join(workdir, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")

    json_path = os.path.join(reports_dir, f"seine-{stamp}.json")
    html_path = os.path.join(reports_dir, f"seine-{stamp}.html")

    payload = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "targets": [_target_dict(t) for t in targets],
        "loot": [_loot_dict(l) for l in loot],
        "summary": {
            "targets": len(targets),
            "loot": len(loot),
            "cracked": sum(1 for l in loot if l.status == LootStatus.CRACKED),
        },
    }
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(_render_html(payload))

    return json_path, html_path


def _target_dict(t: Target) -> dict:
    return {
        "bssid": t.bssid, "essid": t.essid, "channel": t.channel,
        "band": t.band.value, "encryption": t.encryption.value,
        "signal": t.signal, "clients": t.client_count,
        "wps": t.wps, "handshake": t.has_handshake, "pmkid": t.has_pmkid,
    }


def _loot_dict(l: LootItem) -> dict:
    return {
        "type": l.loot_type.value, "bssid": l.bssid, "essid": l.essid,
        "status": l.status.value, "password": l.password,
    }


def _render_html(payload: dict) -> str:
    def esc(v) -> str:
        return html.escape(str(v if v is not None else "-"))

    target_rows = "\n".join(
        f"<tr><td>{esc(t['essid'])}</td><td class='mono'>{esc(t['bssid'])}</td>"
        f"<td>{esc(t['encryption'])}</td><td>{esc(t['channel'])}</td>"
        f"<td>{esc(t['signal'])}</td><td>{esc(t['clients'])}</td>"
        f"<td>{'yes' if t['handshake'] else ''}</td>"
        f"<td>{'yes' if t['pmkid'] else ''}</td></tr>"
        for t in payload["targets"]
    )
    loot_rows = "\n".join(
        f"<tr><td>{esc(l['type'])}</td><td>{esc(l['essid'])}</td>"
        f"<td class='mono'>{esc(l['bssid'])}</td><td>{esc(l['status'])}</td>"
        f"<td class='mono'>{esc(l['password'])}</td></tr>"
        for l in payload["loot"]
    )
    s = payload["summary"]
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Seine session report</title>
<style>
  :root {{
    --bg:#ffffff; --fg:#111111; --muted:#374151; --line:#d1d5db;
    --head:#0f172a; --head-fg:#ffffff; --accent:#0e7490;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#0f1115; --fg:#e5e7eb; --muted:#9ca3af; --line:#2a2f3a;
             --head:#1a1d27; --head-fg:#ffffff; --accent:#38bdf8; }}
  }}
  body {{ background:var(--bg); color:var(--fg); font:16px/1.5 system-ui,sans-serif;
          margin:0; padding:2rem; }}
  h1 {{ color:var(--fg); margin:0 0 .25rem; }}
  .meta {{ color:var(--muted); margin-bottom:1.5rem; }}
  .cards {{ display:flex; gap:1rem; margin-bottom:1.5rem; flex-wrap:wrap; }}
  .card {{ border:1px solid var(--line); border-radius:10px; padding:1rem 1.25rem; }}
  .card .n {{ font-size:1.8rem; font-weight:700; color:var(--accent); }}
  .card .l {{ color:var(--muted); font-size:.85rem; }}
  table {{ width:100%; border-collapse:collapse; margin-bottom:2rem; }}
  th {{ background:var(--head); color:var(--head-fg); text-align:left;
        padding:.5rem .6rem; font-size:.8rem; text-transform:uppercase; }}
  td {{ padding:.5rem .6rem; border-bottom:1px solid var(--line); }}
  .mono {{ font-family:ui-monospace,monospace; }}
  h2 {{ color:var(--fg); }}
</style></head>
<body>
  <h1>Seine session report</h1>
  <div class="meta">Generated {esc(payload['generated'])}</div>
  <div class="cards">
    <div class="card"><div class="n">{s['targets']}</div><div class="l">targets</div></div>
    <div class="card"><div class="n">{s['loot']}</div><div class="l">loot items</div></div>
    <div class="card"><div class="n">{s['cracked']}</div><div class="l">cracked</div></div>
  </div>
  <h2>Targets</h2>
  <table><thead><tr><th>ESSID</th><th>BSSID</th><th>Enc</th><th>Ch</th>
    <th>Signal</th><th>Clients</th><th>HS</th><th>PMKID</th></tr></thead>
    <tbody>{target_rows}</tbody></table>
  <h2>Loot</h2>
  <table><thead><tr><th>Type</th><th>ESSID</th><th>BSSID</th>
    <th>Status</th><th>Password</th></tr></thead>
    <tbody>{loot_rows}</tbody></table>
</body></html>
"""
