# Evidence Desk

**A forecast should survive a bad headline.** Evidence Desk is a PromptWaves research prototype for Indian equities. It compares a stock to the Nifty 50, shows evidence for and against the call, and lets a judge replay a market event without changing the original forecast or paper portfolio.

## Judge walkthrough

1. Open **Research desk**. Check the security, snapshot date, 20-session forecast probability and paper allocation.
2. Open a claim under **Three views**. Read the source filing and passage locator; the perspectives and the judge summary are rule-based, not runtime LLM agents.
3. Click **Replay cited RBI decision**. The verified historical event opens a separate, illustrative stress test. The stock shocks are assumptions, not forecasts of the RBI decision’s effect.
4. Change a number in the preloaded passage and click **Review item**. The edited claim is marked **Unverified** and does not affect the baseline.
5. Click **Export JSON**. The downloaded file includes the forecast, paper allocation, dated evidence, evaluation metrics and baseline SHA-256. The baseline hash stays the same after both reviews.

## What we measured

**Historical research run:** 1,970 aligned trading sessions from 11 Dec 2018 through 8 Dec 2026, for Reliance, TCS, Infosys and HDFC Bank versus the Nifty 50 price index. Source: Yahoo Finance via yfinance, daily closes. This was a local research run, not confirmation that the hackathon organizer supplied or approved the dataset.

The target is whether the stock beats the index over the following 20 trading sessions. Model selection uses earlier chronological data; the later labelled block is scored with a frozen fit. Its 112 outcomes span 28 forecast dates across four stocks and are not independent.

| Model | Holdout directional accuracy | Brier score ↓ |
| --- | ---: | ---: |
| Neutral 50% probability (released baseline) | 45.54% | 0.2500 |
| Historical base rate | 54.46% | 0.2489 |
| 10-session momentum blend | 57.14% | 0.2478 |
| 60-session momentum blend | 52.68% | 0.2487 |

The 50% probability is **not** a 50% model accuracy claim. The neutral baseline mechanically predicts outperformance at the 50% classification threshold, so its accuracy equals the observed positive rate. The momentum results are diagnostic, not a reason to select a model after viewing its holdout. Neither momentum candidate passed the earlier selection gate. The displayed research allocation therefore remains in paper cash. Paper risk controls use position and sector caps plus a drawdown rule; they do not cap losses.

## Run locally

Requires Python 3.10+. The web app and test fixture use the Python standard library.

```bash
python3 -m unittest -v
python3 app.py
```

Open `http://127.0.0.1:8000`. Without data configuration, the local app is clearly labeled **Offline test fixture**. The fixture checks application behavior, not model performance.

For the historical market mode:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-market.txt
.venv/bin/python market.py fetch
NSE_PRICE_FILE=data/nse-prices.json NSE_SYMBOL=INFY.NS .venv/bin/python app.py
```

The cache is excluded from Git. A permitted input can be supplied through `NSE_PRICE_FILE`; the normalized schema is in `market.py`. Exact historical coverage may change on a fresh fetch. Use the organizer-provided file when explicitly required; no organizer data is bundled.

## Deploy on Vercel

The Vercel build serves the frontend and a Python function for the dashboard APIs. It **does not fall back to test data**. If a historical export is not configured, the dashboard displays a clear unavailable state and the API returns HTTP 503.

1. Generate a dated export from data whose publication terms permit sharing the outputs:
   ```bash
   .venv/bin/python market.py evaluate --file /path/to/authorized-prices.json --symbol INFY.NS > research-export.json
   ```
2. Import this repository into Vercel. Set the **Production** environment variable `EVIDENCE_DESK_SNAPSHOT` to the contents of that export and deploy. **That export is public** via the dashboard API. Do not include secrets, restricted data or raw close series.
3. Open the production URL signed out and run the walkthrough above. Do not submit a temporary URL, GitHub URL, or Vercel URL that returns 403 or 503 as the deployed demo.

## Architecture and limits

| Layer | Responsibility |
| --- | --- |
| `landing.html`, `index.html`, `desk.js` | Product overview, research console, cited evidence, stress replay and export |
| `market.py`, `desk.py` | Historical alignment, forecast evaluation, paper allocation and local test fixtures |
| `filings.py`, `shock_replay.py` | Dated source registry, exact-text verification and separate stress calculations |
| `release_snapshot.py`, `api/index.py` | Validate a frozen real-market export before serving it on Vercel |
| `test_*.py` | Forecast, evidence, risk, tamper rejection and hosted configuration regression checks |

- No live quotes, brokerage connection, real orders or investment recommendations.
- Exact matching verifies a curated source record, not an arbitrary headline or uploaded document. The RBI stress scenarios are illustrative; no causal impact is estimated.
- The fixed four-stock sample excludes dividends and costs, and same-date outcomes are correlated. The results do not establish a repeatable edge.
- Main remaining gaps for the full challenge: organizer-approved data, externally sourced event review beyond the curated registry, and an independently evaluated multi-agent implementation.

Landing layout adapted from [Orbit Prediction](https://github.com/wolf1276/orbit-prediction). Local font licenses are in `landing-fonts/`.

## Pre-submission gate

Automated local checks are not a Hack2Skill score. Before spending a submission attempt, confirm every requirement below:

- Production URL opens in a signed-out browser and shows the approved historical snapshot.
- A dated policy replay and an altered-claim rejection both leave the baseline hash unchanged.
- Forecast and portfolio export downloads and matches the displayed snapshot.
- Organizer data permissions, required submission artifacts, and any remaining brief gaps are explicitly resolved.
