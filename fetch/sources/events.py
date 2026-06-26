"""Event Schedule (4.2): today's / upcoming high-impact economic releases.

Scheduled DATES come from FRED's release calendar (real, not invented); the clock
time is a labeled convention (e.g. 08:30 ET). Last released value is shown with its
date; an item due today is flagged but its value is marked 'not yet released' until
FRED actually publishes it. This panel exists to stop trading blindly into an 8:30 print.
"""
from __future__ import annotations

import config
import util
from sources import fred_api

SOURCE = "FRED (St. Louis Fed)"


def build():
    today = util.now_et().date().isoformat()
    events, errors = [], []

    for rel in config.FRED_RELEASES:
        try:
            nxt, last = fred_api.next_and_last(rel["release_id"])
        except fred_api.MissingKey:
            return util.envelope("events", status="error", source=SOURCE,
                                 error="FRED_API_KEY not set — add it to enable the event calendar")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{rel['key']}: {type(exc).__name__}")
            nxt = last = None

        last_value = None
        try:
            last_value = fred_api.latest_observation(rel["series_id"])
        except Exception:
            last_value = None

        is_today = nxt == today
        events.append({
            "key": rel["key"],
            "name": rel["name"],
            "impact": rel["impact"],
            "time_et": rel["time_et"],
            "time_note": "conventional release time (confirm on official calendar)",
            "next_date": nxt,
            "is_today": is_today,
            "released_today": False,  # FRED value for *today's* print isn't out pre-market
            "last_release_date": last,
            "last_value": last_value,  # {date, value} of the most recent prior print
        })

    # Today's high-impact items first, then by next date.
    events.sort(key=lambda e: (not e["is_today"], e["next_date"] or "9999-12-31"))
    todays = [e for e in events if e["is_today"]]

    status = "ok" if events else "empty"
    return util.envelope("events", status=status, source=SOURCE, data={
        "events": events,
        "today_count": len(todays),
        "has_high_impact_today": any(e["is_today"] and e["impact"] == "high" for e in events),
    }, extra={"partial_errors": errors or None})
