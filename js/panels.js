// Renderers for the data panels (halts lives in halts.js). Each takes the module's
// `data` object and returns a DOM node. Honest empty/error handling is done by app.js.
import { el, num, pct, pctSpan, etTime, etDateTime, dateLabel } from "./format.js";

function kv(label, value) {
  return el("div", { class: "kv" }, el("span", { class: "k" }, label), el("span", { class: "v" }, value));
}

function link(text, href) {
  return href ? el("a", { href, target: "_blank", rel: "noopener noreferrer" }, text) : el("span", {}, text);
}

// 4.1 Market Regime ---------------------------------------------------------
export function regime(d) {
  const toneCls = { "risk-on": "up", "risk-off": "down", mixed: "warn", unknown: "flat" }[d.tone] || "flat";
  const wrap = el("div", {});
  wrap.append(
    el("div", { class: `tone tone-${toneCls}` }, el("span", { class: "tone-label" }, (d.tone || "unknown").toUpperCase())),
    el("p", { class: "rationale" }, d.rationale || ""),
  );
  const grid = el("div", { class: "proxy-grid" });
  for (const p of d.proxies || []) {
    grid.append(el("div", { class: "proxy" },
      el("div", { class: "proxy-sym" }, p.symbol),
      p.available ? pctSpan(p.change_pct) : el("span", { class: "muted" }, "unavailable"),
      el("div", { class: "proxy-sub" }, p.available ? `${num(p.last)} (${p.label})` : p.label),
    ));
  }
  wrap.append(grid);
  if (d.delayed) wrap.append(el("p", { class: "delayed-note" }, "Quotes delayed — confirm on your broker."));
  return wrap;
}

// 4.2 Event Schedule --------------------------------------------------------
export function events(d) {
  const wrap = el("div", {});
  if (d.has_high_impact_today)
    wrap.append(el("div", { class: "landmine" }, "⚠ High-impact economic release scheduled TODAY — mind the print."));
  else
    wrap.append(el("p", { class: "muted" }, "No high-impact release scheduled today."));

  const list = el("div", { class: "event-list" });
  for (const e of d.events || []) {
    const lv = e.last_value;
    list.append(el("div", { class: `event ${e.is_today ? "is-today" : ""} impact-${e.impact}` },
      el("div", { class: "event-head" },
        el("span", { class: `impact-dot impact-${e.impact}` }),
        el("span", { class: "event-name" }, e.name),
        e.is_today ? el("span", { class: "badge badge-today" }, "TODAY") : null,
      ),
      el("div", { class: "event-meta" },
        `Next: ${dateLabel(e.next_date)} · ~${e.time_et} ET`,
        el("span", { class: "tip", title: e.time_note }, " ⓘ"),
      ),
      el("div", { class: "event-sub" },
        e.is_today ? el("span", { class: "warn" }, "value not yet released · ") : null,
        lv ? `Last: ${lv.value} (${lv.date})` : "Last: —",
      ),
    ));
  }
  wrap.append(list);
  return wrap;
}

// 4.3 News ------------------------------------------------------------------
function newsItem(n) {
  return el("li", { class: "news-item" },
    el("div", { class: "news-head" }, link(n.headline || "(no title)", n.url)),
    el("div", { class: "news-meta" },
      el("span", { class: "news-src" }, n.source || n.provider || "—"),
      " · ", etDateTime(n.datetime_iso),
      (n.tickers && n.tickers.length) ? el("span", { class: "news-tickers" }, " · " + n.tickers.join(" ")) : null,
    ),
  );
}

export function news(d) {
  const wrap = el("div", {});
  if (d.by_ticker && d.by_ticker.length) {
    const tk = el("div", { class: "news-tickers-wrap" });
    for (const grp of d.by_ticker) {
      const ul = el("ul", { class: "news-list" });
      grp.items.forEach((n) => ul.append(newsItem(n)));
      tk.append(el("details", { class: "news-group", open: "" },
        el("summary", {}, `${grp.ticker} (${grp.items.length})`), ul));
    }
    wrap.append(el("h4", { class: "sub" }, "Watchlist headlines"), tk);
  }
  const gul = el("ul", { class: "news-list" });
  (d.general || []).forEach((n) => gul.append(newsItem(n)));
  wrap.append(el("h4", { class: "sub" }, "General market"), gul);
  wrap.append(el("p", { class: "delayed-note" }, "Headlines only — open the source for the full article."));
  return wrap;
}

// 4.4 SEC Dilution ----------------------------------------------------------
const FLAG_LABEL = {
  possible_dilution: "Dilution", reverse_split: "Reverse split", atm_offering: "ATM offering",
};
export function sec(d) {
  const wrap = el("div", {});
  const counts = d.counts || {};
  const chips = el("div", { class: "chips" });
  for (const [k, v] of Object.entries(counts))
    chips.append(el("span", { class: `chip chip-${k}` }, `${FLAG_LABEL[k] || k}: ${v}`));
  wrap.append(chips);

  const list = el("div", { class: "sec-list" });
  for (const f of (d.filings || []).slice(0, 60)) {
    list.append(el("div", { class: `sec-row flag-${f.flag}` },
      el("span", { class: "sec-tick" }, f.ticker || "—"),
      el("span", { class: "sec-form" }, f.form),
      el("span", { class: "sec-co" }, link(f.company, f.url)),
      el("span", { class: "sec-when" }, etDateTime(f.filed_iso)),
      el("span", { class: `chip chip-${f.flag}` }, FLAG_LABEL[f.flag] || f.flag),
    ));
  }
  wrap.append(list);
  wrap.append(el("p", { class: "delayed-note" }, "Risk flags from EDGAR — a filing is not a guarantee of dilution. Verify the document."));
  return wrap;
}

// 4.5 Sector Momentum -------------------------------------------------------
function heatCell(v) {
  const p = pct(v);
  let bg = "var(--flat-bg)";
  if (v !== null && v !== undefined) {
    const a = Math.min(Math.abs(v) / 3, 1) * 0.55 + 0.1;
    bg = v >= 0 ? `rgba(34,197,94,${a.toFixed(2)})` : `rgba(239,68,68,${a.toFixed(2)})`;
  }
  return el("td", { class: "heat", style: `background:${bg}` }, p.text);
}
export function sectors(d) {
  const table = el("table", { class: "sector-table" },
    el("thead", {}, el("tr", {},
      el("th", {}, "ETF"), el("th", {}, "Pre-mkt"), el("th", {}, "1-day"), el("th", {}, "5-day"))));
  const tb = el("tbody", {});
  for (const s of d.sectors || []) {
    tb.append(el("tr", { class: s.available ? "" : "muted" },
      el("td", { class: "sector-sym" }, s.symbol),
      heatCell(s.premarket_pct), heatCell(s.one_day_pct), heatCell(s.five_day_pct)));
  }
  table.append(tb);
  return el("div", {}, table);
}

// 4.6 Earnings --------------------------------------------------------------
const EARN_TITLES = {
  last_after_close: "Reported last night (after close)",
  today_before_open: "This morning (before open)",
  today_after_close: "Tonight (after close)",
  tomorrow_before_open: "Tomorrow morning (before open)",
};
export function earnings(d) {
  const wrap = el("div", {});
  for (const key of Object.keys(EARN_TITLES)) {
    const rows = (d.buckets || {})[key] || [];
    const body = el("div", { class: "earn-syms" });
    if (rows.length) rows.forEach((r) => body.append(el("span", { class: "earn-sym" }, r.symbol)));
    else body.append(el("span", { class: "muted" }, "none"));
    wrap.append(el("div", { class: "earn-bucket" },
      el("h4", { class: "sub" }, `${EARN_TITLES[key]} · ${rows.length}`), body));
  }
  const other = (d.buckets || {}).other || [];
  if (other.length)
    wrap.append(el("p", { class: "muted small" }, `${other.length} more with unspecified timing.`));
  return wrap;
}

// 4.7 Follow-Through --------------------------------------------------------
export function followthrough(d) {
  const wrap = el("div", {});
  wrap.append(el("p", { class: "muted small" },
    `Day-2 check of movers from ${d.checked_from || "—"} · gapping again ≥ ${d.gap_threshold_pct}% pre-market.`));
  const list = el("div", { class: "ft-list" });
  for (const r of d.rows || []) {
    list.append(el("div", { class: `ft-row ${r.continuation ? "cont" : ""}` },
      el("span", { class: "ft-sym" }, r.symbol),
      el("span", { class: "ft-prior" }, `prior ${pct(r.prior_change_pct).text}`),
      r.available ? pctSpan(r.premarket_pct) : el("span", { class: "muted" }, "n/a"),
      r.continuation ? el("span", { class: "badge badge-cont" }, "continuation") : null,
    ));
  }
  wrap.append(list);
  return wrap;
}

// 4.8 Key Levels ------------------------------------------------------------
export function levels(d) {
  const table = el("table", { class: "levels-table" },
    el("thead", {}, el("tr", {},
      el("th", {}, "Symbol"), el("th", {}, "Prior close"), el("th", {}, "PDH"),
      el("th", {}, "PDL"), el("th", {}, "Pre-mkt H"), el("th", {}, "Pre-mkt L"))));
  const tb = el("tbody", {});
  for (const r of d.levels || []) {
    tb.append(el("tr", { class: r.available ? "" : "muted" },
      el("td", { class: "lv-sym" }, [r.symbol, r.kind === "index" ? el("span", { class: "tag" }, "idx") : null]),
      el("td", {}, num(r.prior_close)), el("td", {}, num(r.prior_high)),
      el("td", {}, num(r.prior_low)), el("td", {}, num(r.premarket_high)), el("td", {}, num(r.premarket_low))));
  }
  table.append(tb);
  return el("div", {}, table);
}
