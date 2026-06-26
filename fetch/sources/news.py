"""Catalyst & News (4.3): general market headlines + per-watchlist-ticker news.

Finnhub for general + company news; optional free Google News RSS per ticker.
Headlines only (title + source + ET timestamp + link out) — never article text.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import feedparser

import config
import util
from sources import finnhub_api

SOURCE = "Finnhub + Google News RSS"


def _ts_to_et(epoch):
    try:
        return util.iso_et(datetime.fromtimestamp(int(epoch), tz=util.UTC))
    except Exception:
        return None


def _finnhub_general(limit):
    items = []
    for a in finnhub_api.general_news()[:limit]:
        items.append({
            "headline": a.get("headline"),
            "source": a.get("source"),
            "url": a.get("url"),
            "datetime_iso": _ts_to_et(a.get("datetime")),
            "tickers": [t for t in (a.get("related") or "").split(",") if t],
            "provider": "Finnhub",
        })
    return items


def _finnhub_company(symbol, date_from, date_to):
    items = []
    for a in finnhub_api.company_news(symbol, date_from, date_to):
        items.append({
            "headline": a.get("headline"), "source": a.get("source"),
            "url": a.get("url"), "datetime_iso": _ts_to_et(a.get("datetime")),
            "provider": "Finnhub",
        })
    return items


def _google_news(symbol):
    """Best-effort free supplement; failures are swallowed."""
    out = []
    try:
        url = config.GOOGLE_NEWS_RSS.format(q=f"{symbol}+stock")
        resp = util.http_get(url, headers={"User-Agent": config.SEC_USER_AGENT}, timeout=15)
        feed = feedparser.parse(resp.content)
        for e in feed.entries[: config.GOOGLE_NEWS_PER_TICKER]:
            iso = None
            if getattr(e, "published_parsed", None):
                iso = util.iso_et(datetime(*e.published_parsed[:6], tzinfo=util.UTC))
            out.append({"headline": e.get("title"), "source": "Google News",
                        "url": e.get("link"), "datetime_iso": iso, "provider": "GoogleNews"})
    except Exception:
        pass
    return out


def _dedupe(items):
    seen, out = set(), []
    for it in items:
        key = (it.get("headline") or "").strip().lower()[:80]
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def build():
    today = util.now_et().date()
    date_from = (today - timedelta(days=1)).isoformat()
    date_to = today.isoformat()

    # General market news (Finnhub). If the key is missing, the whole panel says so.
    try:
        general = _finnhub_general(config.GENERAL_NEWS_LIMIT)
    except finnhub_api.MissingKey:
        return util.envelope("news", status="error", source=SOURCE,
                             error="FINNHUB_API_KEY not set — add it to enable the news feed")

    by_ticker, errors = [], []
    for sym in (config.WATCHLIST or []):
        items = []
        try:
            items += _finnhub_company(sym, date_from, date_to)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{sym}: {type(exc).__name__}")
        if config.USE_GOOGLE_NEWS:
            items += _google_news(sym)
        items = _dedupe(items)
        items.sort(key=lambda x: x["datetime_iso"] or "", reverse=True)
        if items:
            by_ticker.append({"ticker": sym, "items": items[:8]})

    general = _dedupe(general)
    general.sort(key=lambda x: x["datetime_iso"] or "", reverse=True)

    status = "ok" if (general or by_ticker) else "empty"
    return util.envelope("news", status=status, source=SOURCE, data={
        "general": general,
        "by_ticker": by_ticker,
        "window": {"from": date_from, "to": date_to},
    }, extra={"partial_errors": errors or None})
