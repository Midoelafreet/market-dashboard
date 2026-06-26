"""Earnings Board (4.6): reported last night / this morning + tonight / tomorrow AM.

Many gappers are earnings reactions; this also stops the user holding into a print
unaware. Source: Finnhub earnings calendar. 'hour' = bmo/amc/dmh/'' (often blank).
"""
from __future__ import annotations

from datetime import timedelta

import config
import util
from sources import finnhub_api

SOURCE = "Finnhub earnings calendar"


def _row(e):
    return {
        "symbol": e.get("symbol"),
        "date": e.get("date"),
        "hour": (e.get("hour") or "").lower(),   # bmo | amc | dmh | '' (unknown)
        "eps_estimate": e.get("epsEstimate"),
        "eps_actual": e.get("epsActual"),
        "revenue_estimate": e.get("revenueEstimate"),
        "revenue_actual": e.get("revenueActual"),
    }


def build():
    today = util.now_et().date()
    yest = today - timedelta(days=1)
    tom = today + timedelta(days=1)

    try:
        raw = finnhub_api.earnings_calendar(yest.isoformat(), tom.isoformat())
    except finnhub_api.MissingKey:
        return util.envelope("earnings", status="error", source=SOURCE,
                             error="FINNHUB_API_KEY not set — add it to enable the earnings board")

    buckets = {"last_after_close": [], "today_before_open": [],
               "today_after_close": [], "tomorrow_before_open": [], "other": []}
    for e in raw:
        r = _row(e)
        d, h = r["date"], r["hour"]
        if d == yest.isoformat() and h == "amc":
            buckets["last_after_close"].append(r)
        elif d == today.isoformat() and h == "bmo":
            buckets["today_before_open"].append(r)
        elif d == today.isoformat() and h == "amc":
            buckets["today_after_close"].append(r)
        elif d == tom.isoformat() and h == "bmo":
            buckets["tomorrow_before_open"].append(r)
        else:
            buckets["other"].append(r)

    total = sum(len(v) for v in buckets.values())
    status = "ok" if total else "empty"
    return util.envelope("earnings", status=status, source=SOURCE, data={
        "buckets": buckets,
        "dates": {"yesterday": yest.isoformat(), "today": today.isoformat(),
                  "tomorrow": tom.isoformat()},
        "count": total,
    })
