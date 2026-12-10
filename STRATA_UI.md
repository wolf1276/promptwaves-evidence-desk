# Strata judge preview

Open <http://127.0.0.1:8018/>. The judge interface lives in the local `codex/strata-judge-ui` worktree. The historical preview uses the existing integrity-checked forecast and the existing historical Yahoo Finance artifact. It serves the output of the Vercel build through the same Python API handler used by Vercel.

```sh
cd ~/Projects/promptwaves-strata-ui
node prepare-vercel.mjs
STRATA_SNAPSHOT_FILE=exports/research-export.json \
STRATA_HISTORY_FILE=../promptwaves-evidence-desk/data/nse-prices-baseline4.json \
PORT=8018 python3 preview_strata.py
```

After Gemini's quote-provider changes are integrated, add `NSE_LIVE_DEMO=1` and run the preview with `../promptwaves-evidence-desk/.venv/bin/python` (the existing environment with `requirements-market.txt`). The snapshot and price artifacts are local, ignored files. The public build does not bundle them. Historical preview works without provider dependencies.

## 60-second judge sequence

1. **0–15 s** · Open Research. Select `TCS.NS` and read the historical close, IST observation date, and provider. It has market history and no validated forecast. Use Back to return to Infosys.
2. **15–25 s** · Open `INFY-Q2-REVENUE`. The drawer shows a verbatim excerpt, publication date, location, and source link. Press Escape to return to the citation.
3. **25–45 s** · Open Judge Mode and paste “Infosys says profit will double next quarter.” Click **Review & rerun**. The curated verifier excludes the item as unverified. The frozen forecast stays 50% and paper exposure stays 0%.
4. **45–60 s** · Open Portfolio and download the forecast and portfolio JSON. Find the 100% cash allocation, unchanged baseline fingerprint, and separately labeled historical RBI stress replay.

The cited filing, altered claim, and cited RBI replay buttons are also available on Judge Mode. Matching a curated record does not imply a new forecast. The dated RBI release confirms the policy change. [Infosys issuer filing](https://www.infosys.com/investors/documents/exchange-filings/2026/outcome-board-meeting23oct2026.pdf#page=33) · [RBI policy statement](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64116)

## Adapter contract

| Interface | Input and output |
| --- | --- |
| `GET /api/export` | The existing `read_snapshot` contract. One dated, integrity-checked research export with `symbol`, `version`, `snapshot_sha256`, `forecast`, `portfolio`, `evaluation`, `evidence`, and `debate`. The UI binds the forecast and review to that exact symbol. To support forecasts for more tickers, supply an integrity-checked release per symbol and route review and export to the matching release. Do not treat diagnostic `evaluation.symbols` values as public forecasts. |
| `GET /api/live-quote?symbol=INFY.NS` | The allow-listed ticker is passed to Gemini's existing `market.fetch_live_market_quote`. Keep the symbol, finite `symbol_quote.last_price`, original `symbol_quote.quote_timestamp_ist`, `source`, delay text and flags. Set `cached: true` if delivering a cached observation, and preserve its original observation timestamp. An unavailable quote has `enabled: false` and a reason. |
| Historical comparison | Set `STRATA_HISTORY_FILE` to the authorized provider artifact with `provider`, `retrieved_at`, and `prices` keyed by ticker and ISO session date, including `^NSEI`. The adapter returns up to 120 common daily-close sessions, in ascending order. The UI normalizes both series at 100 for the selected range. Supply redistributable history for any hosted preview. |
| `POST /api/review` | Existing curated verifier and RBI replay. Pass `text` and optional `source_id`. It returns decision, reason, before/after signatures, forecast, portfolio, and any matched source or optional scenario. Arbitrary submitted references are never fetched. The UI displays the scenario alongside the unchanged baseline. |
| Evidence metadata | Existing records retain `excerpt`, publication date, locator, and original HTTPS URL. Supply optional `passage`, `title`, and `publisher` for verbatim text and metadata. The UI includes short checked excerpts for the two available Infosys filing claims. Other records without a verbatim field show their exact curated wording. |
| UI export | A JSON envelope with `baseline` (the unchanged validated API payload), `market_observation` (the quote/history response with original provenance), and `scenario` (the displayed stress overlay, or null). |

## Changes and verification

- The original repository landing page is restored at `/`. The desk HTML and CSS provide the light workspace, responsive sidebar, and card layout. `desk.js` renders Research, Judge Mode, Portfolio, evidence, and export. `desk-api.js` handles requests.
- `market_view.py`, `app.py`, `api/index.py`, `vercel.json`, and `preview_strata.py` connect the existing services and serve the built pages locally. The branch calls Gemini’s provider when available. Its uncommitted implementation was used in the local integration preview and is excluded from the UI commit.
- `python3 -m unittest -q` passed 21 tests. The added check covers common-date history, the allow-list, and a provider exception with dated historical fallback.
- The Chromium review test passed against the Vercel build and handler. It checks browser Back, unsupported ticker, no forecast or evidence, evidence Escape and return focus, input validation, fixed baseline after rejection, policy replay, export consistency, four mobile layouts, and no JS page errors. Provider transport failure and delayed, cached, and market-closed responses were explicitly simulated. A separate Chromium run confirmed an actual timestamped Infosys intraday quote using Gemini's provider.
- Re-run with `PLAYWRIGHT_MODULE=/home/ahir/Projects/soleil2/node_modules/playwright node scripts_a11y_check.mjs http://127.0.0.1:8018`. For the current light UI captures, pass `exports/light-ui-screenshots` as the second script argument. Screenshots are in `exports/light-ui-screenshots/` as `{landing,research,judge,portfolio}-{desktop,mobile}.png`, plus `evidence-mobile.png`.

## Open items

- The current release contains one supported public forecast. Additional supported quote symbols retain their own history and show “No validated forecast for this ticker.”
- Arbitrary document safety checks, general truth verification, live agent orchestration, strategy performance curves, and measured strategy Sharpe/drawdown have no implementation in the connected artifacts.
- The Infosys PDF direct download returned HTTP 403 in this environment. The indexed issuer PDF confirmed the page 33 excerpts. The app’s source links open the original publisher.
- Hosted live quoting needs a provider-enabled runtime with its dependency and separately approved history distribution. Local hosting was the verification target. Git-triggered Vercel deployments are disabled for the review branch.

The Lunor image was not available in the conversation attachment payload. Desktop and mobile QA checked the rendered workspace against the written layout and chart specifications.
