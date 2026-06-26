"""Yesterday -> Today Follow-Through (4.7): day-2 continuation of prior movers.

Each run persists today's top gainers (seed) to history/. On the next session it
re-checks those names: are they gapping again pre-market today? Day-2 continuation
is a real small-cap pattern. This is NOT a live scanner panel — it's the persistence
+ continuation check the user's scanner doesn't do. Empty until >=1 prior day stored.
"""
from __future__ import annotations

import glob
import json
import os
from datetime import datetime

import config
import util
from sources import yahoo

SOURCE = "Yahoo screener (day gainers), persisted"


def _seed_today():
    """Fetch today's top gainers and return [{symbol, change_pct, price, prev_close, name}]."""
    resp = util.http_get(
        config.YAHOO_SCREENER, headers={"User-Agent": config.SEC_USER_AGENT}, timeout=20,
        params={"scrIds": "day_gainers", "count": config.FOLLOWTHROUGH_SEED_COUNT},
    )
    quotes = resp.json()["finance"]["result"][0]["quotes"]
    out = []
    for q in quotes:
        out.append({
            "symbol": q.get("symbol"),
            "change_pct": round(q.get("regularMarketChangePercent", 0) or 0, 2),
            "price": q.get("regularMarketPrice"),
            "prev_close": q.get("regularMarketPreviousClose"),
            "name": q.get("shortName"),
        })
    return [r for r in out if r["symbol"]]


def _history_path(date_iso):
    return os.path.join(util.HISTORY_DIR, f"movers_{date_iso}.json")


def _save(date_iso, seed):
    os.makedirs(util.HISTORY_DIR, exist_ok=True)
    with open(_history_path(date_iso), "w", encoding="utf-8") as fh:
        json.dump({"date": date_iso, "movers": seed}, fh, ensure_ascii=False, indent=2)


def _most_recent_prior(today_iso):
    files = sorted(glob.glob(os.path.join(util.HISTORY_DIR, "movers_*.json")))
    prior = [f for f in files if os.path.basename(f) < f"movers_{today_iso}.json"]
    if not prior:
        return None
    return util.read_json(prior[-1])


def build():
    today_iso = util.now_et().date().isoformat()

    # 1) seed + persist today's movers (best effort; seeding failure is non-fatal)
    seed_error = None
    try:
        seed = _seed_today()
        _save(today_iso, seed)
    except Exception as exc:  # noqa: BLE001
        seed, seed_error = [], f"{type(exc).__name__}"

    # 2) check yesterday's movers for day-2 continuation
    prior = _most_recent_prior(today_iso)
    if not prior:
        return util.envelope("followthrough", status="empty", source=SOURCE, data={
            "checked_from": None, "rows": [],
            "note": "No prior session stored yet — follow-through populates after the next run.",
        }, extra={"partial_errors": [seed_error] if seed_error else None})

    rows = []
    for m in prior.get("movers", [])[: config.FOLLOWTHROUGH_SEED_COUNT]:
        sym = m["symbol"]
        intr = yahoo.intraday(sym)
        if not intr:
            rows.append({"symbol": sym, "prior_change_pct": m.get("change_pct"),
                         "available": False})
            continue
        ref = yahoo.prev_close(sym) or intr.get("prev_close")
        last = intr.get("premarket_last") or intr.get("last_price")
        pm = yahoo.pct_change(last, ref)
        rows.append({
            "symbol": sym,
            "prior_change_pct": m.get("change_pct"),
            "available": True,
            "premarket_pct": pm,
            "premarket_last": last,
            "continuation": pm is not None and pm >= config.FOLLOWTHROUGH_GAP_PCT,
            "session": intr.get("session"),
        })

    rows.sort(key=lambda r: (r.get("premarket_pct") is not None,
                             r.get("premarket_pct") or -9e9), reverse=True)
    cont = [r for r in rows if r.get("continuation")]
    return util.envelope("followthrough", status="ok", source=SOURCE, data={
        "checked_from": prior.get("date"),
        "rows": rows,
        "continuation_count": len(cont),
        "gap_threshold_pct": config.FOLLOWTHROUGH_GAP_PCT,
    }, extra={"partial_errors": [seed_error] if seed_error else None})
