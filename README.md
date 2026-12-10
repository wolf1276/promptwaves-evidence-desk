# Strata

**A forecast should survive a bad headline.**

Strata is an Indian equities research desk built for **PromptWaves × jsmyn.labs — Signal in the Noise**. It asks whether an NSE stock will beat Nifty 50 over 20 sessions, checks claims against dated primary sources, and shows an auditable paper decision.

**Product:** [Original landing page](https://strata-promptwaves.vercel.app/) · [Research desk](https://strata-promptwaves.vercel.app/desk). The local preview below includes the historic comparison chart. The hosted service uses an integrity-checked frozen forecast and requests a separate provider quote. Raw history files are excluded from the build.

## Chosen vertical & problem

- **Vertical:** Indian equities research & retail decision safety (`NSE` large-caps vs `^NSEI` Nifty 50).
- **Problem:** Retail investors often act on unverified tips and headlines while AI summaries hallucinate or silently rewrite conclusions. Strata enforces strict point-in-time cutoffs, walk-forward validation with embargo gaps, explicit abstention under uncertainty, and fail-closed primary-source verification.

## 60-second judge walkthrough

1. Open **Research**. Read the quote source and observation time in IST. Choose another ticker to see its available market data without carrying over the Infosys forecast.
2. Open **Q2 revenue** in Recent evidence. Read the cited passage and press Escape to return to the evidence row.
3. Open **Judge Mode**, paste a claim, and select **Review & rerun**. An unmatched claim is excluded. The before/after view shows the frozen forecast and paper exposure.
4. Try the cited filing or RBI decision. The policy replay shows a separate hypothetical stress scenario.
5. Open **Portfolio** and download the JSON. The release abstains to 100% paper cash. The export records the frozen forecast and allocation, market observation, and separate stress replay.

## Approach & logic

1. **Point-in-time data hygiene:** End-of-day NSE closes (`auto_adjust=False`) are inner-joined across common trading sessions strictly before today (IST). Date-only issuer filings and RBI releases are available only on strictly later sessions (`published < as_of_date`).
2. **Leak-free walk-forward benchmarking (`benchmark_colab.py`):**
   - Splits all symbols by date simultaneously; freezes the **most recent 20% of forecast dates** as an untouched final holdout.
   - Tunes on the **earlier 80%** via expanding-window walk-forward validation with an **embargo/purge gap of 20 sessions** (`train_origin + 20 <= eval_origin`) so overlapping 20-session labels never leak.
   - Fits winsorization bounds, `StandardScaler`, base-rate priors, and regularization strictly inside each fold.
3. **Predeclared quality gate & abstention:** A learned model is promoted only if it beats `0.2500`, `base_rate`, and `momentum_10` by at least `0.0010` Brier and `> 50.5%` balanced accuracy on walk-forward validation and holds up on the untouched holdout. Otherwise Strata keeps the conservative `50%` neutral forecast and abstains to `100%` paper cash.
4. **Fail-closed verification & modular UI:** `desk-api.js` (data fetching), `desk-model.js` (pure interpretation/view-model), and `desk.js` (DOM rendering) separate concerns cleanly. Hosted forecast and review routes return HTTP 503 for missing, synthetic, or tampered snapshots. The quote route is independent.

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

## Recent point-in-time study and release verdict

The Colab study completed across 74 non-overlapping dates and 3,698 paired labels. Its logistic candidate scored 50.08% accuracy, 49.82% balanced accuracy and 0.250411 Brier. The locked neutral baseline scored 49.65%, 50.00% and 0.250000 on the same rows. The candidate failed all four promotion gates, and the window selection reused dates from the outer period. **The release retains the 50% baseline and 100% paper cash.** [Full comparison, coverage, intervals and provenance](PIT_EVALUATION.md).

## Data sources and AI disclosure

- **Market data:** Yahoo Finance via `yfinance` supplies completed closes and optional minute quotes with the original observation time in IST. The local chart aligns completed stock and Nifty 50 closes on common dates and normalizes both to 100. Public hosting without an authorized history file shows **Chart data unavailable**.
- **Evaluation:** The existing public forecast uses a dated Yahoo Finance snapshot. The separate point-in-time study used NSE Archives constituent files, bhavcopies and symbol changes, plus Yahoo index and split inputs.
- **Evidence:** Dated company filings and RBI policy statements. Review matches curated source IDs and text. Perspectives are rule-based, and policy replay is hypothetical.
- **AI tools:** Google Gemini assisted with the provider implementation, point-in-time data assembly and Colab execution. OpenAI Codex implemented the light judge dashboard, recovered and reviewed the completed experiment, and integrated and tested the release. No generative AI runs in the quote, review, or portfolio decision path.

## Assumptions & limitations

- **Paper research only:** No brokerage connection or investment recommendations. Provider quotes do not update the frozen forecast. Paper position caps (15% position, 25% sector, 15% drawdown halving) are simulation rules, not loss guarantees.
- **Close-to-close price returns:** Labels exclude dividends, taxes, and trading costs; same-date cross-sectional outcomes are correlated.
- **Curated exact-match evidence:** Exact matching verifies curated dated filings and RBI releases; it does not claim autonomous truth verification of arbitrary unseen web rumors.

## Exact commands

### Run the release preview

Use existing local artifacts or generate the historical data and forecast with the commands below.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt scikit-learn
node prepare-vercel.mjs
STRATA_SNAPSHOT_FILE=exports/research-export.json STRATA_HISTORY_FILE=data/nse-prices-baseline4.json NSE_LIVE_DEMO=1 .venv/bin/python preview_strata.py
```

Open [localhost:8000](http://127.0.0.1:8000/). Omit `NSE_LIVE_DEMO=1` for a historical preview. The Vercel production handler enables quotes by default. Set `NSE_LIVE_DEMO=0` to disable the quote feed.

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

### Run the release checks
```bash
.venv/bin/python -m unittest -q
node prepare-vercel.mjs
npm install --no-save --no-package-lock playwright
npx playwright install chromium
STRATA_HISTORY_FILE=data/nse-prices-baseline4.json .venv/bin/python audit_release.py exports/research-export.json exports/final_release_audit.json
```

## Architecture

| Module | Responsibility |
| --- | --- |
| `landing.html`, `index.html`, `desk.css`, `orbit-layout.css` | Accessible overview and research terminal UI |
| `desk-api.js`, `desk-model.js`, `desk.js` | Separated API fetching, pure view-model interpretation, and DOM rendering |
| `market.py`, `benchmark_colab.py`, `desk.py` | NSE session alignment, leak-free walk-forward benchmarking, paper risk sizing |
| `filings.py`, `shock_replay.py` | Dated primary-source issuer filing verification and separate RBI macro stress replay |
| `release_snapshot.py`, `api/index.py`, `app.py` | Integrity-checked snapshot validation, fail-closed HTTP 503 Vercel adapter, local server |
| `audit_release.py`, `test_*.py` | Release checks across six rubric categories, including the Chromium workflow |

Layout adapted from [Orbit Prediction](https://github.com/wolf1276/orbit-prediction). Font licenses are in [`landing-fonts/`](landing-fonts/).
