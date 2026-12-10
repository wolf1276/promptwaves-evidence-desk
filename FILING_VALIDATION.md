# Dated filing evidence

Historical experiment note. The current judging release adds novel hypothetical shocks; see [RELEASE_CHECKS.md](RELEASE_CHECKS.md) for current production checks. The limitations below describe the earlier filing-only iteration.

The candidate build adds six source-linked claims from three issuers, each with its original publication day, document URL, passage locator and exact recorded claim. This is a curated proof of concept, not automatic news verification or an LLM agent. The source cards are contextual: they do not affect model probabilities or paper allocations.

- [Reliance results](https://www.ril.com/sites/default/files/2026-10/SE_30102026_MR.pdf), Oct 30, 2026. Consolidated gross revenue and Reliance Retail EBITDA are separate, cited claims.
- [TCS results](https://www.tcs.com/who-we-are/newsroom/press-release/tcs-financial-results-q2-fy-2027), Oct 8, 2026. USD revenue and operating margin.
- [Infosys results](https://www.infosys.com/investors/documents/exchange-filings/2026/outcome-board-meeting23oct2026.pdf), Oct 23, 2026. USD revenue, constant-currency growth and operating margin.

## Forecast evidence check

Aligned 10 Reliance quarterly release dates from the [issuer archive](https://www.ril.com/investors/financial-reporting) with the Yahoo Finance price panel. Each outcome starts at the first session strictly after publication and compares the next 20 session returns against Nifty 50. There were 4 outperformance outcomes in 10 events. This is an event count, **not a forecast accuracy result**. Release timing alone did not qualify for model training or promotion. The SEC structured fact route supplied largely annual report facts for checked measures, not enough clean quarterly point-in-time coverage to bridge the gap. A next attempt needs actual comparable financial figures over many issuers and periods and an untouched holdout.

## Run

With the original provider-price file, start the local app as shown in README. Set `NSE_SYMBOL` to `RELIANCE.NS`, `TCS.NS`, or `INFY.NS` to select proof-of-concept filing coverage. Open a cited claim and choose **Review cited claim**. A claim with an altered number, an unrecognized ID, or appended text is excluded. A genuine supplied source is recognized but does not trigger a forecast recalculation. This deliberately does not claim to pass the live Market Shock rerun requirement.

The app treats dates conservatively: a publication is available only at a later forecast session, never at a same-day close when the release hour is unknown. Yahoo raw prices and downloaded filing documents are not packaged. No GitHub change or contest submission was made by this iteration.
