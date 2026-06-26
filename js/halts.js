// Trading Halts (4.9): renders the server snapshot, then polls the Nasdaq halt feed
// live in the browser, de-dupes, speaks NEW halts once, and counts down honestly.
//
// Countdown rules (never invent a timer):
//   scheduled     -> real resumption time from the feed; count down to it
//   luld_estimate -> LULD volatility pause; show a LABELED ~5-min estimate
//   indefinite    -> news-pending / regulatory / unknown; "awaiting news", no timer
import { el, etTime, countdownText } from "./format.js";

const FEED = "https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts";
// Free CORS proxies (the browser can't read the feed cross-origin directly).
// Tried in order; if all fail we keep showing the server snapshot, clearly labeled.
const PROXIES = [
  (u) => `https://api.allorigins.win/raw?url=${encodeURIComponent(u)}`,
  (u) => `https://corsproxy.io/?url=${encodeURIComponent(u)}`,
];
const LIVE_POLL_MS = 30 * 1000;
const LULD_SECONDS = 5 * 60;

// Mirror of the server-side reason-code map (label, category).
const CODES = {
  LUDP: ["Volatility Trading Pause (LULD)", "luld"],
  LUDS: ["Volatility Trading Pause — Straddle (LULD)", "luld"],
  T1: ["Halt — News Pending", "news"], T2: ["Halt — News Dissemination", "news"],
  T3: ["News and Resumption Times", "news"], T6: ["Extraordinary Market Activity", "regulatory"],
  T7: ["Single-Stock Trading Pause", "regulatory"], T8: ["Halt — ETF", "other"],
  T12: ["Additional Information Requested", "regulatory"], H4: ["Non-compliance", "regulatory"],
  H9: ["Filings Not Current", "regulatory"], H10: ["SEC Trading Suspension", "regulatory"],
  H11: ["Regulatory Concern", "regulatory"], O1: ["Operational Halt", "operational"],
  IPO1: ["IPO Not Yet Trading", "ipo"], M1: ["Corporate Action", "other"],
  M2: ["Quotation Not Available", "other"],
  MWC1: ["Circuit Breaker L1", "market_wide"], MWC2: ["Circuit Breaker L2", "market_wide"],
  MWC3: ["Circuit Breaker L3", "market_wide"],
};
function codeMeaning(c) { return CODES[(c || "").toUpperCase()] || [`Code ${c || "—"} (see Nasdaq)`, "other"]; }

const H = {
  mounted: false, rowsEl: null, statusEl: null, muteBtn: null, audioNote: null,
  server: [], live: [], liveOk: false, liveError: null,
  seen: new Set(), muted: localStorage.getItem("halts_muted") === "1",
  audioUnlocked: false, polling: false, ticker: null,
};

// --- speech ---------------------------------------------------------------
function speak(text) {
  if (H.muted || !H.audioUnlocked || !("speechSynthesis" in window)) return;
  try { window.speechSynthesis.speak(new SpeechSynthesisUtterance(text)); } catch { /* ignore */ }
}
function unlockAudio() {
  if (H.audioUnlocked) return;
  H.audioUnlocked = true;
  if (H.audioNote) H.audioNote.remove();
  // mark existing halts as already-seen so we don't announce the backlog
  merged().forEach((h) => H.seen.add(h.id));
}

// --- data merge -----------------------------------------------------------
function merged() {
  const byId = new Map();
  for (const h of H.server) byId.set(h.id, h);
  for (const h of H.live) byId.set(h.id, h); // live wins
  return [...byId.values()].sort((a, b) => (b.halt_iso || "").localeCompare(a.halt_iso || ""));
}

// --- live feed parsing ----------------------------------------------------
function parseFeed(xmlText) {
  const doc = new DOMParser().parseFromString(xmlText, "text/xml");
  const out = [];
  for (const item of doc.querySelectorAll("item")) {
    const get = (t) => {
      const e = [...item.children].find((c) => c.localName === t || c.tagName === t || c.tagName.endsWith(":" + t));
      return e ? e.textContent.trim() : "";
    };
    const symbol = (get("IssueSymbol") || get("title")).toUpperCase();
    if (!symbol) continue;
    const code = get("ReasonCode");
    const [label, category] = codeMeaning(code);
    const haltIso = etISO(get("HaltDate"), get("HaltTime"));
    const resumeIso = etISO(get("ResumptionDate"), get("ResumptionTradeTime"))
                   || etISO(get("ResumptionDate"), get("ResumptionQuoteTime"));
    const kind = resumeIso ? "scheduled" : category === "luld" ? "luld_estimate" : "indefinite";
    out.push({
      symbol, name: get("IssueName"), market: get("Market"), reason_code: code,
      reason_label: label, category, halt_iso: haltIso, resumption_iso: resumeIso,
      has_resumption: !!resumeIso, countdown_kind: kind,
      id: `${symbol}|${get("HaltDate")}|${get("HaltTime")}|${code}`,
    });
  }
  return out;
}
// Build an ET ISO string from feed "MM/DD/YYYY" + "HH:MM:SS(.fff)" (feed times are ET).
function etISO(dateStr, timeStr) {
  dateStr = (dateStr || "").trim(); timeStr = (timeStr || "").trim().replace(/\.\d+$/, "");
  if (!dateStr || !timeStr) return null;
  const [mm, dd, yyyy] = dateStr.split("/");
  if (!yyyy) return null;
  // ET offset: EDT (-04:00) Mar–Nov, EST (-05:00) otherwise (approx; display only).
  const m = parseInt(mm, 10);
  const off = m >= 3 && m <= 11 ? "-04:00" : "-05:00";
  const t = timeStr.length === 5 ? timeStr + ":00" : timeStr;
  return `${yyyy}-${mm.padStart(2, "0")}-${dd.padStart(2, "0")}T${t}${off}`;
}

async function pollLive() {
  for (const proxy of PROXIES) {
    try {
      const resp = await fetch(proxy(FEED), { cache: "no-store" });
      if (!resp.ok) throw new Error(resp.status);
      const text = await resp.text();
      const halts = parseFeed(text);
      if (!halts.length && !text.includes("<item")) throw new Error("empty");
      H.live = halts; H.liveOk = true; H.liveError = null;
      announceNew();
      repaint();
      return;
    } catch (e) { H.liveError = String(e); }
  }
  H.liveOk = false; // all proxies failed — keep server snapshot, label it
  repaint();
}

function announceNew() {
  if (!H.audioUnlocked) return;
  for (const h of merged()) {
    if (!H.seen.has(h.id)) {
      H.seen.add(h.id);
      speak(`${spellSymbol(h.symbol)} halt`);
    }
  }
}
function spellSymbol(s) { return (s || "").split("").join(" "); } // "ABCD" -> "A B C D"

// --- rendering ------------------------------------------------------------
function countdownInfo(h) {
  if (h.countdown_kind === "scheduled" && h.resumption_iso)
    return { label: "resumes in", target: h.resumption_iso, est: false, indefinite: false };
  if (h.countdown_kind === "luld_estimate" && h.halt_iso) {
    const t = new Date(new Date(h.halt_iso).getTime() + LULD_SECONDS * 1000).toISOString();
    return { label: "est. resume (~5m LULD)", target: t, est: true, indefinite: false };
  }
  return { label: "indefinite — awaiting news", target: null, est: false, indefinite: true };
}

function row(h) {
  const ci = countdownInfo(h);
  const cd = ci.indefinite
    ? el("span", { class: "cd indefinite" }, ci.label)
    : el("span", { class: `cd ${ci.est ? "est" : "scheduled"}`, "data-target": ci.target },
        el("span", { class: "cd-label" }, ci.label + " "),
        el("span", { class: "cd-time" }, "…"));
  return el("div", { class: `halt-row cat-${h.category}` },
    el("span", { class: "halt-sym" }, h.symbol),
    el("span", { class: "halt-reason" },
      el("span", { class: "halt-code" }, h.reason_code || "—"), " ", h.reason_label),
    el("span", { class: "halt-times" },
      `halted ${etTime(h.halt_iso)}`, h.has_resumption ? ` · resumes ${etTime(h.resumption_iso)}` : ""),
    cd);
}

function repaint() {
  if (!H.rowsEl) return;
  const halts = merged();
  H.rowsEl.replaceChildren();
  if (!halts.length) {
    H.rowsEl.append(el("div", { class: "state-card empty-card" }, el("p", {}, "No recent halts.")));
  } else {
    halts.forEach((h) => H.rowsEl.append(row(h)));
  }
  // status line
  if (H.statusEl) {
    H.statusEl.replaceChildren(
      el("span", { class: `live-dot ${H.liveOk ? "on" : "off"}` }),
      H.liveOk ? "Live — polling Nasdaq every 30s"
               : "Live feed unavailable — showing last server snapshot",
    );
  }
  tick(); // immediate countdown fill
}

function tick() {
  const now = Date.now();
  document.querySelectorAll("#panel-halts .cd[data-target]").forEach((node) => {
    const t = node.getAttribute("data-target");
    const span = node.querySelector(".cd-time");
    if (span) span.textContent = countdownText(t, now) || "—";
  });
}

function setMuted(m) {
  H.muted = m;
  localStorage.setItem("halts_muted", m ? "1" : "0");
  if (H.muteBtn) {
    H.muteBtn.textContent = m ? "🔇 Audio muted" : "🔊 Audio on";
    H.muteBtn.classList.toggle("muted", m);
  }
}

// Called by app.js once to mount the panel body.
export function renderHalts(data) {
  H.server = (data && data.halts) || [];
  const controls = el("div", { class: "halt-controls" });
  H.muteBtn = el("button", { class: "mute-btn", type: "button",
    onclick: () => { unlockAudio(); setMuted(!H.muted); } });
  H.statusEl = el("div", { class: "halt-status" });
  controls.append(H.muteBtn, H.statusEl);
  setMuted(H.muted);

  H.audioNote = el("div", { class: "audio-note",
    onclick: unlockAudio }, "🔈 Click anywhere to enable spoken halt alerts.");
  document.addEventListener("click", unlockAudio, { once: true });

  H.rowsEl = el("div", { class: "halt-rows" });
  const legend = el("div", { class: "halt-legend" },
    el("span", { class: "lg scheduled" }, "● scheduled resume"),
    el("span", { class: "lg est" }, "● LULD ~5m estimate"),
    el("span", { class: "lg indefinite" }, "● indefinite (news)"));

  H.mounted = true;
  const node = el("div", {}, controls, H.audioNote, legend, H.rowsEl);
  repaint();
  if (!H.ticker) H.ticker = setInterval(tick, 1000);
  return node;
}

// Called by app.js on every refresh — updates the server snapshot and ensures the
// live browser poll loop is running. Idempotent.
export function startHaltsLive(payload) {
  if (payload && payload.data && payload.data.halts) {
    H.server = payload.data.halts;
    if (H.mounted) repaint();
  }
  if (H.polling) return;
  H.polling = true;
  pollLive();
  setInterval(pollLive, LIVE_POLL_MS);
}
