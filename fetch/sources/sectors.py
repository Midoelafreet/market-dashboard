"""Sector Momentum (4.5): rank sector ETFs by pre-market / 1-day / 5-day performance.

Missing data per ETF is reported as null (front-end greys it), never zeroed.
"""
from __future__ import annotations

import config
import util
from sources import yahoo

SOURCE = "Yahoo Finance (delayed)"


def _sector(symbol):
    bars = yahoo.daily_bars(symbol, rng="10d")  # completed sessions, oldest->newest
    intr = yahoo.intraday(symbol)

    prev_close = bars[-1]["close"] if bars else (intr.get("prev_close") if intr else None)
    one_day = yahoo.pct_change(bars[-1]["close"], bars[-2]["close"]) if len(bars) >= 2 else None
    five_day = yahoo.pct_change(bars[-1]["close"], bars[-6]["close"]) if len(bars) >= 6 else None

    pm_last = (intr.get("premarket_last") or intr.get("last_price")) if intr else None
    premarket = yahoo.pct_change(pm_last, prev_close)

    available = any(v is not None for v in (premarket, one_day, five_day))
    return {
        "symbol": symbol,
        "available": available,
        "premarket_pct": premarket,
        "one_day_pct": one_day,
        "five_day_pct": five_day,
    }


def build():
    etfs = config.SECTOR_ETFS or []
    rows = [_sector(s) for s in etfs]

    if not any(r["available"] for r in rows):
        return util.envelope("sectors", status="error", source=SOURCE,
                             error="No sector ETF data available")

    # Rank by pre-market when present, else by 1-day. Unavailable rows sink to the bottom.
    def key(r):
        v = r["premarket_pct"]
        if v is None:
            v = r["one_day_pct"]
        return (v is not None, v if v is not None else -9e9)

    rows.sort(key=key, reverse=True)
    return util.envelope("sectors", status="ok", source=SOURCE,
                        data={"sectors": rows, "delayed": True})
