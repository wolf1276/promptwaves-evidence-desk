"""Walk-forward NSE 20-session outperformance benchmark (Colab CLI & local compatible).

Runs a leak-free chronological 80/20 split (most recent 20% frozen as final holdout)
with an embargo/purge gap >= H (20 sessions) so overlapping labels never leak across
train/validation or train+val/holdout boundaries.

Usage (local):
    .venv/bin/python benchmark_colab.py --baseline data/nse-prices-baseline4.json \
        --expanded data/nse-prices-expanded12.json --out exports/colab/benchmark_report.json

Usage (Google Colab CLI, CPU runtime):
    colab run -s strata-bench benchmark_colab.py --fetch --out /content/benchmark_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import time
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

HORIZON = 20
MIN_LOOKBACK = 60
EMBARGO_SESSIONS = HORIZON
IST = ZoneInfo("Asia/Kolkata")

BASELINE_SYMBOLS = ("RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS")
EXPANDED_SYMBOLS = (
    "RELIANCE.NS",
    "TCS.NS",
    "INFY.NS",
    "HDFCBANK.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "BHARTIARTL.NS",
    "ITC.NS",
    "LT.NS",
    "HINDUNILVR.NS",
    "MARUTI.NS",
    "SUNPHARMA.NS",
)
BENCHMARK = "^NSEI"


def fetch_panel(symbols: tuple[str, ...], benchmark: str = BENCHMARK) -> dict:
    """Fetch 8 years of completed NSE daily closes via yfinance."""
    import yfinance as yf

    now = datetime.now(IST)
    start = now.date() - timedelta(days=365 * 8)
    result = {}
    for ticker in (*symbols, benchmark):
        frame = yf.Ticker(ticker).history(
            start=start.isoformat(),
            end=now.date().isoformat(),
            interval="1d",
            auto_adjust=False,
            actions=False,
            timeout=15,
            raise_errors=True,
        )
        result[ticker] = {
            stamp.date().isoformat(): float(value)
            for stamp, value in frame["Close"].items()
            if math.isfinite(value) and value > 0 and stamp.date() < now.date()
        }
        if len(result[ticker]) < 850:
            raise ValueError(f"{ticker}: fewer than 850 valid closes")
    return {
        "provider": "Yahoo Finance via yfinance",
        "retrieved_at": now.isoformat(),
        "benchmark": benchmark,
        "prices": result,
    }


def align_panel(payload: dict) -> tuple[list[str], dict[str, np.ndarray], np.ndarray]:
    """Inner-join all symbols and benchmark on common NSE trading dates."""
    prices = payload["prices"]
    bench = payload["benchmark"]
    symbols = [k for k in prices if k != bench]
    common = sorted(set.intersection(*(set(q) for q in prices.values())))
    if len(common) < 850:
        raise ValueError("Insufficient aligned sessions")
    idx_closes = np.array([prices[bench][d] for d in common], dtype=np.float64)
    sym_closes = {
        s: np.array([prices[s][d] for d in common], dtype=np.float64)
        for s in symbols
    }
    return common, sym_closes, idx_closes


def _pct_return(arr: np.ndarray, start: int, end: int) -> float:
    return float(arr[end] / arr[start] - 1.0)


def _realized_vol(arr: np.ndarray, t: int, window: int) -> float:
    sl = arr[t - window : t + 1]
    rets = np.diff(sl) / sl[:-1]
    return float(np.std(rets, ddof=0))


def _drawdown(arr: np.ndarray, t: int, window: int) -> float:
    sl = arr[t - window + 1 : t + 1]
    peak = np.maximum.accumulate(sl)
    dd = (peak - sl) / peak
    return float(np.max(dd))


def build_dataset(
    dates: list[str],
    sym_closes: dict[str, np.ndarray],
    idx_closes: np.ndarray,
) -> dict:
    """Build point-in-time feature matrix and 20-session excess-return labels."""
    symbols = list(sym_closes.keys())
    n_dates = len(dates)
    valid_t = list(range(MIN_LOOKBACK, n_dates - HORIZON))

    # Precompute cross-sectional 20-session relative return ranks strictly at each date t.
    cs_rank: dict[tuple[int, str], float] = {}
    for t in valid_t:
        idx_ret20 = _pct_return(idx_closes, t - 20, t)
        rels = {
            s: _pct_return(sym_closes[s], t - 20, t) - idx_ret20 for s in symbols
        }
        ordered = sorted(rels.items(), key=lambda kv: kv[1])
        denom = max(1, len(ordered) - 1)
        for rank_i, (s, _) in enumerate(ordered):
            cs_rank[(t, s)] = rank_i / denom

    rows_x = []
    rows_y = []
    rows_t = []
    rows_sym = []
    rows_mom10 = []
    rows_mom60 = []

    for t in valid_t:
        idx_ret5 = _pct_return(idx_closes, t - 5, t)
        idx_ret10 = _pct_return(idx_closes, t - 10, t)
        idx_ret20 = _pct_return(idx_closes, t - 20, t)
        idx_ret60 = _pct_return(idx_closes, t - 60, t)
        idx_vol20 = _realized_vol(idx_closes, t, 20)
        idx_fwd = _pct_return(idx_closes, t, t + HORIZON)

        for s in symbols:
            arr = sym_closes[s]
            rel5 = _pct_return(arr, t - 5, t) - idx_ret5
            rel10 = _pct_return(arr, t - 10, t) - idx_ret10
            rel20 = _pct_return(arr, t - 20, t) - idx_ret20
            rel60 = _pct_return(arr, t - 60, t) - idx_ret60
            vol10 = _realized_vol(arr, t, 10)
            vol20 = _realized_vol(arr, t, 20)
            vol60 = _realized_vol(arr, t, 60)
            vol_ratio = vol10 / max(vol60, 1e-6)
            dd60 = _drawdown(arr, t, 60)
            dist_hi20 = float(arr[t] / np.max(arr[t - 19 : t + 1]) - 1.0)
            dist_hi60 = float(arr[t] / np.max(arr[t - 59 : t + 1]) - 1.0)
            rank20 = cs_rank[(t, s)]

            y = int((_pct_return(arr, t, t + HORIZON) - idx_fwd) > 0.0)
            rows_x.append(
                [
                    rel5,
                    rel10,
                    rel20,
                    rel60,
                    vol10,
                    vol20,
                    vol60,
                    vol_ratio,
                    dd60,
                    dist_hi20,
                    dist_hi60,
                    rank20,
                    idx_ret20,
                    idx_vol20,
                ]
            )
            rows_y.append(y)
            rows_t.append(t)
            rows_sym.append(s)
            rows_mom10.append(max(-3.0, min(3.0, 10.0 * rel10)))
            rows_mom60.append(max(-3.0, min(3.0, 10.0 * rel60)))

    return {
        "dates": dates,
        "symbols": symbols,
        "X": np.asarray(rows_x, dtype=np.float64),
        "y": np.asarray(rows_y, dtype=np.int64),
        "t": np.asarray(rows_t, dtype=np.int64),
        "sym": np.asarray(rows_sym),
        "mom10": np.asarray(rows_mom10, dtype=np.float64),
        "mom60": np.asarray(rows_mom60, dtype=np.float64),
    }


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def _fit_1d_shrunk_logistic(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    prior = float((np.sum(y) + 1.0) / (len(y) + 2.0))
    a = math.log(prior / (1.0 - prior))
    b = 0.0
    for _ in range(80):
        err = _sigmoid(a + b * x) - y
        a -= 0.4 * float(np.mean(err))
        b -= 0.4 * (float(np.mean(err * x)) + 0.05 * b)
    return prior, a, b


def compute_metrics(probs: np.ndarray, y: np.ndarray, abstain_tau: float = 0.02) -> dict:
    """Compute accuracy, balanced accuracy, Brier score, and abstention coverage."""
    preds = (probs >= 0.5).astype(np.int64)
    acc = float(np.mean(preds == y))
    brier = float(np.mean((probs - y) ** 2))
    pos_mask = y == 1
    neg_mask = y == 0
    tpr = float(np.mean(preds[pos_mask] == 1)) if np.any(pos_mask) else 0.0
    tnr = float(np.mean(preds[neg_mask] == 0)) if np.any(neg_mask) else 0.0
    bal_acc = 0.5 * (tpr + tnr)

    active = np.abs(probs - 0.5) >= abstain_tau
    coverage = float(np.mean(active))
    if np.any(active):
        sel_preds = preds[active]
        sel_y = y[active]
        sel_acc = float(np.mean(sel_preds == sel_y))
        sp = sel_y == 1
        sn = sel_y == 0
        sel_bal = 0.5 * (
            (float(np.mean(sel_preds[sp] == 1)) if np.any(sp) else 0.0)
            + (float(np.mean(sel_preds[sn] == 0)) if np.any(sn) else 0.0)
        )
    else:
        sel_acc = None
        sel_bal = None

    return {
        "rows": int(len(y)),
        "accuracy": round(acc, 6),
        "balanced_accuracy": round(bal_acc, 6),
        "brier": round(brier, 6),
        "observed_outperformance_rate": round(float(np.mean(y)), 6),
        "abstain_tau": abstain_tau,
        "coverage": round(coverage, 6),
        "selective_accuracy": None if sel_acc is None else round(sel_acc, 6),
        "selective_balanced_accuracy": None if sel_bal is None else round(sel_bal, 6),
    }


def _clip_fit_transform(X_train: np.ndarray, X_eval: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lo = np.percentile(X_train, 1.0, axis=0)
    hi = np.percentile(X_train, 99.0, axis=0)
    scaler = StandardScaler()
    Xt = scaler.fit_transform(np.clip(X_train, lo, hi))
    Xe = scaler.transform(np.clip(X_eval, lo, hi))
    return Xt, Xe


def evaluate_panel(ds: dict, subset_symbols: tuple[str, ...] | None = None) -> dict:
    """Run leak-free 80/20 split with walk-forward validation on earlier 80%."""
    dates = ds["dates"]
    all_origins = list(range(300, len(dates) - HORIZON, HORIZON))
    holdout_n = max(8, int(round(len(all_origins) * 0.20)))
    dev_origins = all_origins[:-holdout_n]
    holdout_origins = all_origins[-holdout_n:]

    # Enforce purge/embargo gap >= HORIZON between dev and holdout.
    holdout_start_t = holdout_origins[0]
    train_cutoff_t = holdout_start_t - EMBARGO_SESSIONS

    # Walk-forward validation folds inside the earlier 80% (start after 24 origins for warm-up).
    wf_start = max(12, len(dev_origins) // 3)
    val_origins = dev_origins[wf_start:]

    X, y, t_arr, sym_arr = ds["X"], ds["y"], ds["t"], ds["sym"]
    mom10, mom60 = ds["mom10"], ds["mom60"]

    # Tune LogisticRegression C strictly on walk-forward validation folds.
    c_grid = (0.01, 0.05, 0.2, 1.0)
    c_briers = {}
    for c_val in c_grid:
        ps, ys = [], []
        for origin_t in val_origins:
            tr_mask = t_arr <= (origin_t - EMBARGO_SESSIONS)
            ev_mask = t_arr == origin_t
            Xt, Xe = _clip_fit_transform(X[tr_mask], X[ev_mask])
            clf = LogisticRegression(C=c_val, max_iter=500)
            clf.fit(Xt, y[tr_mask])
            p_raw = clf.predict_proba(Xe)[:, 1]
            prior = float((np.sum(y[tr_mask]) + 1.0) / (np.sum(tr_mask) + 2.0))
            ps.extend((0.5 * prior + 0.5 * p_raw).tolist())
            ys.extend(y[ev_mask].tolist())
        c_briers[c_val] = float(np.mean((np.array(ps) - np.array(ys)) ** 2))
    best_c = min(c_briers, key=c_briers.get)

    model_names = (
        "coin_flip",
        "base_rate",
        "momentum_10",
        "momentum_60",
        "logreg_l2",
        "boosted_tree",
    )

    def run_origins(origins: list[int], frozen_cutoff: int | None = None) -> dict[str, dict]:
        preds_all = {m: [] for m in model_names}
        y_all = []
        sym_eval = []

        frozen_models = None
        if frozen_cutoff is not None:
            tr_mask = t_arr <= frozen_cutoff
            prior10, a10, b10 = _fit_1d_shrunk_logistic(mom10[tr_mask], y[tr_mask])
            _, a60, b60 = _fit_1d_shrunk_logistic(mom60[tr_mask], y[tr_mask])
            lo = np.percentile(X[tr_mask], 1.0, axis=0)
            hi = np.percentile(X[tr_mask], 99.0, axis=0)
            scaler = StandardScaler().fit(np.clip(X[tr_mask], lo, hi))
            Xt = scaler.transform(np.clip(X[tr_mask], lo, hi))
            lr = LogisticRegression(C=best_c, max_iter=500).fit(Xt, y[tr_mask])
            hgb = HistGradientBoostingClassifier(
                max_depth=3,
                max_iter=60,
                learning_rate=0.05,
                l2_regularization=5.0,
                min_samples_leaf=30,
                random_state=42,
            ).fit(Xt, y[tr_mask])
            frozen_models = (prior10, a10, b10, a60, b60, lo, hi, scaler, lr, hgb)

        for origin_t in origins:
            ev_mask = t_arr == origin_t
            if frozen_models is None:
                tr_mask = t_arr <= (origin_t - EMBARGO_SESSIONS)
                prior10, a10, b10 = _fit_1d_shrunk_logistic(mom10[tr_mask], y[tr_mask])
                _, a60, b60 = _fit_1d_shrunk_logistic(mom60[tr_mask], y[tr_mask])
                lo = np.percentile(X[tr_mask], 1.0, axis=0)
                hi = np.percentile(X[tr_mask], 99.0, axis=0)
                scaler = StandardScaler().fit(np.clip(X[tr_mask], lo, hi))
                Xt = scaler.transform(np.clip(X[tr_mask], lo, hi))
                lr = LogisticRegression(C=best_c, max_iter=500).fit(Xt, y[tr_mask])
                hgb = HistGradientBoostingClassifier(
                    max_depth=3,
                    max_iter=60,
                    learning_rate=0.05,
                    l2_regularization=5.0,
                    min_samples_leaf=30,
                    random_state=42,
                ).fit(Xt, y[tr_mask])
            else:
                prior10, a10, b10, a60, b60, lo, hi, scaler, lr, hgb = frozen_models

            Xe = scaler.transform(np.clip(X[ev_mask], lo, hi))
            n_ev = int(np.sum(ev_mask))
            p_m10 = 0.5 * (prior10 + _sigmoid(a10 + b10 * mom10[ev_mask]))
            p_m60 = 0.5 * (prior10 + _sigmoid(a60 + b60 * mom60[ev_mask]))
            p_lr = 0.5 * prior10 + 0.5 * lr.predict_proba(Xe)[:, 1]
            p_hgb = 0.5 * prior10 + 0.5 * hgb.predict_proba(Xe)[:, 1]

            preds_all["coin_flip"].extend([0.5] * n_ev)
            preds_all["base_rate"].extend([prior10] * n_ev)
            preds_all["momentum_10"].extend(p_m10.tolist())
            preds_all["momentum_60"].extend(p_m60.tolist())
            preds_all["logreg_l2"].extend(p_lr.tolist())
            preds_all["boosted_tree"].extend(p_hgb.tolist())
            y_all.extend(y[ev_mask].tolist())
            sym_eval.extend(sym_arr[ev_mask].tolist())

        y_np = np.asarray(y_all, dtype=np.int64)
        sym_np = np.asarray(sym_eval)
        out = {
            "all_symbols": {
                m: compute_metrics(np.asarray(preds_all[m]), y_np) for m in model_names
            }
        }
        if subset_symbols:
            sub_mask = np.isin(sym_np, list(subset_symbols))
            out["baseline4_subset"] = {
                m: compute_metrics(np.asarray(preds_all[m])[sub_mask], y_np[sub_mask])
                for m in model_names
            }
        return out

    val_res = run_origins(val_origins, frozen_cutoff=None)
    # Predeclared quality gate on walk-forward validation BEFORE touching holdout:
    val_metrics = val_res["all_symbols"]
    candidates = ("base_rate", "momentum_10", "momentum_60", "logreg_l2", "boosted_tree")
    best_cand = min(candidates, key=lambda m: val_metrics[m]["brier"])
    brier_gate = min(
        0.2500,
        val_metrics["base_rate"]["brier"],
        val_metrics["momentum_10"]["brier"],
    ) - 0.0010
    passes_gate = (
        val_metrics[best_cand]["brier"] <= brier_gate
        and val_metrics[best_cand]["balanced_accuracy"] > 0.505
    )
    selected_model = best_cand if passes_gate else "coin_flip"

    # Open frozen 20% holdout ONCE.
    holdout_res = run_origins(holdout_origins, frozen_cutoff=train_cutoff_t)

    return {
        "symbols": ds["symbols"],
        "symbol_count": len(ds["symbols"]),
        "input_sessions": len(dates),
        "input_start": dates[0],
        "as_of_date": dates[-1],
        "horizon_sessions": HORIZON,
        "embargo_sessions": EMBARGO_SESSIONS,
        "tuned_logreg_C": best_c,
        "validation_origins": len(val_origins),
        "validation_from": dates[val_origins[0]],
        "validation_through": dates[val_origins[-1]],
        "holdout_origins": len(holdout_origins),
        "holdout_fit_cutoff": dates[train_cutoff_t],
        "holdout_from": dates[holdout_origins[0]],
        "holdout_through_label_date": dates[holdout_origins[-1] + HORIZON],
        "predeclared_gate": {
            "rule": "Brier <= min(0.2500, base_rate, momentum_10) - 0.0010 AND balanced_accuracy > 0.505 on walk-forward validation",
            "best_validation_candidate": best_cand,
            "best_validation_brier": val_metrics[best_cand]["brier"],
            "best_validation_balanced_accuracy": val_metrics[best_cand]["balanced_accuracy"],
            "passes_gate": passes_gate,
            "selected_model": selected_model,
        },
        "validation": val_res,
        "holdout": holdout_res,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", default="data/nse-prices-baseline4.json")
    parser.add_argument("--expanded", default="data/nse-prices-expanded12.json")
    parser.add_argument("--fetch", action="store_true", help="Fetch fresh data via yfinance")
    parser.add_argument("--out", default="exports/colab/benchmark_report.json")
    args = parser.parse_args()

    t0 = time.perf_counter()
    if args.fetch:
        base_payload = fetch_panel(BASELINE_SYMBOLS)
        exp_payload = fetch_panel(EXPANDED_SYMBOLS)
    else:
        base_payload = json.loads(Path(args.baseline).read_text())
        exp_payload = json.loads(Path(args.expanded).read_text())

    b_dates, b_sym, b_idx = align_panel(base_payload)
    e_dates, e_sym, e_idx = align_panel(exp_payload)

    base_report = evaluate_panel(build_dataset(b_dates, b_sym, b_idx))
    exp_report = evaluate_panel(
        build_dataset(e_dates, e_sym, e_idx), subset_symbols=BASELINE_SYMBOLS
    )

    elapsed = round(time.perf_counter() - t0, 3)
    report = {
        "generated_at": datetime.now(IST).isoformat(),
        "runtime_seconds": elapsed,
        "baseline4": base_report,
        "expanded12": exp_report,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Benchmark completed in {elapsed}s -> {out_path}")
    for name, block in (("baseline4", base_report), ("expanded12", exp_report)):
        gate = block["predeclared_gate"]
        print(
            f"[{name}] selected={gate['selected_model']} passes_gate={gate['passes_gate']} "
            f"(best_val={gate['best_validation_candidate']} brier={gate['best_validation_brier']})"
        )
        for m, v in block["holdout"]["all_symbols"].items():
            print(
                f"  holdout {m:14s}: acc={v['accuracy']:.4f} bal_acc={v['balanced_accuracy']:.4f} "
                f"brier={v['brier']:.4f} cov={v['coverage']:.2f} n={v['rows']}"
            )


if __name__ == "__main__":
    main()
