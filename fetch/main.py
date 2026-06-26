"""Orchestrator: run every data module in isolation and write data/*.json.

A module failing (exception) never aborts the run or blanks the page — we write an
honest 'error' envelope for that module and continue. Run: `python fetch/main.py`.
"""
from __future__ import annotations

import sys
import os

# Ensure this directory is importable when run as a script.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import util  # noqa: E402
from sources import (  # noqa: E402
    nasdaq_halts, sec_edgar, regime, events, news, earnings,
    sectors, followthrough, levels,
)

# (module_name, source_label, build_callable) — order roughly = morning priority.
MODULES = [
    ("regime", regime.SOURCE, regime.build),
    ("events", events.SOURCE, events.build),
    ("news", news.SOURCE, news.build),
    ("sec", sec_edgar.SOURCE, sec_edgar.build),
    ("sectors", sectors.SOURCE, sectors.build),
    ("earnings", earnings.SOURCE, earnings.build),
    ("followthrough", followthrough.SOURCE, followthrough.build),
    ("levels", levels.SOURCE, levels.build),
    ("halts", nasdaq_halts.SOURCE, nasdaq_halts.build),
]


def run():
    results = []
    for name, source, build in MODULES:
        try:
            payload = build()
        except Exception as exc:  # noqa: BLE001 - isolate every module failure
            payload = util.error_envelope(name, source, exc)
        path = util.write_json(name, payload)
        results.append((name, payload.get("status"), payload.get("error")))
        count = payload.get("data", {}).get("count")
        suffix = f" ({count} items)" if count is not None else ""
        print(f"  [{payload.get('status'):<5}] {name:<8} -> {os.path.relpath(path, util.PROJECT_ROOT)}{suffix}"
              + (f"  ERROR: {payload.get('error')}" if payload.get("error") else ""))

    # meta.json: overall run summary for the front-end header
    util.write_json("meta", {
        "generated_at": util.iso_et(util.now_et()),
        "as_of_et": util.fmt_et(util.now_et()),
        "modules": {name: {"status": status, "error": error} for name, status, error in results},
    })
    return results


if __name__ == "__main__":
    print(f"Morning Brief fetch @ {util.fmt_et(util.now_et())}")
    run()
    print("done.")
