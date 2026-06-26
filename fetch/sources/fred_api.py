"""Thin FRED client (free key). Latest observation + scheduled release dates.

Release dates use include_release_dates_with_no_data=true so genuinely-scheduled
FUTURE dates are returned (the clock time is a labeled convention, not from FRED).
"""
from __future__ import annotations

import config
import util

BASE = "https://api.stlouisfed.org/fred"


class MissingKey(RuntimeError):
    pass


def _get(path, params):
    if not config.FRED_API_KEY:
        raise MissingKey("FRED_API_KEY not set")
    params = dict(params)
    params.update({"api_key": config.FRED_API_KEY, "file_type": "json"})
    resp = util.http_get(f"{BASE}/{path}", params=params, timeout=20)
    return resp.json()


def latest_observation(series_id):
    """Most recent observation: {date, value} or None."""
    j = _get("series/observations",
             {"series_id": series_id, "sort_order": "desc", "limit": 1})
    obs = j.get("observations", [])
    if not obs or obs[0].get("value") in (None, ".", ""):
        return None
    return {"date": obs[0]["date"], "value": obs[0]["value"]}


def release_dates(release_id, limit=24):
    """All known release dates (incl. scheduled future ones), newest first."""
    j = _get("release/dates",
             {"release_id": release_id, "include_release_dates_with_no_data": "true",
              "sort_order": "desc", "limit": limit})
    return [d["date"] for d in j.get("release_dates", [])]


def next_and_last(release_id):
    """(next_scheduled_date | None, last_released_date | None) relative to today ET."""
    today = util.now_et().date().isoformat()
    dates = release_dates(release_id)
    future = sorted(d for d in dates if d >= today)
    past = sorted((d for d in dates if d < today), reverse=True)
    return (future[0] if future else None, past[0] if past else None)
