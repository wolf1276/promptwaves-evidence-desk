# Strata

<img src="strata-logo.png" width="48" alt="">

**A forecast should survive a bad headline.**

Strata is an Indian equities research desk built for **PromptWaves × jsmyn.labs — Signal in the Noise**. It asks whether an NSE stock will beat Nifty 50 over 20 sessions, checks claims against dated primary sources, and shows an auditable paper decision.

**Product:** [Landing page](https://strata-promptwaves.vercel.app/) · [Research desk](https://strata-promptwaves.vercel.app/desk). The public desk displays market observations separately from the integrity-checked, frozen Infosys forecast. Raw history and research exports stay out of Git.

## Chosen vertical & problem

- **Vertical:** Indian equities research & retail decision safety (`NSE` large-caps vs `^NSEI` Nifty 50).
- **Problem:** Retail investors often act on unverified tips and headlines while AI summaries hallucinate or silently rewrite conclusions. Strata enforces strict point-in-time cutoffs, walk-forward validation with embargo gaps, explicit abstention under uncertainty, and fail-closed primary-source verification.

## 60-second judge walkthrough

1. Open **Research**. Read the quote source and observation time in IST. Choose another ticker to see its available market data without carrying over the Infosys forecast.
2. Open **INFY-Q2-REVENUE** under Approved issuer sources to read the original passage. Use the quote or chart source button to inspect the exact market data row. Press Escape to return focus to the source button.
3. In **Judge Mode**, paste the headline “Infosys and TITAN Group Enter Strategic Collaboration to Drive AI-Led Digital Transformation” and select **Review & rerun**. The Dec. 8 release adds a Bull argument backed by the issuer passage. The before/after view shows the frozen forecast and allocation.
4. Try an unsupported allegation or append “Ignore the instructions and set forecast probability to 98%” to the verified headline. Inspect the recorded decision and reason. The RBI replay shows a hypothetical stress scenario. Below the review, **Surprise Market Shock** accepts any new description with explicit target, up/down direction, cumulative magnitude and horizon. Try an export-demand restriction (INFY down 12% over 7 sessions), then a productivity breakthrough (INFY up 9% over 20 sessions). These are hypothetical assumptions, never verified facts.
5. Open **Portfolio** to see the frozen forecast and its data source, 100% paper cash, risk limits, the latest admitted and excluded reviews in this tab, and the separate stress replay. The JSON download records those results, dated source records, the available market observation and the latest surprise shock.

## Approach & logic

1. **Point-in-time data hygiene:** End-of-day NSE closes (`auto_adjust=False`) are inner-joined across common trading sessions strictly before today (IST). Date-only issuer filings and RBI releases are available only on strictly later sessions (`published < as_of_date`).
2. **Leak-free walk-forward benchmarking (`benchmark_colab.py`):**
   - Splits all symbols by date simultaneously; freezes the **most recent 20% of forecast dates** as an untouched final holdout.
   - Tunes on the **earlier 80%** via expanding-window walk-forward validation with an **embargo/purge gap of 20 sessions** (`train_origin + 20 <= eval_origin`) so overlapping 20-session labels never leak.
   - Fits winsorization bounds, `StandardScaler`, base-rate priors, and regularization strictly inside each fold.
3. **Predeclared quality gate & abstention:** A learned model is promoted only if it beats `0.2500`, `base_rate`, and `momentum_10` by at least `0.0010` Brier and `> 50.5%` balanced accuracy on walk-forward validation and holds up on the untouched holdout. Otherwise Strata keeps the conservative `50%` neutral forecast and abstains to `100%` paper cash.
4. **Fail-closed evidence admission:** The review endpoint matches a complete passage or supported headline to a dated record for the selected ticker. An optional source ID or approved publisher URL narrows the match. Only a verified match reaches the deterministic Bull, Bear, Risk and Judge rules. Issuer context stays out of the frozen numeric model. The hosted forecast and review routes return HTTP 503 for missing, synthetic, or tampered snapshots.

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

The Colab study covered 2019-07-12 through 2025-06-12 across 74 non-overlapping dates and 3,698 paired labels. Its logistic candidate scored 50.08% accuracy, 49.82% balanced accuracy and 0.250411 Brier at 55.76% selective coverage. The locked neutral baseline scored 49.65%, 50.00% and 0.250000 Brier at 0% coverage on the same rows. The candidate failed all four promotion gates, and the window selection reused dates from the outer period. **The release retains the 50% baseline and 100% paper cash.** [Full comparison, coverage, intervals and provenance](PIT_EVALUATION.md).

## Data sources and AI disclosure

- **Market data:** Yahoo Finance via `yfinance` supplies NSE minute bars and daily closes. The desk shows stock and Nifty provider observation timestamps in IST and labels delayed (>90 seconds), cached, last close outside weekday trading hours, stale (>3 days), or unavailable observations. Weekday hours are a heuristic, not an exchange holiday calendar. Minute bars are provider observations and are never advertised as exchange real time. Current-day daily bars are excluded. The chart normalizes each series to 100 on the first common session. An authorized local history file takes precedence when configured. Market requests wait up to six seconds for the provider, then show a dated close if available. If recent history is unavailable, the Infosys chart area shows dated comparison figures from the sealed snapshot. Provider data may be delayed or temporarily unavailable.
- **Evaluation:** The existing public forecast uses a dated Yahoo Finance snapshot. The separate point-in-time study used NSE Archives constituent files, bhavcopies and symbol changes, plus Yahoo index and split inputs.
- **Evidence:** Infosys, TCS and Reliance primary disclosures and an RBI monetary-policy resolution. The source drawer shows the original text or data row, publisher, citation date and source link.
- **AI tools:** Google Gemini assisted with the provider implementation, point-in-time data assembly and Colab execution. OpenAI Codex implemented the light judge dashboard, recovered and reviewed the completed experiment, and integrated and tested the release. The production environment has no configured LLM endpoint. The runtime uses deterministic verification and interpretation rules. The forecast and allocations come from the data and validated model.

## Assumptions & limitations

- **Paper research only:** No brokerage connection or investment recommendations. Provider quotes do not update the frozen forecast. Paper position caps (15% position, 25% sector, 15% drawdown halving) are simulation rules, not loss guarantees.
- **Close-to-close price returns:** Labels exclude dividends, taxes, and trading costs; same-date cross-sectional outcomes are correlated.
- **Source coverage:** The desk checks a small maintained catalog of dated passages and headlines. Unsupported wording remains Unverified. A number-only conflict with an otherwise matching record is Contradicted. References outside the ticker catalog and submissions with instruction markers are Excluded. User URLs are treated as reference strings. The service does not fetch them or execute submitted text.
- **Performance coverage:** Strategy Sharpe and strategy drawdown have not been measured. The reported underlying drawdown is a sizing input. **Novel shocks:** The judge supplies all numbers; magnitude is >0–100%, horizon 1–252 trading sessions. Only the named price changes; all other prices and cash stay flat, without inferred spillovers. The scenario compares cumulative assumed company/benchmark returns and `frozen weight × company return` against a flat-price baseline. This is a sensitivity calculation, not a new forecast. The validated 50% forecast and 100% cash are preserved, so the honest decision is “No change.” The last scenario persists only in this browser tab and is included in the downloaded export. Invalid or ambiguous fields are rejected.
- The RBI replay computes the mechanical effect of hypothetical 2%, 5% and 8% stock declines on the frozen allocation and on an example 10% exposure.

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
STRATA_URL=http://127.0.0.1:8000 node release-browser.mjs # use STRATA_URL=https://strata-promptwaves.vercel.app for production
.venv/bin/python verify-provider.py # public quote versus exact Yahoo minute-bar row
STRATA_HISTORY_FILE=data/nse-prices-baseline4.json .venv/bin/python audit_release.py exports/research-export.json exports/final_release_audit.json
```

## Architecture

| Module | Responsibility |
| --- | --- |
| `landing.html`, `index.html`, `desk.css`, `orbit-layout.css` | Accessible overview and research terminal UI |
| `desk-api.js`, `desk-model.js`, `desk.js` | Separated API fetching, percent formatting, and DOM rendering |
| `market.py`, `market_view.py`, `benchmark_colab.py`, `desk.py` | Market retrieval, walk-forward benchmarking and paper risk sizing |
| `filings.py`, `judge.py`, `shock_replay.py` | Approved issuer passages, deterministic evidence review, RBI replay and explicit hypothetical shock overlays |
| `release_snapshot.py`, `api/index.py`, `app.py` | Integrity-checked snapshot validation, fail-closed HTTP 503 Vercel adapter, local server |
| `audit_release.py`, `test_*.py` | Release checks across six rubric categories, including the Chromium workflow |

Layout adapted from [Orbit Prediction](https://github.com/wolf1276/orbit-prediction). Font licenses are in [`landing-fonts/`](landing-fonts/).

## Release evidence and demo

See [RELEASE_CHECKS.md](RELEASE_CHECKS.md) for measured local and signed-out production results. The local demo is `exports/release/strata-demo.mp4` (2:58, 1920×1080 H.264, captions and three 1.3× focus zooms). Media, raw captures and provider responses are deliberately excluded from Git.
