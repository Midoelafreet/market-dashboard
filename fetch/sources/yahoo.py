"""Free Yahoo Finance chart client — the OHLC source (Finnhub /candle is paywalled).

Provides daily bars and an intraday pre/post-market summary. Results are cached
per run so a symbol used by several panels (regime, sectors, levels) is fetched once.
Unofficial endpoint; every call is wrapped so failures degrade to None, not crashes.
"""
from __future__ import annotations

from datetime import datetime, date

import config
import util

_HEADERS = {"User-Agent": config.SEC_USER_AGENT}
_daily_cache: dict = {}
_intraday_cache: dict = {}


def _chart(symbol, *, rng, interval, prepost=False):
    url = config.YAHOO_CHART.format(symbol=symbol)
    resp = util.http_get(
        url, headers=_HEADERS, timeout=20,
        params={"range": rng, "interval": interval,
                "includePrePost": "true" if prepost else "false"},
    )
    result = resp.json()["chart"]["result"]
    if not result:
        raise ValueError(f"no chart data for {symbol}")
    return result[0]


def daily_bars(symbol, rng="10d"):
    """List of completed daily bars [{date, open, high, low, close}], oldest->newest.

    Today's forming bar (date == today ET) is excluded so 'prior day' is unambiguous.
    Returns [] on failure.
    """
    if symbol in _daily_cache:
        return _daily_cache[symbol]
    bars = []
    try:
        res = _chart(symbol, rng=rng, interval="1d")
        ts = res.get("timestamp", []) or []
        q = res["indicators"]["quote"][0]
        today = util.now_et().date()
        for i, t in enumerate(ts):
            d = datetime.fromtimestamp(t, tz=util.ET).date()
            o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
            if None in (o, h, l, c) or d >= today:
                continue
            bars.append({"date": d.isoformat(), "open": o, "high": h, "low": l, "close": c})
    except Exception:
        bars = []
    _daily_cache[symbol] = bars
    return bars


def intraday(symbol):
    """Pre-market summary: {prev_close, premarket_high, premarket_low, premarket_last,
    last_price, last_iso, session}. Returns None on failure.

    'session' is the trading period the last bar falls in: pre / regular / post / closed.
    premarket_* are computed only from bars inside today's pre-market window.
    """
    if symbol in _intraday_cache:
        return _intraday_cache[symbol]
    out = None
    try:
        res = _chart(symbol, rng="1d", interval="1m", prepost=True)
        meta = res["meta"]
        prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
        ctp = meta.get("currentTradingPeriod", {})
        pre = ctp.get("pre", {})
        reg = ctp.get("regular", {})
        post = ctp.get("post", {})
        ts = res.get("timestamp", []) or []
        q = res["indicators"]["quote"][0]

        pm_highs, pm_lows, pm_last = [], [], None
        last_price, last_iso, last_t = None, None, None
        for i, t in enumerate(ts):
            c = q["close"][i]
            if c is None:
                continue
            last_price, last_t = c, t
            if pre.get("start") is not None and pre["start"] <= t < pre.get("end", 0):
                h, l = q["high"][i], q["low"][i]
                if h is not None:
                    pm_highs.append(h)
                if l is not None:
                    pm_lows.append(l)
                pm_last = c
        if last_t is not None:
            last_iso = util.iso_et(datetime.fromtimestamp(last_t, tz=util.ET))
            if pre.get("start") and pre["start"] <= last_t < pre.get("end", 0):
                session = "pre"
            elif reg.get("start") and reg["start"] <= last_t < reg.get("end", 0):
                session = "regular"
            elif post.get("start") and post["start"] <= last_t < post.get("end", 0):
                session = "post"
            else:
                session = "closed"
        else:
            session = "closed"

        out = {
            "prev_close": prev_close,
            "premarket_high": max(pm_highs) if pm_highs else None,
            "premarket_low": min(pm_lows) if pm_lows else None,
            "premarket_last": pm_last,
            "last_price": last_price,
            "last_iso": last_iso,
            "session": session,
        }
    except Exception:
        out = None
    _intraday_cache[symbol] = out
    return out


def prev_close(symbol):
    """Authoritative last *completed* session close (from daily bars).

    Preferred over intraday meta's chartPreviousClose, which during pre-market can
    lag by one session and skew % change. Falls back to intraday meta, then None.
    """
    bars = daily_bars(symbol)
    if bars:
        return bars[-1]["close"]
    intr = intraday(symbol)
    return intr.get("prev_close") if intr else None


def pct_change(now, base):
    if now is None or base in (None, 0):
        return None
    return round((now - base) / base * 100, 2)
