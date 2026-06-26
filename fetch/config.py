"""Configuration: env loading, watchlist, and reference maps (halt codes, SEC forms).

Secrets come from .env locally (python-dotenv) or the process environment in CI.
Keys are never logged or written to output.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

import util

load_dotenv(os.path.join(util.PROJECT_ROOT, ".env"))

# --- secrets / identity ----------------------------------------------------
# SEC requires a real name + email or it blocks requests.
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "").strip().strip('"') \
    or "MorningBrief Dashboard (no-contact-set)"
FRED_API_KEY = os.getenv("FRED_API_KEY", "").strip()
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "").strip()
ALPHAVANTAGE_API_KEY = os.getenv("ALPHAVANTAGE_API_KEY", "").strip()

# --- watchlist -------------------------------------------------------------
_WATCHLIST = util.read_json(os.path.join(util.CONFIG_DIR, "watchlist.json"), default={}) or {}
INDICES = _WATCHLIST.get("indices", ["SPY", "QQQ"])
VIX_SYMBOL = _WATCHLIST.get("vix_symbol", "VIX")
WATCHLIST = _WATCHLIST.get("watchlist", [])
SECTOR_ETFS = _WATCHLIST.get("sector_etfs", [])
SEC_TICKER_FILTER = [t.upper() for t in _WATCHLIST.get("sec_ticker_filter", [])]

# --- SEC dilution form types (getcurrent uses prefix matching) -------------
# S-3 also catches S-3/A and S-3ASR; S-1 catches S-1/A; etc.
# 424B3 is intentionally excluded: it's dominated by big-bank structured-note
# noise, not the small/large-cap capital raises this panel cares about.
SEC_FORM_TYPES = ["S-1", "S-3", "424B5", "F-1", "F-3"]

# Human-readable risk reason per form family.
SEC_FORM_FLAGS = {
    "S-1": "New registration statement — potential future dilution",
    "F-1": "Foreign new registration — potential future dilution",
    "S-3": "Shelf registration — enables future capital raises (dilution)",
    "F-3": "Foreign shelf registration — enables future dilution",
    "424B5": "Prospectus supplement (424B5) — active/priced offering (dilution)",
}

# Full-text-search keyword flags (noisier; clearly labeled as keyword matches).
SEC_FTS_QUERIES = [
    {"label": "Reverse split mentioned", "flag": "reverse_split",
     "q": '"reverse stock split"', "forms": "8-K", "cap": 12},
    {"label": "At-the-market offering mentioned", "flag": "atm_offering",
     "q": '"at-the-market offering"', "forms": "8-K,424B5", "cap": 12},
]
SEC_FTS_WINDOW_DAYS = 4  # how far back FTS keyword scans look

# --- Nasdaq halt reason codes ---------------------------------------------
# category drives the front-end countdown logic:
#   'luld'        -> may show a labeled ~5-min ESTIMATE if no resumption time
#   anything else -> 'indefinite' unless the feed gives a real resumption time
# Only documented volatility-pause codes get the estimate. Everything uncertain
# stays indefinite so we never invent a timer.
HALT_REASON_CODES = {
    "LUDP": ("Volatility Trading Pause (LULD)", "luld"),
    "LUDS": ("Volatility Trading Pause — Straddle Condition (LULD)", "luld"),
    "T1": ("Halt — News Pending", "news"),
    "T2": ("Halt — News Dissemination", "news"),
    "T3": ("News and Resumption Times", "news"),
    "T6": ("Halt — Extraordinary Market Activity", "regulatory"),
    "T7": ("Single-Stock Trading Pause / Quotation-Only", "regulatory"),
    "T8": ("Halt — ETF", "other"),
    "T12": ("Halt — Additional Information Requested", "regulatory"),
    "H4": ("Halt — Non-compliance", "regulatory"),
    "H9": ("Halt — Filings Not Current", "regulatory"),
    "H10": ("Halt — SEC Trading Suspension", "regulatory"),
    "H11": ("Halt — Regulatory Concern", "regulatory"),
    "O1": ("Operational Halt — contact Market Operations", "operational"),
    "IPO1": ("IPO Issue Not Yet Trading", "ipo"),
    "IPOQ": ("IPO Released for Quotation", "resumption"),
    "M1": ("Corporate Action", "other"),
    "M2": ("Quotation Not Available", "other"),
    "MWC1": ("Market-Wide Circuit Breaker — Level 1", "market_wide"),
    "MWC2": ("Market-Wide Circuit Breaker — Level 2", "market_wide"),
    "MWC3": ("Market-Wide Circuit Breaker — Level 3", "market_wide"),
    "MWC0": ("Market-Wide Circuit Breaker — Carried Over", "market_wide"),
    "R1": ("Resumption — issuer in compliance", "resumption"),
    "R4": ("Resumption — qualifications resolved", "resumption"),
    "C3": ("Resumption — issuer news disseminated", "resumption"),
    "C4": ("Resumption — qualifications resolved", "resumption"),
    "D": ("Security deletion / not halted", "other"),
}


def halt_code_meaning(code: str):
    """Return (human_label, category) for a halt/resumption reason code."""
    code = (code or "").strip().upper()
    if code in HALT_REASON_CODES:
        return HALT_REASON_CODES[code]
    return (f"Halt/resumption code {code or '—'} (see Nasdaq)", "other")
