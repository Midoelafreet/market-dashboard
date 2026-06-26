// Shared formatting helpers. All time display is forced to US Eastern, regardless
// of the viewer's timezone, using Intl with timeZone America/New_York.

export const ET_TZ = "America/New_York";

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "html") node.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
  return node;
}

export function num(v, dp = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return Number(v).toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp });
}

// Signed percentage with a class hint for coloring. Returns {text, cls}.
export function pct(v, dp = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return { text: "—", cls: "flat" };
  const n = Number(v);
  const cls = n > 0 ? "up" : n < 0 ? "down" : "flat";
  return { text: `${n > 0 ? "+" : ""}${n.toFixed(dp)}%`, cls };
}

export function pctSpan(v, dp = 2) {
  const p = pct(v, dp);
  return el("span", { class: `pct ${p.cls}` }, p.text);
}

// ISO (with offset) -> "HH:MM ET" in Eastern, regardless of viewer locale.
export function etTime(iso) {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: ET_TZ, hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(new Date(iso)) + " ET";
  } catch { return "—"; }
}

// ISO -> "Mon DD, HH:MM ET"
export function etDateTime(iso) {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: ET_TZ, month: "short", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(new Date(iso)) + " ET";
  } catch { return "—"; }
}

// "2026-07-14" -> "Tue, Jul 14"
export function dateLabel(d) {
  if (!d) return "—";
  try {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: ET_TZ, weekday: "short", month: "short", day: "2-digit",
    }).format(new Date(d + "T12:00:00"));
  } catch { return d; }
}

// Live "in 3m 12s" / "2h 5m" countdown string from now to a target ISO.
export function countdownText(targetIso, nowMs = Date.now()) {
  if (!targetIso) return null;
  const diff = new Date(targetIso).getTime() - nowMs;
  if (Number.isNaN(diff)) return null;
  const past = diff < 0;
  let s = Math.floor(Math.abs(diff) / 1000);
  const h = Math.floor(s / 3600); s -= h * 3600;
  const m = Math.floor(s / 60); s -= m * 60;
  const parts = h ? [`${h}h`, `${m}m`] : (m ? [`${m}m`, `${s}s`] : [`${s}s`]);
  return (past ? "+" : "") + parts.join(" ");
}
