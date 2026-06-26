"""Thin Finnhub client (free tier). Raises MissingKey when no key is configured so
callers can render an honest 'add your Finnhub key' state instead of a fake one."""
from __future__ import annotations

import config
import util


class MissingKey(RuntimeError):
    pass


def _get(path, params=None):
    if not config.FINNHUB_API_KEY:
        raise MissingKey("FINNHUB_API_KEY not set")
    params = dict(params or {})
    params["token"] = config.FINNHUB_API_KEY
    resp = util.http_get(f"{config.FINNHUB_BASE}/{path}", params=params, timeout=20)
    return resp.json()


def quote(symbol):
    """{c,d,dp,h,l,o,pc,t} — current, change, %change, high, low, open, prevclose, ts."""
    return _get("quote", {"symbol": symbol})


def general_news(category="general"):
    return _get("news", {"category": category})


def company_news(symbol, date_from, date_to):
    return _get("company-news", {"symbol": symbol, "from": date_from, "to": date_to})


def earnings_calendar(date_from, date_to):
    j = _get("calendar/earnings", {"from": date_from, "to": date_to})
    return j.get("earningsCalendar", []) or []
