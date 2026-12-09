# Evidence Desk

A PromptWaves vertical slice: freeze one anonymized company forecast, show three evidence-based views and a judge summary, and review a new feed item without letting it silently change the released forecast.

**Status:** the provider-price path uses NSE daily closes from Yahoo Finance. It does not provide streaming quotes, filings/news research, or runtime LLM agents. The synthetic fixture remains available as an offline test/demo mode.

## Run with NSE data

Python 3.10+; use an isolated environment. No credentials are needed for the Yahoo Finance adapter when the provider is reachable.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements-market.txt
    .venv/bin/python market.py fetch
    .venv/bin/python market.py evaluate
    NSE_PRICE_FILE=data/nse-prices.json .venv/bin/python app.py

Open http://127.0.0.1:8000. The app freezes one fresh provider snapshot per start, displays the holdout metric, and exports all four instrument forecasts and metrics. The stock cards are independent paper allocations against cash, not a combined portfolio. Cached provider files remain local and are not part of this repository. Check [yfinance's usage notice](https://github.com/ranaroussi/yfinance#legal-stuff) and applicable provider terms before reusing or distributing market data.

The exercise uses RELIANCE, TCS, INFY and HDFCBANK, benchmarked against the Nifty 50 price index. Labels are determined by the following 20 aligned session closes. Model choice is based on earlier time blocks and Brier score. The newest labelled block is untouched by model selection and its predictions use one frozen fit. Only after scoring is the chosen model refit on all matured labels to make the latest forecast. Accuracy is directional at a 0.50 threshold; the 0.50 probability baseline predicts the positive class under this tie rule. Past results are not evidence of future returns. Historical corrections, survivorship, liquidity, dividends, and costs are limitations. This is not a live trading system.

## Run the offline fixture

    python3 -m unittest -v
    python3 app.py

Without `NSE_PRICE_FILE`, the app is explicitly labelled synthetic. Replay a synthetic rate shock only in this mode. In provider-price mode, arbitrary text cannot change the forecast, and synthetic shock replay is disabled.

## Synthetic fixture design

- Forecast labels are relative to the synthetic index over 20 sessions. Model choice uses two chronological folds; a third fold is untouched by the choice. Each training label has matured before its fold starts. Adjacent labels overlap; the fixture is not a proof of statistical significance.
- Portfolio is educational and long-only, with 15% position and 25% sector caps and cash for the remainder. Its trailing drawdown rule reduces exposure; it cannot guarantee a loss limit. The stress scenario is a stated assumption, not a learned macro coefficient.
- Arbitrary feed text has no authority. A known ID with changed text remains unverified. The preloaded fixture is not a method for authenticating real-world news or judging inputs.
- Run locally only; this is not an authenticated production service. Never commit sensitive data, real organizer files without redistribution permission, or API keys.

## Remaining work

- Add timestamped filings, news and passage links, with claim-level evidence checks.
- Implement distinct LLM research roles and a judge over vetted structured facts; retain numeric controls in deterministic logic.
- Verify provenance for real macro events and test a governed rerun. This build rejects all unverified text but does not yet verify new real-world reports.
- Add market-wide coverage, transaction assumptions, and independent chronological backtesting.

Code creation assisted by OpenAI ChatGPT. No model output is used by this prototype at runtime.
