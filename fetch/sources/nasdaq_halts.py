"""Nasdaq Trade Halt RSS -> normalized halts snapshot (server-side).

The live front-end panel ALSO polls this feed in the browser; this server snapshot
gives the page real data on first load. Per Nasdaq terms the data is passed through
unaltered. Feed times are US/Eastern.

countdown_kind tells the front-end how to render a timer, honestly:
  'scheduled'     -> feed gave a real resumption time; count down to it
  'luld_estimate' -> LULD volatility pause, no posted time; show labeled ~5-min estimate
  'indefinite'    -> news-pending / regulatory / unknown; show "awaiting news", NO timer
"""
from __future__ import annotations

from datetime import datetime
from xml.etree import ElementTree as ET

import config
import util

FEED_URL = "https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts"
SOURCE = "Nasdaq Trade Halt RSS"
LULD_ESTIMATE_SECONDS = 5 * 60


def _localname(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse_et(date_str: str | None, time_str: str | None) -> datetime | None:
    """Combine a 'MM/DD/YYYY' date and 'HH:MM:SS(.fff)' time (ET) into a datetime."""
    date_str = (date_str or "").strip()
    time_str = (time_str or "").strip()
    if not date_str or not time_str:
        return None
    for tfmt in ("%H:%M:%S.%f", "%H:%M:%S", "%H:%M"):
        try:
            dt = datetime.strptime(f"{date_str} {time_str}", f"%m/%d/%Y {tfmt}")
            return dt.replace(tzinfo=util.ET)
        except ValueError:
            continue
    return None


def _item_fields(item) -> dict:
    out = {}
    for child in item:
        out[_localname(child.tag)] = (child.text or "").strip()
    return out


def build():
    resp = util.http_get(FEED_URL, headers={"User-Agent": config.SEC_USER_AGENT}, timeout=20)
    root = ET.fromstring(resp.content)

    halts = []
    for item in root.iter("item"):
        f = _item_fields(item)
        symbol = f.get("IssueSymbol") or f.get("title") or ""
        if not symbol:
            continue

        code = f.get("ReasonCode", "")
        label, category = config.halt_code_meaning(code)

        halt_dt = _parse_et(f.get("HaltDate"), f.get("HaltTime"))
        # Prefer the trade resumption time; fall back to the quote resumption time.
        resume_dt = (_parse_et(f.get("ResumptionDate"), f.get("ResumptionTradeTime"))
                     or _parse_et(f.get("ResumptionDate"), f.get("ResumptionQuoteTime")))

        if resume_dt is not None:
            countdown_kind = "scheduled"
        elif category == "luld":
            countdown_kind = "luld_estimate"
        else:
            countdown_kind = "indefinite"

        halts.append({
            "symbol": symbol.upper(),
            "name": f.get("IssueName", ""),
            "market": f.get("Market", ""),
            "reason_code": code,
            "reason_label": label,
            "category": category,
            "pause_threshold_price": f.get("PauseThresholdPrice") or None,
            "halt_iso": util.iso_et(halt_dt),
            "halt_et": util.fmt_et(halt_dt),
            "resumption_iso": util.iso_et(resume_dt),
            "resumption_et": util.fmt_et(resume_dt),
            "has_resumption": resume_dt is not None,
            "countdown_kind": countdown_kind,
            "luld_estimate_seconds": LULD_ESTIMATE_SECONDS if countdown_kind == "luld_estimate" else None,
            # stable id for client-side de-dup of spoken alerts
            "id": f"{symbol.upper()}|{f.get('HaltDate','')}|{f.get('HaltTime','')}|{code}",
        })

    # newest halts first
    halts.sort(key=lambda h: h["halt_iso"] or "", reverse=True)

    status = "ok" if halts else "empty"
    return util.envelope(
        "halts", status=status, source=SOURCE,
        data={"halts": halts, "count": len(halts)},
    )


if __name__ == "__main__":
    import json
    print(json.dumps(build(), indent=2)[:2000])
