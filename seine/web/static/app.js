// Seine web GUI front-end. Drives the same engine the TUI does, over REST + WS.
"use strict";
let STATE = null;
let selected = null;        // selected BSSID (Pro)
let busy = false;

const $ = (sel) => document.querySelector(sel);
const esc = (s) => (s == null ? "" : String(s)).replace(/[&<>"]/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(path, method = "POST", body) {
  if (busy) return STATE;
  setBusy(true);
  try {
    const opt = { method };
    if (body !== undefined) { opt.headers = { "Content-Type": "application/json" }; opt.body = JSON.stringify(body); }
    const r = await fetch(path, opt);
    if (!r.ok) { log(`error: ${path} -> ${r.status}`, "found"); return STATE; }
    const data = await r.json();
    if (data && data.targets) { STATE = data; render(); }
    return data;
  } catch (e) { log("request failed: " + e, "found"); }
  finally { setBusy(false); }
}

function setBusy(b) {
  busy = b;
  $("#busy").classList.toggle("hidden", !b);
  document.querySelectorAll("button").forEach(x => x.disabled = b);
}

// ---- rendering ----
function render() {
  if (!STATE) return;
  const a = STATE.adapter;
  $("#adapter").textContent = a
    ? `${a.name} · ${a.chipset || "?"} · mon:${a.monitor ? "y" : "n"} inj:${a.injection ? "y" : "n"} 5G:${a.band5 ? "y" : "n"}`
    : "no adapter";
  $("#scope").textContent = "scope: " + STATE.scope;
  $("#dry").checked = !!STATE.config.dry_run;

  renderTargets("#t-easy", false);
  renderTargets("#t-pro", true);
  renderLoot();
  renderDetail();
  renderPolicy();
  renderTuning();
}

function targetRow(t, selectable) {
  const sel = selectable && t.bssid === selected ? " class='sel'" : "";
  return `<tr data-bssid="${esc(t.bssid)}"${sel}>
    <td>${esc(t.essid || "&lt;hidden&gt;")}</td>
    <td class="mono">${esc(t.bssid)}</td>
    <td>${esc(t.encryption)}</td>
    <td>${esc(t.channel ?? "-")}</td>
    <td>${esc(t.signal ?? "-")}</td>
    <td>${esc(t.clients)}</td>
    <td>${t.loot ? `<span class="pill ok">${esc(t.loot)}</span>` : ""}</td>
  </tr>`;
}

function renderTargets(sel, selectable) {
  const body = document.querySelector(sel + " tbody");
  body.innerHTML = STATE.targets.map(t => targetRow(t, selectable)).join("");
  if (selectable) {
    body.querySelectorAll("tr").forEach(tr => tr.onclick = () => {
      selected = tr.dataset.bssid; render();
    });
  }
}

function renderLoot() {
  $("#loot tbody").innerHTML = STATE.loot.map(l => `<tr>
    <td>${esc(l.type)}</td><td>${esc(l.essid)}</td>
    <td class="mono">${esc(l.bssid)}</td><td>${esc(l.status)}</td>
    <td class="mono">${esc(l.password || "")}</td></tr>`).join("");
}

function renderDetail() {
  const d = $("#detail");
  const t = STATE.targets.find(x => x.bssid === selected);
  if (!t) { d.innerHTML = "<h3>Target</h3><div class='muted'>Select a target</div>"; return; }
  d.innerHTML = `<h3>${esc(t.essid || "&lt;hidden&gt;")}</h3>
    <div class="detail-grid">
      <span class="k">BSSID</span><span class="mono">${esc(t.bssid)}</span>
      <span class="k">Enc</span><span>${esc(t.encryption)}</span>
      <span class="k">Channel</span><span>${esc(t.channel ?? "?")} (${esc(t.band)})</span>
      <span class="k">Signal</span><span>${esc(t.signal ?? "?")} dBm</span>
      <span class="k">Clients</span><span>${esc(t.clients)}</span>
      <span class="k">Capture</span><span>handshake:${t.has_handshake ? "y" : "n"} pmkid:${t.has_pmkid ? "y" : "n"}</span>
      <span class="k">Loot</span><span>${esc(t.loot || "none")}</span>
      <span class="k">In scope</span><span>${t.in_scope ? "yes" : "no"}</span>
    </div>`;
}

function renderPolicy() {
  $("#policy").innerHTML = STATE.policy.map((s, i) => `<li>
    <input type="checkbox" data-label="${esc(s.label)}" ${s.enabled ? "checked" : ""}>
    <span class="lbl">${i + 1}. ${esc(s.label)}</span>
    <button class="btn sm" data-up="${i}">↑</button>
    <button class="btn sm" data-down="${i}">↓</button></li>`).join("");
  $("#policy").querySelectorAll("input[type=checkbox]").forEach(cb =>
    cb.onchange = () => savePolicy({ enabled: { [cb.dataset.label]: cb.checked } }));
  $("#policy").querySelectorAll("[data-up]").forEach(b =>
    b.onclick = () => movePolicy(+b.dataset.up, -1));
  $("#policy").querySelectorAll("[data-down]").forEach(b =>
    b.onclick = () => movePolicy(+b.dataset.down, +1));
}

function movePolicy(i, delta) {
  const order = STATE.policy.map(s => s.label);
  const j = i + delta;
  if (j < 0 || j >= order.length) return;
  [order[i], order[j]] = [order[j], order[i]];
  savePolicy({ order });
}
const savePolicy = (body) => api("/api/policy", "POST", body);

function renderTuning() {
  const c = STATE.config;
  ["deauth_bursts", "handshake_timeout", "pmkid_timeout", "wps_timeout"].forEach(f => {
    const el = $("#" + f); if (el && document.activeElement !== el) el.value = c[f];
  });
  const wl = $("#wordlist");
  if (wl && document.activeElement !== wl) wl.value = c.wordlist || "";
  const pick = $("#wlpick");
  if (pick && document.activeElement !== pick) {
    const avail = c.wordlists_available || [];
    const opts = ['<option value="__ALL__">ALL (auto-merge, curated-first)</option>']
      .concat(avail.map(p => `<option value="${p}">${p.split("/").pop()}</option>`));
    pick.innerHTML = opts.join("");
    pick.value = c.merge_wordlists ? "__ALL__" : (c.wordlist || "__ALL__");
  }
}

// ---- actions ----
function need() { if (!selected) { log("select a target first", "found"); return false; } return true; }

$("#tab-easy").onclick = () => switchTab("easy");
$("#tab-pro").onclick = () => switchTab("pro");
function switchTab(m) {
  $("#easy").classList.toggle("hidden", m !== "easy");
  $("#pro").classList.toggle("hidden", m !== "pro");
  $("#tab-easy").classList.toggle("active", m === "easy");
  $("#tab-pro").classList.toggle("active", m === "pro");
}

$("#runall").onclick = () => api("/api/run");
$("#scan").onclick = () => api("/api/scan");
$("#pscan").onclick = () => api("/api/scan");
$("#export").onclick = () => exportReport();
$("#export2").onclick = () => exportReport();
$("#dry").onchange = (e) => api("/api/config", "POST", { dry_run: e.target.checked });
$("#wlpick").onchange = (e) => {
  const v = e.target.value;
  if (v === "__ALL__") api("/api/config", "POST", { merge_wordlists: true, wordlist: "" });
  else api("/api/config", "POST", { wordlist: v });
};
$("#savecfg").onclick = () => {
  const body = { wordlist: $("#wordlist").value };
  ["deauth_bursts", "handshake_timeout", "pmkid_timeout", "wps_timeout"].forEach(f => body[f] = +$("#" + f).value);
  api("/api/config", "POST", body);
};
document.querySelectorAll("[data-act]").forEach(b => b.onclick = () => {
  if (!need()) return;
  const act = b.dataset.act;
  if (act === "autopwn") api(`/api/autopwn/${encodeURIComponent(selected)}`);
  else if (act === "deauth") api(`/api/deauth/${encodeURIComponent(selected)}`);
  else if (act === "crack") api(`/api/crack/${encodeURIComponent(selected)}`);
  else api(`/api/attack/${encodeURIComponent(selected)}/${act}`);
});
async function exportReport() {
  const r = await api("/api/report");
  if (r && r.html) log("report written: " + r.html, "found");
}

// ---- live log (WebSocket) ----
function log(msg, cls) {
  if (!msg) return;
  const el = $("#log");
  const line = document.createElement("div");
  line.className = "line" + (cls ? " " + cls : "");
  line.textContent = msg;
  el.appendChild(line);
  el.scrollTop = el.scrollHeight;
  while (el.childElementCount > 400) el.removeChild(el.firstChild);
}
function connectWS() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/events`);
  let refreshT = null;
  ws.onmessage = (ev) => {
    const e = JSON.parse(ev.data);
    const cls = { loot_added: "loot", crack_result: "crack", target_found: "found" }[e.kind] || "";
    log(e.message, cls);
    // refresh state after meaningful changes (debounced)
    if (["loot_added", "crack_result", "attack_finished", "target_found"].includes(e.kind)) {
      clearTimeout(refreshT);
      refreshT = setTimeout(() => { if (!busy) fetch("/api/state").then(r => r.json()).then(s => { STATE = s; render(); }); }, 400);
    }
  };
  ws.onclose = () => setTimeout(connectWS, 2000);
}

// ---- boot ----
async function boot() {
  $("#ver").textContent = "";
  const s = await (await fetch("/api/state")).json();
  STATE = s; render();
  connectWS();
}
boot();
