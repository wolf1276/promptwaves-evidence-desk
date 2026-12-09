# Evidence Desk

A PromptWaves vertical slice: freeze one anonymized company forecast, show three evidence-based views and a judge summary, and review a new feed item without letting it silently change the released forecast.

**Status:** the provider-price path uses NSE daily closes from Yahoo Finance. The research view includes a curated set of dated issuer results for Reliance, TCS and Infosys. It does not provide streaming quotes, a news feed, or runtime LLM agents. The synthetic fixture remains available as an offline test/demo mode.

## Run with NSE data

Python 3.10+; use an isolated environment. No credentials are needed for the Yahoo Finance adapter when the provider is reachable.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements-market.txt
    .venv/bin/python market.py fetch
    .venv/bin/python market.py evaluate
    NSE_PRICE_FILE=data/nse-prices.json .venv/bin/python app.py

Open http://127.0.0.1:8000. The overview links to the working research desk at `/desk`. The app freezes one fresh provider snapshot per start, displays the holdout metric, and exports all four instrument forecasts and metrics. Select a research view at startup with `NSE_SYMBOL=RELIANCE.NS`, `TCS.NS` or `INFY.NS`. The stock cards are independent paper allocations against cash, not a combined portfolio. Cached provider files remain local and are not part of this repository. Check [yfinance's usage notice](https://github.com/ranaroussi/yfinance#legal-stuff) and applicable provider terms before reusing or distributing market data.

The exercise uses RELIANCE, TCS, INFY and HDFCBANK, benchmarked against the Nifty 50 price index. Labels are determined by the following 20 aligned session closes. Model choice is based on earlier time blocks and Brier score. The newest labelled block is untouched by model selection and its predictions use one frozen fit. Only after scoring is the chosen model refit on all matured labels to make the latest forecast. Accuracy is directional at a 0.50 threshold; the 0.50 probability baseline predicts the positive class under this tie rule. Past results are not evidence of future returns. Historical corrections, survivorship, liquidity, dividends, and costs are limitations. This is not a live trading system.

## Run the offline fixture

    python3 -m unittest -v test_desk test_market test_filings
    python3 app.py

Without `NSE_PRICE_FILE`, the app is explicitly labelled synthetic. Replay a synthetic rate shock only in this mode. In provider-price mode, synthetic shock replay is disabled. The event review only recognizes exact text and source IDs from the curated issuer records; even matched results are contextual and cannot change the forecast.

## Synthetic fixture design

- Forecast labels are relative to the synthetic index over 20 sessions. Model choice uses two chronological folds; a third fold is untouched by the choice. Each training label has matured before its fold starts. Adjacent labels overlap; the fixture is not a proof of statistical significance.
- Portfolio is educational and long-only, with 15% position and 25% sector caps and cash for the remainder. Its trailing drawdown rule reduces exposure; it cannot guarantee a loss limit. The stress scenario is a stated assumption, not a learned macro coefficient.
- Arbitrary feed text has no authority. A known ID with changed text remains unverified. The preloaded fixture is not a method for authenticating real-world news or judging inputs.
- Run locally only; this is not an authenticated production service. Never commit sensitive data, real organizer files without redistribution permission, or API keys.

## Remaining work

- Expand issuer coverage and add timestamped news. The current evidence cards use a small issuer registry, not a general fact checker.
- Implement distinct LLM research roles and a judge over vetted structured facts; retain numeric controls in deterministic logic.
- Verify provenance for real macro events and test a governed rerun. This build rejects all unverified text but does not yet verify new real-world reports.
- Add market-wide coverage, transaction assumptions, and independent chronological backtesting.

Code creation assisted by OpenAI ChatGPT. No model output is used by this prototype at runtime.

Landing page layout adapted from [Orbit Prediction](https://github.com/wolf1276/orbit-prediction), with Evidence Desk copy and an original illustrative trace. Bundled font licenses are in `landing-fonts/`.

## Public Vercel demo

Import this repository into Vercel using its included configuration. The public
deployment uses synthetic test data to avoid redistributing provider data. It
supports the same fixture replay, exact-source check, and JSON export as the
offline Python app. The historical-provider mode is a separate local run.
