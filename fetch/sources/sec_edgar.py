"""SEC EDGAR -> dilution / capital-raise risk flags.

Two complementary sources, both free, both requiring the mandatory User-Agent header:

1. browse-edgar `getcurrent` Atom feeds, one per dilution form family (S-1, S-3,
   424B5, ...). Reliable, real-time list of the latest such filings across all issuers.
2. Full-text search (efts.sec.gov) for keyword events that aren't a single form type:
   reverse splits and at-the-market offerings. Noisier, so clearly labeled as keyword
   matches over a short recent window.

Tickers are attached via SEC's company_tickers.json (CIK <-> ticker) when available.
Honest states: distinguishes 'empty' (no recent filings) from 'error' (EDGAR down).
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET

import config
import util

SOURCE = "SEC EDGAR"
GETCURRENT_URL = "https://www.sec.gov/cgi-bin/browse-edgar"
FTS_URL = "https://efts.sec.gov/LATEST/search-index"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
REQ_SPACING = 0.2  # seconds between SEC requests (well under the ~10 req/s limit)

_TITLE_RE = re.compile(r"^(?P<form>.+?)\s+-\s+(?P<company>.*?)\s+\((?P<cik>\d{10})\)")


def _headers():
    return {"User-Agent": config.SEC_USER_AGENT, "Accept-Encoding": "gzip, deflate"}


def _cik_to_ticker_map():
    """CIK(int) -> ticker, from SEC's company_tickers.json. Returns {} on failure (non-fatal)."""
    try:
        resp = util.http_get(TICKERS_URL, headers=_headers(), timeout=20)
        raw = resp.json()
        return {int(row["cik_str"]): row["ticker"].upper() for row in raw.values()}
    except Exception:
        return {}


def _form_family(form: str) -> str:
    """Map a specific form (S-3ASR, S-1/A) to its configured family key (S-3, S-1)."""
    form = form.upper()
    for fam in config.SEC_FORM_FLAGS:
        if form.startswith(fam):
            return fam
    return form


def _fetch_getcurrent(form_type, cik_ticker):
    """Parse the getcurrent Atom feed for one form family into filing records."""
    resp = util.http_get(
        GETCURRENT_URL, headers=_headers(), timeout=20,
        params={"action": "getcurrent", "type": form_type, "company": "",
                "dateb": "", "owner": "include", "count": "40", "output": "atom"},
    )
    root = ET.fromstring(resp.content)
    out = []
    for entry in root.iter(f"{ATOM_NS}entry"):
        title = (entry.findtext(f"{ATOM_NS}title") or "").strip()
        m = _TITLE_RE.match(title)
        if not m:
            continue
        form = m.group("form").strip()
        company = m.group("company").strip()
        cik = int(m.group("cik"))
        link_el = entry.find(f"{ATOM_NS}link")
        url = link_el.get("href") if link_el is not None else None
        updated = (entry.findtext(f"{ATOM_NS}updated") or "").strip()
        try:
            filed_dt = datetime.fromisoformat(updated)
        except ValueError:
            filed_dt = None
        fam = _form_family(form)
        out.append({
            "form": form,
            "form_family": fam,
            "company": company,
            "ticker": cik_ticker.get(cik),
            "cik": cik,
            "filed_iso": util.iso_et(filed_dt),
            "filed_et": util.fmt_et(filed_dt),
            "url": url,
            "flag": "possible_dilution",
            "flag_reason": config.SEC_FORM_FLAGS.get(fam, f"{form} filing"),
            "source_kind": "filing_index",
        })
    return out


def _fetch_fts(spec, cik_ticker):
    """Full-text keyword search over a short recent window -> filing records."""
    end = util.now_et().date()
    start = end - timedelta(days=config.SEC_FTS_WINDOW_DAYS)
    resp = util.http_get(
        FTS_URL, headers=_headers(), timeout=25,
        params={"q": spec["q"], "forms": spec["forms"],
                "startdt": start.isoformat(), "enddt": end.isoformat()},
    )
    hits = resp.json().get("hits", {}).get("hits", [])
    out = []
    for hit in hits[: spec["cap"]]:
        src = hit.get("_source", {})
        adsh = src.get("adsh", "")
        ciks = src.get("ciks") or ["0"]
        cik = int(ciks[0])
        name = (src.get("display_names") or ["—"])[0]
        ticker = cik_ticker.get(cik)
        if not ticker:
            tm = re.search(r"\(([A-Z]{1,6})\)", name)
            ticker = tm.group(1) if tm else None
        file_date = src.get("file_date")
        try:
            filed_dt = datetime.fromisoformat(file_date).replace(tzinfo=util.ET) if file_date else None
        except ValueError:
            filed_dt = None
        adsh_nodash = adsh.replace("-", "")
        url = (f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh_nodash}/{adsh}-index.htm"
               if adsh else None)
        out.append({
            "form": src.get("form", ""),
            "form_family": src.get("form", ""),
            "company": re.sub(r"\s*\(CIK.*?\)", "", name).strip(),
            "ticker": ticker,
            "cik": cik,
            "filed_iso": util.iso_et(filed_dt),
            "filed_et": util.fmt_et(filed_dt),
            "url": url,
            "flag": spec["flag"],
            "flag_reason": spec["label"] + " (keyword match in filing text)",
            "source_kind": "full_text_search",
        })
    return out


def build():
    cik_ticker = _cik_to_ticker_map()

    filings = []
    errors = []

    for form_type in config.SEC_FORM_TYPES:
        try:
            filings.extend(_fetch_getcurrent(form_type, cik_ticker))
        except Exception as exc:  # one form family failing must not kill the module
            errors.append(f"getcurrent {form_type}: {type(exc).__name__}")
        time.sleep(REQ_SPACING)

    for spec in config.SEC_FTS_QUERIES:
        try:
            filings.extend(_fetch_fts(spec, cik_ticker))
        except Exception as exc:
            errors.append(f"fts {spec['flag']}: {type(exc).__name__}")
        time.sleep(REQ_SPACING)

    # de-dup by (cik, accession-ish url); keep first occurrence
    seen, deduped = set(), []
    for f in filings:
        key = (f["cik"], f.get("url"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(f)

    # optional ticker filter from watchlist
    if config.SEC_TICKER_FILTER:
        deduped = [f for f in deduped if (f.get("ticker") or "").upper() in config.SEC_TICKER_FILTER]

    deduped.sort(key=lambda f: f["filed_iso"] or "", reverse=True)

    # If every sub-request failed and we have nothing, that's an error state, not empty.
    if not deduped and errors and len(errors) >= len(config.SEC_FORM_TYPES):
        return util.envelope("sec", status="error", source=SOURCE,
                             error="; ".join(errors[:4]))

    status = "ok" if deduped else "empty"
    counts = {}
    for f in deduped:
        counts[f["flag"]] = counts.get(f["flag"], 0) + 1

    return util.envelope(
        "sec", status=status, source=SOURCE,
        data={"filings": deduped, "count": len(deduped), "counts": counts},
        extra={"partial_errors": errors or None},
    )


if __name__ == "__main__":
    import json
    print(json.dumps(build(), indent=2)[:3000])
