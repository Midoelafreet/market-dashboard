"""Shared utilities: ET time handling, resilient HTTP, JSON envelopes + atomic writes.

Every module produces a standard envelope so the front-end can render an honest
state (ok / empty / error) for each panel independently. Times are always ET.
"""
from __future__ import annotations

import json
import os
import time
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")

# --- paths -----------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
HISTORY_DIR = os.path.join(PROJECT_ROOT, "history")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")


# --- time helpers ----------------------------------------------------------
def now_et() -> datetime:
    return datetime.now(tz=ET)


def to_et(dt: datetime) -> datetime:
    """Convert any aware datetime to ET. Naive datetimes are assumed to be ET."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ET)
    return dt.astimezone(ET)


def fmt_et(dt: datetime | None) -> str | None:
    """Human-readable ET string, e.g. '2026-06-26 08:15:23 ET'."""
    if dt is None:
        return None
    return to_et(dt).strftime("%Y-%m-%d %H:%M:%S ET")


def iso_et(dt: datetime | None) -> str | None:
    """Machine-readable ISO-8601 with ET offset (front-end builds live countdowns from this)."""
    if dt is None:
        return None
    return to_et(dt).isoformat()


# --- HTTP ------------------------------------------------------------------
_SESSION = requests.Session()


def http_get(url, *, headers=None, params=None, timeout=20, retries=3, backoff=1.5):
    """GET with retry/backoff on transient errors (429, 5xx, connection issues).

    Raises the last exception / raises_for_status on permanent failure so the
    caller can record an honest 'unavailable' state. Never returns a bad body.
    """
    last_exc = None
    for attempt in range(retries):
        try:
            resp = _SESSION.get(url, headers=headers, params=params, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"{resp.status_code} from {url}")
            resp.raise_for_status()
            return resp
        except Exception as exc:  # noqa: BLE001 - we genuinely want to retry on anything transient
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(backoff * (attempt + 1))
    raise last_exc


# --- envelopes -------------------------------------------------------------
def envelope(module, *, status, source, data=None, error=None, extra=None):
    """Standard JSON envelope written for every module.

    status: 'ok' | 'empty' | 'error'
    """
    now = now_et()
    env = {
        "module": module,
        "status": status,
        "source": source,
        "error": error,
        "as_of_et": fmt_et(now),
        "generated_at": iso_et(now),
        "data": data if data is not None else {},
    }
    if extra:
        env.update(extra)
    return env


def error_envelope(module, source, exc):
    return envelope(module, status="error", source=source, error=f"{type(exc).__name__}: {exc}")


# --- IO --------------------------------------------------------------------
def write_json(name, payload):
    """Atomically write data/<name>.json (write temp + os.replace)."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, f"{name}.json")
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return default
