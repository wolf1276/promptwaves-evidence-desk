# Strata

**A forecast should survive a bad headline.**

Strata (originally submitted as Evidence Desk) is a PromptWaves research desk for Indian equities. It records a 20-session forecast against the Nifty 50, shows the evidence behind it, and lets reviewers stress-test the paper portfolio without rewriting the original call.

**Live demo:** [Open Strata](https://strata-promptwaves.vercel.app/) · [Research dashboard](https://strata-promptwaves.vercel.app/desk). The deployed demo shows a dated historical research snapshot, not live quotes or raw price files.

## 90-second judge walkthrough

1. **Read the baseline.** Open the research desk and note the snapshot date, forecast probability, and paper allocation.
2. **Check the evidence.** Expand an Infosys claim under **Three views** and open its cited filing. The desk shows distinct rule-based perspectives and a short judge summary.
3. **Replay a real event.** Click **Replay cited RBI decision** to see a separate stress test with hypothetical stock moves. Neither the forecast nor the paper allocation changes.
4. **Try a modified claim.** Change a number in the preloaded RBI passage and click **Review item**. The desk marks it **Unverified** without altering the baseline.
5. **Export the evidence.** Download the JSON to inspect the dated forecast, allocation, citations, test metrics, and baseline SHA-256.

Steps 2–4 use historical market mode. The local offline fixture is for testing the interface and request handling.

## Historical evaluation

The local research run aligned **1,970 sessions** from **11 Dec 2018 to 8 Dec 2026** for Reliance, TCS, Infosys, and HDFC Bank against the Nifty 50 price index. Inputs were end-of-day closes from Yahoo Finance via yfinance, not live quotes or organizer-supplied data.

Models were selected using earlier chronological windows. A frozen fit was scored on **112 labelled outcomes across 28 later forecast dates**. The four stocks share forecast dates, so the outcomes are not independent.

| Model | Directional accuracy | Brier score ↓ |
| --- | ---: | ---: |
| **Neutral 50% baseline (displayed)** | 45.54% | 0.2500 |
| Historical base rate | 54.46% | 0.2489 |
| 10-session momentum blend | 57.14% | 0.2478 |
| 60-session momentum blend | 52.68% | 0.2487 |

The momentum models did not pass the earlier selection gate, so they were not promoted after looking at the holdout. The displayed result is a **50% forecast probability and 100% paper cash**, not 50% model accuracy. With the fixed classification threshold of `p >= 0.50`, the neutral model's directional accuracy equals the observed positive rate. Lower Brier scores indicate better probability forecasts.

## Run locally

Requires Python 3.10+. To run the local test fixture:

```bash
python3 -m unittest -v
python3 app.py
```

Open [localhost:8000](http://127.0.0.1:8000). To run historical market mode:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-market.txt
.venv/bin/python market.py fetch
NSE_PRICE_FILE=data/nse-prices.json NSE_SYMBOL=INFY.NS .venv/bin/python app.py
```

The price cache is excluded from Git. To use an approved dataset, supply a normalized file through `NSE_PRICE_FILE`; see [the input schema and validation](market.py). A fresh fetch can produce a different evaluation window.

## Deploy to Vercel

1. Produce a dated export from an authorized data source:
   ```bash
   .venv/bin/python market.py evaluate --file /path/to/authorized-prices.json --symbol INFY.NS > research-export.json
   ```
2. Import the existing repository into Vercel and set `EVIDENCE_DESK_SNAPSHOT` in **Production**. The snapshot is public through `/api/export`; include only shareable results and citations, never raw closes, secrets, or restricted records.
3. Deploy, then open the production URL signed out. Verify the historical dashboard, the RBI replay, altered-claim rejection, and JSON download before using the URL for judging.

Vercel does not fall back to fixture data. An unconfigured or invalid snapshot returns **HTTP 503** rather than presenting a forecast.

## Architecture and release checks

| Layer | Responsibility |
| --- | --- |
| [Landing page](landing.html), [research desk](index.html), [client](desk.js) | Product overview, citations, stress test, and JSON export |
| [Market evaluation](market.py) and [forecast/risk logic](desk.py) | Align sessions, backtest the forecast, and size paper exposure |
| [Issuer filings](filings.py) and [RBI replay](shock_replay.py) | Match dated source records and calculate stress scenarios separately |
| [Snapshot validation](release_snapshot.py) and [Vercel API](api/index.py) | Serve an integrity-checked historical snapshot; reject missing or invalid data |
| [Release audit](audit_release.py) and `test_*.py` | Test forecast timing, risk rules, source matching, and deployment configuration |

The latest pre-deploy audit passed **295 of 300 local checks**. This is not a Hack2Skill score. That audit predated the live Vercel deployment. Remaining gaps are a verified demo video, organizer-approved data, separate runtime model agents, and verification of previously unseen documents.

## Limits

- No brokerage connection, live quotes, or real orders. Paper position caps and the drawdown rule are not a loss guarantee.
- Exact matching covers the curated evidence records. It cannot establish the truth of an arbitrary headline or document.
- The RBI stress cases are illustrations, not estimates of the decision's effect. The backtest excludes dividends and trading costs and does not establish an investing edge.

Layout adapted from [Orbit Prediction](https://github.com/wolf1276/orbit-prediction). Font licenses are in [`landing-fonts/`](landing-fonts/).
