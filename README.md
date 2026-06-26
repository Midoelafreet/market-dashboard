# Morning Brief — Pre-Market Trading Dashboard

A daily-updated, **free**, pre-market context dashboard for an intraday momentum trader.
It is the **context / risk / schedule layer** around a paid scanner — it does **not** scan or
rank gappers. Open it during the 4:00–9:00 AM ET pre-market window.

> ⚠️ Informational tool only — **not financial advice**. Data may be delayed. Always confirm
> prices on your broker before trading.

## What it shows

| # | Panel | What it answers |
|---|---|---|
| 4.1 | Market Regime | Risk-on / mixed / risk-off tone (SPY/QQQ/VIX) |
| 4.2 | Event Schedule | Today's 8:30/10:00/2:00 ET landmines (CPI, jobs, FOMC) |
| 4.3 | Catalyst & News | Today/yesterday headlines by ticker |
| 4.4 | SEC Dilution Flags | Recent S-1/S-3/424B5/ATM/reverse-split filings |
| 4.5 | Sector Momentum | Sector ETF relative strength heatmap |
| 4.6 | Earnings Board | Last night / this morning / tonight / tomorrow AM |
| 4.7 | Follow-Through | Yesterday's movers gapping again today |
| 4.8 | Key Levels | Prior close / PDH-PDL / pre-market H-L for indices + watchlist |
| 4.9 | Halts | Live halts with spoken alerts + honest countdowns |

## Architecture

- **`fetch/`** — Python script. Calls each free source, normalizes, writes `data/*.json`.
- **Front-end** — plain HTML/CSS/JS. Reads `data/*.json`. No build step.
- **Halts panel** — also polls the Nasdaq halt feed **live in the browser** while open.
- **Automation** — GitHub Actions cron runs the fetch a few times each morning (Phase 5).

Every panel fails independently: one dead source shows a "data unavailable" card, the rest work.

## Local setup (Windows)

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure secrets
copy .env.example .env
#    then edit .env and paste your free API keys

# 3. Run the fetch (writes data/*.json)
python fetch/main.py

# 4. Serve the site locally (a static server is required so fetch() can read JSON)
python -m http.server 8000
#    open http://localhost:8000
```

## Free API keys (one-time signup)

| Variable | Where to get it | Free limit |
|---|---|---|
| `SEC_USER_AGENT` | No signup — just a real name + email | ~10 req/sec |
| `FRED_API_KEY` | https://fred.stlouisfed.org/docs/api/api_key.html | generous |
| `FINNHUB_API_KEY` | https://finnhub.io/register | ~60 calls/min |
| `ALPHAVANTAGE_API_KEY` | https://www.alphavantage.co/support/#api-key (optional) | ~25 calls/day |

Keys live in `.env` locally and in GitHub repo **Secrets** in production. They are never
committed or logged. `.env` is git-ignored.

## Editing your watchlist

Edit `config/watchlist.json` — recurring large-caps for Key Levels, and an optional ticker
filter for the SEC dilution panel.

## Build status

- [x] Phase 0 — Scaffold + config
- [x] Phase 1 — SEC EDGAR + Nasdaq halts pipeline
- [x] Phase 2 — FRED + Finnhub modules
- [ ] Phase 3 — Front-end panels
- [ ] Phase 4 — Live halts panel (spoken alerts + countdowns)
- [ ] Phase 5 — GitHub Actions cron + Pages deploy

## Data sources & terms

SEC EDGAR, Nasdaq Trade Halt RSS, FRED, Finnhub, Alpha Vantage (optional). All free tiers.
Data is used as-is and never altered or misrepresented (esp. Nasdaq halt data). Quotes are
delayed and labeled as such.
