"""Key Levels (4.8): prior close, prior-day high/low, pre-market high/low.

For indices + the user's recurring watchlist (fresh small-cap gappers get levels
from the trader's own platform). Per-symbol failure -> that row marked unavailable.
"""
from __future__ import annotations

import config
import util
from sources import yahoo

SOURCE = "Yahoo Finance (delayed)"


def _levels(symbol, kind):
    bars = yahoo.daily_bars(symbol, rng="5d")
    intr = yahoo.intraday(symbol)
    prior = bars[-1] if bars else None  # last COMPLETED session

    if prior is None and intr is None:
        return {"symbol": symbol, "kind": kind, "available": False}

    return {
        "symbol": symbol,
        "kind": kind,
        "available": True,
        "prior_close": (prior or {}).get("close") or (intr or {}).get("prev_close"),
        "prior_high": (prior or {}).get("high"),
        "prior_low": (prior or {}).get("low"),
        "prior_date": (prior or {}).get("date"),
        "premarket_high": (intr or {}).get("premarket_high"),
        "premarket_low": (intr or {}).get("premarket_low"),
        "premarket_last": (intr or {}).get("premarket_last"),
        "session": (intr or {}).get("session"),
    }


def build():
    rows = []
    for s in (config.INDICES or []):
        rows.append(_levels(s, "index"))
    for s in (config.WATCHLIST or []):
        rows.append(_levels(s, "watchlist"))

    if not rows:
        return util.envelope("levels", status="empty", source=SOURCE,
                             data={"levels": []})
    if not any(r["available"] for r in rows):
        return util.envelope("levels", status="error", source=SOURCE,
                             error="No level data available")

    return util.envelope("levels", status="ok", source=SOURCE,
                        data={"levels": rows, "delayed": True})
