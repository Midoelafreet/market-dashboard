"""Market Regime (4.1): index proxies + VIX -> honest risk-on/mixed/risk-off read."""
from __future__ import annotations

import config
import util
from sources import yahoo

SOURCE = "Yahoo Finance (delayed)"


def _proxy(symbol, label):
    intr = yahoo.intraday(symbol)
    ref = yahoo.prev_close(symbol)  # authoritative last-session close
    if not intr and ref is None:
        return {"symbol": symbol, "label": label, "available": False}
    intr = intr or {}
    last = intr.get("premarket_last") or intr.get("last_price")
    return {
        "symbol": symbol, "label": label, "available": True,
        "last": last, "prev_close": ref,
        "change_pct": yahoo.pct_change(last, ref),
        "session": intr.get("session"),
        "as_of_iso": intr.get("last_iso"),
    }


def _read(spy, qqq, vix):
    """Conservative tone read with a one-line rationale. Low certainty by design."""
    idx = [p["change_pct"] for p in (spy, qqq) if p["available"] and p["change_pct"] is not None]
    if not idx:
        return "unknown", "Index proxies unavailable — no tone read."
    avg = sum(idx) / len(idx)
    vix_chg = vix["change_pct"] if vix["available"] else None
    vix_note = f", VIX {'+' if (vix_chg or 0) >= 0 else ''}{vix_chg}%" if vix_chg is not None else ""

    if avg <= -0.30 or (vix_chg is not None and vix_chg >= 5):
        tone = "risk-off"
    elif avg >= 0.15 and (vix_chg is None or vix_chg <= 0):
        tone = "risk-on"
    else:
        tone = "mixed"
    rationale = f"Index proxies avg {'+' if avg >= 0 else ''}{round(avg,2)}% pre-market{vix_note}. Not a forecast — confirm on your broker."
    return tone, rationale


def build():
    indices = config.INDICES or ["SPY", "QQQ"]
    spy = _proxy(indices[0], "S&P 500 proxy")
    qqq = _proxy(indices[1] if len(indices) > 1 else "QQQ", "Nasdaq 100 proxy")
    vix = _proxy(config.YAHOO_VIX_SYMBOL, "VIX (volatility)")

    if not any(p["available"] for p in (spy, qqq, vix)):
        return util.envelope("regime", status="error", source=SOURCE,
                             error="No index/VIX data available")

    tone, rationale = _read(spy, qqq, vix)
    return util.envelope("regime", status="ok", source=SOURCE, data={
        "tone": tone,
        "rationale": rationale,
        "proxies": [spy, qqq, vix],
        "delayed": True,
    })
