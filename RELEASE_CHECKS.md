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

## Final gate evidence (5d79115)

| Gate | Result | Authoritative evidence |
| --- | --- | --- |
| Indian market observations | PASS | `exports/release/provider-verification.json` compares stock/Nifty timestamps and closes to exact Yahoo rows. `market-production.json` checks displayed prices, source drawer timestamps, ticker switching, unsupported ticker and simulated feed failure without history. |
| Signed-out live judging | PASS | `browser-production-final.json`: desktop/mobile fresh sessions enter a new issuer headline, rerun, open exact citation, inspect Bull/Bear/Risk/Judge, then reject an unsupported rumor. Original issuer headline independently checked at its linked publisher page. |
| Novel surprise shocks | PASS | Same browser evidence runs an export-restriction decline and AI-productivity rise, rejects ambiguous/invalid inputs, verifies baseline fingerprint, preserves review records and exports scenario across navigation. Unit tests cover extremes, repeats, explicit assumptions and active/cash portfolio arithmetic. |

The public alias's exact deployed SHA `5d79115231c332d2e4c5a8431d1fa7a169188f24` was read from Vercel's deployment API, and production `desk.js` was byte-compared to the worktree. Evidence: `exports/release/commit-deployment.json`. A fresh context showed no previous scenario. Current observations are last-close observations, not a claim of market-open testing; open/delayed/stale cases use controlled unit inputs. Provider failure in the production UI check was deliberately injected at the browser network boundary and labeled as a simulation.

The official RBI policy page was also checked: paragraph 10 matches the existing replay passage. No frozen forecast, source catalog or model promotion changed.

## Demo production notes

Cap locally captured the production workflow on an isolated 1920×1080 display. The first capture ended after the second shock when its display/browser closed, before the portfolio segment. The ending is recorded separately through actual production actions and joined; no actions or outcomes are fabricated. A lost-display Cap tail attempt timed out on stopping and is not used. FFmpeg supplies captions and the requested three smooth 1.3× focus zooms and meaningful click highlights. Raw projects and provider responses remain in ignored `exports/release/`, outside Git. Initial media QA found black frames after the display disconnected. That damaged tail was discarded. The final edit uses the first 132 seconds plus a fresh 46-second production capture of the opposing shock, export and walkthrough. No black frames from the failed capture are included.


## Final media QA

- Artifact: `/home/ahir/Projects/promptwaves-evidence-desk/exports/release/strata-demo.mp4`.
- `ffprobe`: exactly **178.000000 seconds**, **1920×1080**, **H.264**, **30 fps**, **yuv420p**. Captions are burned into a separate 90-pixel bottom band and do not cover controls.
- Three cosine-eased 1.3× zooms: quote/source timestamp (27–41s), Judge citation (66–79s), shock entry/run (89–110s). The source zooms retain the entire source drawer; the shock result pulls back to show input, baseline and scenario together. Highlights use coordinates and times of actual meaningful browser clicks. Ordinary movement remains unzoomed.
- Reviewed the complete visual timeline at one-second intervals, plus full-resolution frames of sources, input, both shock results, export and closing URL. Fixed source-drawer clipping and discarded the damaged black tail before final export. Final FFmpeg black detection found no black intervals; full-file decode emitted no errors.
- Demo JSON download independently checked: original sealed baseline unchanged, positive hypothetical shock +9% over 20 sessions included.
- Evidence: `exports/release/demo-ffprobe.json`, `demo-decode-errors.txt`, `video-blackcheck.log`, `video-review/`, `demo-export.json`, `demo-sha256.txt`. Real-time Chromium playback completion is recorded separately in `playback-result.json`.
- Source corroboration: the issuer earnings-call transcript page 4 confirms the quoted revenue passage; the issuer Q2 fact sheet page 3 confirms the operating-margin row. The older exchange-filing PDF URL returned HTTP 403 to automated retrieval; the passage remains corroborated by the issuer fact sheet at https://www.infosys.com/investors/reports-filings/quarterly-results/2026-2027/q2/documents/fact-sheet.pdf#page=3 . No frozen source records were replaced.
- No video uploaded, no Devfolio submission and no Hack2Skill retry used.
