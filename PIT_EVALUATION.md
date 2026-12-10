# Point-in-time forecast evaluation

**Release decision: KEEP.** The 20-session Infosys forecast remains the frozen 0.50 neutral baseline with 100% paper cash. The candidate failed all four predeclared gates, and window-selection dates overlap the outer evaluation. This run is diagnostic.

Gemini prepared the point-in-time dataset and ran the study in Colab session `strata-pit-t4`. Codex recovered the completed outputs via the official Colab CLI, matched the downloaded script’s Python syntax tree to the recovered source, and verified that the saved protocol matches the source and the local checkpoint. Protocol SHA-256 is `4a6bd60cd03fa46b2bc2158043fb9406b877ae6850c62c08b2ba8250c9368210`. The local comparison stopped after logging the protocol hash, without producing inner or outer results. No duplicate job was started.

## Data and selection

NSE Archives supplied monthly constituent and sector snapshots, daily equity bhavcopies and symbol changes. Yahoo Finance supplied the `^NSEI` price index and split checks. The manifest records 4,059 aligned sessions through 2026-12-09 and 3,889 sessions with point-in-time membership. The target uses split-adjusted 20-session price outperformance versus Nifty 50. Each training fold uses matured labels.

The learning curve selected eight years / Nifty 50. Pre-outer candidate selection compared 44 configurations over 2,617 labels on 52 dates and chose L2 logistic regression (C=0.5) with momentum, reversal, volatility, liquidity, and cross-sectional rank features. The curve used to pick the window covers 2023-03-01 through 2025-05-15, within the outer dates below. The separate candidate-selection dates precede the outer period. No protocol or selection rule was changed after recovery.

## Paired comparison

The main schedule used **3,698 paired labels on 74 non-overlapping forecast dates**, 2019-07-12 through 2025-06-12. Full-sample metrics weight each date equally. Selective coverage is the fraction of rows with `|p − 0.5| ≥ 0.02`.

| Model | Accuracy | Balanced accuracy | Brier ↓ | Selective coverage |
| --- | ---: | ---: | ---: | ---: |
| L2 logistic candidate | 50.08% | 49.82% | 0.250411 | 55.76% (2,062 rows, 74 dates) |
| Locked Strata neutral baseline | 49.65% | 50.00% | 0.250000 | 0% (0 rows) |
| Strongest simple comparator, one-dimensional Strata momentum | 50.35% | 50.00% | 0.250211 | Not emitted in the saved run |

Paired 95% intervals resample forecast dates, keeping all stocks on each date together, with 10,000 draws. Accuracy differences are in percentage points. Positive Brier differences indicate a worse score.

| Candidate minus comparator | Accuracy difference (95% CI) | Balanced accuracy difference (95% CI) | Brier difference (95% CI) |
| --- | ---: | ---: | ---: |
| Neutral baseline | +0.44 pp (−2.94 to +3.84) | −0.18 pp (−1.39 to +0.96) | +0.000411 (−0.000963 to +0.001757) |
| Strongest simple comparator | −0.27 pp (−1.57 to +0.95) | −0.18 pp (−1.40 to +0.97) | +0.000200 (−0.000708 to +0.001092) |

The candidate gained in four of six periods. Removing its strongest period left a −0.56 pp difference. The gain, confidence interval, stability and balanced-accuracy/Brier gates all failed. The weekly comparison contains 14,793 overlapping labels on 296 dates, separate from the primary comparison.

The public [aggregate outputs](research/pit/) contain the protocol, learning curve, inner selection and outer evaluation. The data manifest and original downloads remain under `exports/pit_study/` and `exports/pit_study_colab/` locally. Row-level prices, predictions, and datasets are excluded from Git.
