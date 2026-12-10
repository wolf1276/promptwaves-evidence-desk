# Strata

**A forecast should survive a bad headline.**

Strata is an autonomous research desk for Indian equities built for **PromptWars × jsmyn.labs — "Signal in the Noise."** It answers a dated Indian-market question (*will an NSE stock outperform the Nifty 50 over the next 20 trading sessions?*), links every claim to dated primary-source filings and RBI policy releases, abstains to 100% paper cash when validation evidence is insufficient, and refuses altered or unsupported claims without mutating the frozen baseline.

**Live demo:** [Open Strata](https://strata-promptwaves.vercel.app/) · [Research dashboard](https://strata-promptwaves.vercel.app/desk). The deployed app serves an integrity-checked historical research snapshot (`EVIDENCE_DESK_SNAPSHOT`), not live quotes, raw price files, or investment advice.

## Chosen vertical & problem

- **Vertical:** Indian equities research & retail decision safety (`NSE` large-caps vs `^NSEI` Nifty 50).
- **Problem:** Retail investors often act on unverified tips and headlines while AI summaries hallucinate or silently rewrite conclusions. Strata enforces strict point-in-time cutoffs, walk-forward validation with embargo gaps, explicit abstention under uncertainty, and fail-closed primary-source verification.

## 60-second judge walkthrough

1. **Read the dated research question & abstention state.** Open `/desk` and note the dated NSE question (`INFY.NS` vs `^NSEI` over 20 sessions), forecast probability (`50%`), **ABSTAIN — 100% PAPER CASH** badge, and baseline SHA-256 fingerprint.
2. **Verify a valid primary-source claim.** Click **Verify valid filing claim** to check Infosys's dated Q2 FY27 exchange filing (`INFY-Q2-REVENUE`, Oct 23, 2026). The desk returns **Matched issuer evidence** with its primary-source link while keeping the frozen forecast unchanged.
3. **Test an altered claim (refused).** Click **Test altered claim (refused)** to submit a subtly tampered version of the filing (`9.5%` instead of `1.5%`). The desk immediately refuses it as **Unverified** with `before_sha256 == after_sha256`.
4. **Replay a cited RBI policy shock.** Click **Replay cited RBI decision** (Dec 4, 2026 MPC +50 bp repo-rate decision) to inspect hypothetical paper-portfolio stress scenarios separately from the frozen forecast.
5. **Inspect the benchmark & export JSON.** Expand **Walk-forward & frozen 20% holdout model comparison** to inspect all 6 evaluated models, then click **Export JSON** (`/api/export`) to verify the dated forecast, citations, metrics, and `snapshot_sha256`.

## Approach & logic

1. **Point-in-time data hygiene:** End-of-day NSE closes (`auto_adjust=False`) are inner-joined across common trading sessions strictly before today (IST). Date-only issuer filings and RBI releases are available only on strictly later sessions (`published < as_of_date`).
2. **Leak-free walk-forward benchmarking (`benchmark_colab.py`):**
   - Splits all symbols by date simultaneously; freezes the **most recent 20% of forecast dates** as an untouched final holdout.
   - Tunes on the **earlier 80%** via expanding-window walk-forward validation with an **embargo/purge gap of 20 sessions** (`train_origin + 20 <= eval_origin`) so overlapping 20-session labels never leak.
   - Fits winsorization bounds, `StandardScaler`, base-rate priors, and regularization strictly inside each fold.
3. **Predeclared quality gate & abstention:** A learned model is promoted only if it beats `0.2500`, `base_rate`, and `momentum_10` by at least `0.0010` Brier and `> 50.5%` balanced accuracy on walk-forward validation and holds up on the untouched holdout. Otherwise Strata keeps the conservative `50%` neutral forecast and abstains to `100%` paper cash.
4. **Fail-closed verification & modular UI:** `desk-api.js` (data fetching), `desk-model.js` (pure interpretation/view-model), and `desk.js` (DOM rendering) separate concerns cleanly. Hosted Vercel routes reject missing, synthetic, or tampered snapshots with HTTP 503.

## Benchmark summary (historical NSE daily closes)

No organizer dataset was released in the event portal; Strata uses permitted Yahoo Finance (`yfinance`) daily closes (excluded from Git). Both panels use a 20-session horizon, 20-session embargo, and an untouched 20% final holdout (`2025-07-09` through `2026-11-26`, 17 origins).

### Expanded 12-stock Nifty-50 panel (`n = 204` holdout rows, 1,969 sessions `2018-12-12`–`2026-12-08`)

| Model | Accuracy | Balanced Acc | Brier ↓ | Coverage (`|p-0.5|>=0.02`) |
| --- | ---: | ---: | ---: | ---: |
| **Neutral 50% baseline (shipped)** | 46.57% | 50.00% | 0.2500 | 0.00% (abstains) |
| Majority / base rate | 46.57% | 50.00% | 0.2500 | 0.00% |
| 10-session momentum blend | 51.47% | 52.56% | 0.2498 | 0.00% |
| 60-session momentum blend | 51.47% | 52.49% | 0.2497 | 0.00% |
| Regularized L2 Logistic Regression | 49.51% | 51.54% | 0.2500 | 41.18% |
| Histogram Boosted Trees | 49.51% | 50.72% | 0.2480 | 32.84% |

See [EVALUATION.md](EVALUATION.md) for the full baseline-4 (`n = 68`) vs expanded-12 (`n = 204`) comparison, apples-to-apples baseline-4 subset metrics, and promotion verdict.

## Assumptions & limitations

- **Historical research only:** No brokerage connection, live quotes, or investment recommendations. Paper position caps (15% position, 25% sector, 15% drawdown halving) are simulation rules, not loss guarantees.
- **Close-to-close price returns:** Labels exclude dividends, taxes, and trading costs; same-date cross-sectional outcomes are correlated.
- **Curated exact-match evidence:** Exact matching verifies curated dated filings and RBI releases; it does not claim autonomous truth verification of arbitrary unseen web rumors.

## Exact commands

### Run locally (stdlib offline test fixture)
```bash
python3 -m unittest -v
python3 app.py
```

### Fetch historical NSE data & run walk-forward benchmark
```bash
python3 -m venv .venv
.venv/bin/pip install yfinance scikit-learn numpy pandas
.venv/bin/python market.py fetch --file data/nse-prices-baseline4.json
.venv/bin/python benchmark_colab.py --baseline data/nse-prices-baseline4.json --expanded data/nse-prices-expanded12.json --out exports/colab/benchmark_report.json
.venv/bin/python market.py evaluate --file data/nse-prices-baseline4.json --symbol INFY.NS --benchmark-report exports/colab/benchmark_report.json > exports/research-export.json
NSE_PRICE_FILE=data/nse-prices-baseline4.json NSE_SYMBOL=INFY.NS .venv/bin/python app.py
```

### Run via Google Colab CLI (CPU runtime)
```bash
colab run -s strata-bench benchmark_colab.py --fetch --out /content/benchmark_report.json
```

### Run 300-check rubric verification (all 6 criteria)
```bash
node prepare-vercel.mjs
python3 audit_release.py exports/research-export.json exports/audit_report.json
```

## Architecture

| Module | Responsibility |
| --- | --- |
| `landing.html`, `index.html`, `desk.css`, `orbit-layout.css` | Accessible overview and research terminal UI |
| `desk-api.js`, `desk-model.js`, `desk.js` | Separated API fetching, pure view-model interpretation, and DOM rendering |
| `market.py`, `benchmark_colab.py`, `desk.py` | NSE session alignment, leak-free walk-forward benchmarking, paper risk sizing |
| `filings.py`, `shock_replay.py` | Dated primary-source issuer filing verification and separate RBI macro stress replay |
| `release_snapshot.py`, `api/index.py`, `app.py` | Integrity-checked snapshot validation, fail-closed HTTP 503 Vercel adapter, local server |
| `audit_release.py`, `test_*.py` | 300-check rubric verification across Code Quality, Security, Efficiency, Testing, Accessibility, and Alignment |

Layout adapted from [Orbit Prediction](https://github.com/wolf1276/orbit-prediction). Font licenses are in [`landing-fonts/`](landing-fonts/).
