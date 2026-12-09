# Evidence Desk

A PromptWaves vertical slice: freeze one anonymized company forecast, show three evidence-based views and a judge summary, and review a new feed item without letting it silently change the released forecast.

**Status:** bundled synthetic data only. Demo roles use deterministic policies; they are not LLM agents yet. Not ready for competition scoring or live investment use.

## Run

Python 3.10+, no packages, no key and no network needed locally.

    python3 -m unittest -v
    python3 app.py

Open http://127.0.0.1:8000. Paste any unverified headline and press **Review item**: forecast and portfolio stay unchanged. Press **Replay rate decision**: the fixture matches its registered ID and exact passage; the screen shows a separate hypothetical stress result. The snapshot is still unchanged. Export the synthetic baseline using the download link.

## Decisions

- Forecast labels are relative to the synthetic index over 20 sessions. Model choice uses two chronological folds; a third fold is untouched by the choice. Each training label has matured before its fold starts. Adjacent labels overlap; the fixture is not a proof of statistical significance.
- Portfolio is educational and long-only, with 15% position and 25% sector caps and cash for the remainder. Its trailing drawdown rule reduces exposure; it cannot guarantee a loss limit. The stress scenario is a stated assumption, not a learned macro coefficient.
- Arbitrary feed text has no authority. A known ID with changed text remains unverified. The preloaded fixture is not a method for authenticating real-world news or judging inputs.
- Run locally only; this is not an authenticated production service. Never commit sensitive data, real organizer files without redistribution permission, or API keys.

## Next gates for the submission

1. Obtain the authorized dataset and exact target, horizon, benchmark, export columns, and shock provenance rules. Replace the synthetic adapter; keep the fixture for tests.
2. Import source windows and references. Enforce measured citation entailment and exact numerical value, unit, period and subject checks; exercise counterexamples.
3. Run real bull, bear, skeptic and judge model calls over vetted structured facts. Leave all forecast and weight mutations under deterministic policy. Disclose models and coding assistants.
4. Compare 50%, eligible historical prior, and regularized logistic across more chronological folds. Add benchmark-relative paper backtests, transaction assumptions, daily equity, out-of-sample Sharpe and drawdown. Implement provenance-aware verified reruns on real data and output the required format.
5. Confirm submission deadlines with organizers, separately from the build. No deployment or submission was done.

Code creation assisted by OpenAI ChatGPT. No model output is used by this prototype at runtime.
