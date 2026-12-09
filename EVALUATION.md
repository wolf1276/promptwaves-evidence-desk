# Dec 9, 2026: NSE daily-close evaluation

Fetched four NSE-listed instruments and the Nifty 50 price index through yfinance. The aligned panel contains 1,970 dates from Dec 11, 2018 through Dec 8, 2026. Raw provider data is not in Git.

The label is whether a stock's percentage close-to-close return exceeds the index's over the next 20 aligned sessions. The final test starts Aug 20, 2024 and ends at the last observable label on Nov 25, 2026. It contains 28 non-overlapping windows and 112 stock outcomes; stocks in the same window are correlated. The evaluation freezes the fit before the test starts. A separate production-style refit uses all matured labels, but never changes the reported test predictions.

| Candidate | Earlier validation Brier | Held-out accuracy | Held-out Brier |
| --- | ---: | ---: | ---: |
| Fixed probability 50% (selected on validation) | 0.250000 | 45.54% | 0.250000 |
| Smoothed historical base rate | 0.250525 | 54.46% | 0.248922 |
| 10-session relative momentum | 0.250444 | 57.14% | 0.247829 |
| 60-session relative momentum | 0.251365 | 52.68% | 0.248711 |

Lower Brier is better. All learned candidates failed to improve on 0.25 in the earlier validation block, so the chosen forecast stays at 50% and the current paper allocation stays in cash. The 57.14% row is a retrospective comparison, not a reason to switch models after seeing test labels. For the fixed 50% baseline, the classifier labels an exact tie as positive, so its reported accuracy equals the fraction of positives; it is not a random draw.

The 98% target was not met. This small example does not establish an edge. Price-only labels exclude payouts and costs. The provider's historical close series may be revised. No raw provider data, investment recommendation, or real order is included.
