# Strata release checks — 2026-12-10

## Baseline before edits

- Working tree clean, commit `b291aff`; remote `wolf1276/promptwaves-evidence-desk`.
- Read AGENTS.md, README and all seven existing test modules. Existing graph was built from `75de38ce`; verified referenced implementations directly.
- `.venv/bin/python -m unittest -q`: **32 tests passed**, 0.536 seconds.
- Fresh signed-out Playwright Chromium context loaded production `/desk`: INFY ₹1229.90, provider minute bar at 2026-12-10 15:29 IST, **Market closed**. Chart: 60 common sessions through Dec 9. Frozen forecast 50%, paper cash 100%.
- Saved actual production response and screenshot under ignored `exports/release/baseline-{quote,snapshot}.json` and `baseline-production.png`. Provider price comparison remains pending; observed UI is not sufficient proof.
- Baseline gap: `shock_replay.py` accepts only an exact RBI catalog event; no novel shock form or endpoint.
- Baseline evidence analysis explicitly uses deterministic rules, not autonomous LLM agents.
- No official organizer rules file found in repository documentation. Format defaults to explicit description, target, direction, magnitude and horizon as requested. No submission/retry attempted.

## In-progress checks

- New parameterized hypothetical scenario unit checks: opposing scenarios, repeat determinism, baseline immutability, cash no-change, active-exposure arithmetic, benchmark extreme, invalid/ambiguous/nonfinite inputs.
- Full unit suite after backend addition: **35 tests passed**, 0.555 seconds.
- Production gates, full browser matrix, deployment and final demo: **pending**, not claimed passed.
- Cap installed version 0.6.3. Read official CLI documentation at https://github.com/CapSoftware/Cap/blob/main/apps/cli/README.md . `cap doctor --json` reports captureReady=true, but bundled cap-exporter missing. Capture/export test remains pending. No upload authorized or attempted.
- UI tool inventory has no available browsers; using locally installed Playwright Chromium for the requested signed-out acceptance and capture fallback if needed.

## Local release results

- `.venv/bin/python -m unittest -q`: **37 passed**, 0.562s, including freshness/closed/stale/cached and missing-history failure checks.
- `node release-browser.mjs`: fresh contexts at 1440×1000 and 390×844 both passed cited new item, Bull/Bear/Risk/Judge, unsupported input, two opposing novel shocks, invalid/ambiguous API input, immutable baseline, cross-navigation export and no horizontal overflow/page errors. Evidence: `exports/release/browser-local.json` and width-specific screenshots.
- Existing `audit_release.py` passed all its scripted cases (251, including parameter matrices; these are not 251 distinct unit tests). Existing keyboard/citation, four mobile layouts, ticker, injection, contradiction and failure-state browser checks passed. Evidence: `exports/release/full-audit.json`.
- Direct public provider comparison: INFY 1229.9000244140625 and TCS 2674.800048828125, each at 2026-12-10T15:29:00+05:30, exactly matched Yahoo chart `timestamp` and `close` row. Evidence: `exports/release/provider-verification.json` plus raw provider responses. Benchmark comparison pending deployed fix.
- New source references and frozen numeric forecast were not retuned. New scenario model is explicitly mechanical, not an LLM or causal model.

## Production verification (1146c13)

- Vercel deployment `dpl_CNYWk4xmkgfYyEeo42YaV52fdm7h`, `strata-i12vm32r0-clarion-fry.vercel.app`, READY; public alias `strata-promptwaves.vercel.app` confirmed by `vercel inspect`.
- Fresh desktop/mobile acceptance suite passed on the public alias: `exports/release/browser-production.json` and screenshots.
- Exact Yahoo timestamp/close comparisons passed for INFY, TCS and Nifty (`25722.44921875`) at 2026-12-10 15:29 IST. The current session is closed; observations correctly use last-close wording, not live.
- Cap 0.6.3 capture test and MP4 export succeeded despite doctor reporting missing standalone exporter. Dedicated Xvfb display test produced genuine 1920×1080, 30 fps local Cap footage. No private apps or notifications exist on that display. No upload performed.
- Demo-readability refinement: use the existing responsive two-column grid for surprise input and output so the original assumptions and baseline/scenario remain visible together on desktop.
