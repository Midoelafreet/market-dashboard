// Orchestrator: load each module's JSON, render its panel with honest state, and
// refresh on an interval. Every panel fails independently — a missing/broken file
// shows an error card and never blanks the rest of the page.
import { el, etDateTime } from "./format.js";
import * as P from "./panels.js";
import { renderHalts, startHaltsLive } from "./halts.js";

const DATA = "data";
const REFRESH_MS = 3 * 60 * 1000; // re-read JSON every 3 min (cron writes 1-2x/morning)

// id = data file name; render takes (data, payload).
const PANELS = [
  { id: "regime", title: "Market Regime", render: P.regime },
  { id: "events", title: "Today's Event Schedule", render: P.events },
  { id: "news", title: "Catalyst & News", render: P.news },
  { id: "sec", title: "SEC Dilution / Risk Flags", render: P.sec },
  { id: "sectors", title: "Sector Momentum", render: P.sectors },
  { id: "earnings", title: "Earnings Board", render: P.earnings },
  { id: "followthrough", title: "Yesterday → Today Follow-Through", render: P.followthrough },
  { id: "levels", title: "Key Levels", render: P.levels },
  { id: "halts", title: "Trading Halts", render: renderHalts, live: true },
];

function statusBadge(status) {
  const map = { ok: "ok", empty: "empty", error: "error" };
  return el("span", { class: `status-badge status-${map[status] || "error"}` }, status || "error");
}

function panelShell(cfg) {
  const body = el("div", { class: "panel-body" }, el("div", { class: "loading" }, "Loading…"));
  const meta = el("div", { class: "panel-meta" });
  const section = el("section", { class: "panel", id: `panel-${cfg.id}` },
    el("div", { class: "panel-head" },
      el("h2", {}, cfg.title),
      meta),
    body);
  return { section, body, meta };
}

function renderState(cfg, refs, payload, fetchErr) {
  const { body, meta } = refs;
  body.replaceChildren();
  meta.replaceChildren();

  if (fetchErr || !payload) {
    meta.append(statusBadge("error"));
    body.append(el("div", { class: "state-card error-card" },
      el("strong", {}, "Data unavailable"),
      el("p", {}, fetchErr ? "Could not load this panel's data file. Run the fetch script."
                           : "No data."),
    ));
    return;
  }

  meta.append(
    statusBadge(payload.status),
    el("span", { class: "src" }, payload.source || ""),
    payload.as_of_et ? el("span", { class: "asof" }, `as of ${payload.as_of_et}`) : null,
  );

  if (payload.status === "error") {
    body.append(el("div", { class: "state-card error-card" },
      el("strong", {}, "Source unavailable"),
      el("p", {}, payload.error || "This source is currently unavailable. Other panels are unaffected."),
    ));
    return;
  }
  if (payload.status === "empty") {
    body.append(el("div", { class: "state-card empty-card" },
      el("p", {}, (payload.data && payload.data.note) || "Nothing to show right now.")));
    // some empty panels (followthrough) still render structure
    if (payload.data && Object.keys(payload.data).length > 1) {
      try { body.append(cfg.render(payload.data, payload)); } catch { /* keep empty card */ }
    }
    return;
  }

  try {
    body.append(cfg.render(payload.data, payload));
  } catch (e) {
    body.append(el("div", { class: "state-card error-card" },
      el("strong", {}, "Render error"), el("p", {}, String(e))));
  }
}

async function loadPanel(cfg, refs) {
  try {
    const resp = await fetch(`${DATA}/${cfg.id}.json?t=${Date.now()}`, { cache: "no-store" });
    if (!resp.ok) throw new Error(resp.status);
    const payload = await resp.json();
    if (cfg.live) {
      // Mount the live panel ONCE; thereafter halts.js owns its DOM so refreshes
      // (and the live browser poll) don't clobber live state.
      if (!refs.loadedOnce) { renderState(cfg, refs, payload, null); refs.loadedOnce = true; }
      startHaltsLive(payload);
    } else {
      renderState(cfg, refs, payload, null);
    }
  } catch (e) {
    if (!cfg.live || !refs.loadedOnce) renderState(cfg, refs, null, e);
  }
}

async function refreshHeader() {
  try {
    const r = await fetch(`${DATA}/meta.json?t=${Date.now()}`, { cache: "no-store" });
    const m = await r.json();
    document.getElementById("last-updated").textContent = m.as_of_et ? `Data as of ${m.as_of_et}` : "";
  } catch { /* header stays generic */ }
}

function main() {
  const grid = document.getElementById("panels");
  const refsById = {};
  for (const cfg of PANELS) {
    const refs = panelShell(cfg);
    refsById[cfg.id] = refs;
    grid.append(refs.section);
  }
  const loadAll = () => { refreshHeader(); PANELS.forEach((cfg) => loadPanel(cfg, refsById[cfg.id])); };
  loadAll();
  setInterval(loadAll, REFRESH_MS);
}

main();
