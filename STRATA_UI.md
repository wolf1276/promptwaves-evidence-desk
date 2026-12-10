# Strata release preview

The public build serves the landing page at `/` and the research workspace at `/desk`. The local preview uses built assets and the Vercel API adapter.

```sh
node prepare-vercel.mjs
STRATA_SNAPSHOT_FILE=exports/research-export.json \
STRATA_HISTORY_FILE=data/nse-prices-baseline4.json \
PORT=8021 .venv/bin/python preview_strata.py
```

Add `NSE_LIVE_DEMO=1` for Yahoo Finance quotes. Omit `STRATA_HISTORY_FILE` to use the same provider-backed daily history path as production. The forecast needs an existing sealed snapshot. Market observations and issuer sources can be inspected separately.

| Interface | Behavior |
| --- | --- |
| `GET /api/export` | Frozen forecast, paper allocation, historical evaluation, sources and baseline fingerprint. |
| `GET /api/live-quote?symbol=INFY.NS` | Allow-listed ticker, minute observation with original IST timestamp, and up to 120 common completed daily closes against Nifty 50. Status distinguishes cached, delayed, outside-hours, and unavailable observations. |
| `GET /api/evidence?symbol=INFY.NS` | Dated issuer passage or headline records for the selected ticker. |
| `POST /api/review` | Accepts `symbol`, `text` and optional `source_id` (approved ID or exact URL). Reports Verified, Unverified, Contradicted or Excluded. Verified issuer material runs the deterministic evidence rules and, for a forecast ticker, the paper sizing checks. |
| `GET /api/evaluation` | Preserved aggregate point-in-time study output loaded under Methodology. |
| `GET /api/rbi-replay` | A dated RBI resolution for the historical stress scenario. The baseline is frozen. |

Run `PLAYWRIGHT_MODULE=/path/to/playwright node scripts_a11y_check.mjs http://127.0.0.1:8021` against the local chart and API. Set `STRATA_EXPECT_LIVE=1` to require actual timestamped provider quotes. The test opens a fresh browser context and exercises ticker isolation, citations, new trusted and excluded inputs, immutable before/after values, portfolio, JSON export, failure states and mobile layout. See [README.md](README.md) for the workflow and limitations.
