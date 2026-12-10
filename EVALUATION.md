# Dec 10, 2026: NSE Walk-Forward & Holdout Evaluation

## Data Sources & Hygiene

No organizer dataset was published on the Hack2Skill portal. We retained the 4-stock Yahoo Finance (`yfinance`) NSE panel as the reproducible baseline and evaluated an expanded 12-stock Nifty-50 blue-chip panel:

- **Baseline-4 panel:** `RELIANCE.NS`, `TCS.NS`, `INFY.NS`, `HDFCBANK.NS` vs `^NSEI` (1,970 aligned sessions, `2018-12-12` to `2026-12-09`).
- **Expanded-12 panel:** Baseline-4 plus `ICICIBANK.NS`, `SBIN.NS`, `BHARTIARTL.NS`, `ITC.NS`, `LT.NS`, `HINDUNILVR.NS`, `MARUTI.NS`, `SUNPHARMA.NS` vs `^NSEI` (1,969 aligned sessions, `2018-12-12` to `2026-12-08`).
- **Label:** `1` iff stock 20-session close-to-close return exceeds `^NSEI` 20-session return; `0` otherwise.
- **Missing data & availability:** Inner join across common NSE trading sessions (no forward-filling). End-of-day closes at session `t` are available only after NSE close on date `t`; date-only filings are available strictly on sessions `> published_date`. Raw provider price files are excluded from Git.

## Split Protocol & Quality Gates

- **Chronological 80/20 split by date:** Most recent 20% of forecast dates (`2025-07-09` through `2026-11-26`, 17 origins) frozen as the final holdout.
- **Walk-forward validation on earlier 80%:** 44 origins (`2021-12-16` through `2025-06-11`) with a **20-session embargo/purge gap** (`train_origin + 20 <= eval_origin`). All preprocessing (1%–99% winsorization, `StandardScaler`, base-rate prior, regularization `C`) is fit strictly inside each fold.
- **Predeclared gate:** Promote a learned candidate only if validation Brier `<= min(0.2500, base_rate, momentum_10) - 0.0010` AND validation balanced accuracy `> 0.505`, and holdout Brier does not regress vs baselines.

## Frozen 20% Holdout Results (Opened Once)

### Baseline-4 Panel (`n = 68` rows, 17 origins)

| Model | Accuracy | Balanced Acc | Brier ↓ | Coverage (`|p-0.5|>=0.02`) | Selective Acc |
| --- | ---: | ---: | ---: | ---: | ---: |
| `coin_flip` (50% neutral) | 39.71% | 50.00% | 0.2500 | 0.00% | — |
| `base_rate` | 60.29% | 50.00% | 0.2476 | 0.00% | — |
| `momentum_10` | 60.29% | 50.00% | 0.2466 | 8.82% | 100.00% |
| `momentum_60` | 61.76% | 55.65% | 0.2466 | 11.76% | 87.50% |
| `logreg_l2` | 60.29% | 56.96% | 0.2453 | 64.71% | 61.36% |
| `boosted_tree` (val winner) | 54.41% | 52.08% | 0.2456 | 48.53% | 54.55% |

### Expanded-12 Panel (`n = 204` rows, 17 origins)

| Model | Accuracy | Balanced Acc | Brier ↓ | Coverage (`|p-0.5|>=0.02`) | Selective Acc |
| --- | ---: | ---: | ---: | ---: | ---: |
| `coin_flip` (50% neutral) | 46.57% | 50.00% | 0.2500 | 0.00% | — |
| `base_rate` | 46.57% | 50.00% | 0.2500 | 0.00% | — |
| `momentum_10` | 51.47% | 52.56% | 0.2498 | 0.00% | — |
| `momentum_60` | 51.47% | 52.49% | 0.2497 | 0.00% | — |
| `logreg_l2` (val winner) | 49.51% | 51.54% | 0.2500 | 41.18% | 53.57% |
| `boosted_tree` | 49.51% | 50.72% | 0.2480 | 32.84% | 58.21% |

### Apples-to-Apples Baseline-4 Subset of Expanded-12 (`n = 68` rows)

- `coin_flip`: Brier `0.2500`, Bal Acc `50.00%`
- `logreg_l2` (trained on 12 stocks): Brier `0.2501`, Bal Acc `59.67%`, Acc `54.41%`
- `boosted_tree` (trained on 12 stocks): Brier `0.2483`, Bal Acc `55.33%`, Acc `51.47%`

## Promotion Verdict

**Keep conservative `coin_flip` / `ABSTAIN_CASH` baseline (`p = 50%`, `100% paper cash`).** On the larger 12-stock universe, the validation winner (`logreg_l2`) did not beat `0.2500` Brier on the frozen 20% holdout (`0.250004`), and no model approaches 98% accuracy on daily-close equity returns. Strata therefore displays the honest abstention state alongside the full benchmark table.

## Verified Google Colab CLI Execution

- **Runtime:** Google Colab CPU session `strata-bench` (`Python 3.13.18`, 2 vCPU, `numpy 2.4.6`, `scikit-learn 1.6.1`); GPU not needed given `38.47s` full CPU benchmark runtime.
- **Smoke test:** Passed (`0.102s`, `lr_acc=0.8200`, `hgb_acc=0.8200` on synthetic sanity check).
- **Reproducibility:** Identical `logreg_l2` (`0.2500` holdout Brier, `51.54%` bal acc), `momentum_10` (`0.2498`), `base_rate` (`0.2500`), and `coin_flip` (`0.2500`) on `expanded12` (`n = 204`); `boosted_tree` scored `0.2478` Brier (`52.30%` bal acc). Promotion verdict unchanged (`ABSTAIN_CASH`).
- **Artifacts saved locally (ignored from Git):** `exports/colab/colab_benchmark_report.json`, `exports/colab/strata-bench.ipynb`, `exports/colab/strata-bench.jsonl`, `exports/colab/smoke_test.log`, `exports/colab/colab_train.log`. Session `strata-bench` terminated after download.
