"""Reproducible point-in-time Nifty 50 / Nifty 100 walk-forward study for Strata.

Single reproducible command (local):
    .venv/bin/python run_pit_experiment.py --all

Colab CLI execution (after uploading data/pit_nse/pit_nifty100_dataset.npz):
    colab run -s strata-pit run_pit_experiment.py --npz /content/pit_nifty100_dataset.npz \
        --out-dir /content/pit_study --skip-repro
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

IST = ZoneInfo("Asia/Kolkata")
HORIZON = 20
EMBARGO = HORIZON
WARMUP = 125  # Need 120-session lookback + buffer
SESSIONS_PER_YEAR = 246
OLD_HOLDOUT_START = "2025-07-09"  # Previously seen in EVALUATION.md; excluded from fresh outer test

# Six chronological outer market periods (6.0 years, completely disjoint from old holdout)
OUTER_PERIODS = (
    ("2019-H2", "2019-07-01", "2019-12-31"),
    ("2020", "2020-01-01", "2020-12-31"),
    ("2021", "2021-01-01", "2021-12-31"),
    ("2022", "2022-01-01", "2022-12-31"),
    ("2023", "2023-01-01", "2023-12-31"),
    ("2024-2025H1", "2024-01-01", "2025-06-30"),
)

FEATURE_GROUPS = {
    "G1_mom": [
        "rel_ret_10", "rel_ret_20", "rel_ret_60", "rel_ret_120",
        "rel_accel_20_60", "idx_ret_20", "idx_ret_60",
    ],
    "G2_rev": [
        "rel_ret_1", "rel_ret_3", "rel_ret_5", "close_loc_5",
        "dist_hi_20", "dist_lo_20", "dd_60",
    ],
    "G3_vol": [
        "vol_10", "vol_20", "vol_60", "vol_ratio_10_60",
        "down_vol_20", "idx_vol_20", "beta_60",
    ],
    "G4_liq": [
        "log_trdval_20", "trdval_shock_5_60", "amihud_20", "vol_ret_corr_20",
    ],
    "G5_rank": [
        "cs_rank_rel5", "cs_rank_rel20", "cs_rank_rel60",
        "cs_rank_vol20", "cs_rank_trdval20", "cs_rank_amihud20",
    ],
    "G6_sec": [
        "sec_rel_ret_5", "sec_rel_ret_20", "sec_rel_ret_60",
        "sec_mom_20", "sec_cs_rank_20",
    ],
}

FEATURE_NAMES = [f for grp in FEATURE_GROUPS.values() for f in grp]
FEATURE_IDX = {name: i for i, name in enumerate(FEATURE_NAMES)}

FEATURE_ABLATION_GRID = (
    ("G1_mom", ("G1_mom",)),
    ("G1+G2_mom_rev", ("G1_mom", "G2_rev")),
    ("G1..G3_mom_rev_vol", ("G1_mom", "G2_rev", "G3_vol")),
    ("G1..G4_plus_liq", ("G1_mom", "G2_rev", "G3_vol", "G4_liq")),
    ("G1..G5_plus_rank", ("G1_mom", "G2_rev", "G3_vol", "G4_liq", "G5_rank")),
    ("G1..G6_all_plus_sec", ("G1_mom", "G2_rev", "G3_vol", "G4_liq", "G5_rank", "G6_sec")),
    ("G2+G3+G5_rev_vol_rank", ("G2_rev", "G3_vol", "G5_rank")),
)

LOGREG_C_GRID = (0.005, 0.02, 0.1, 0.5)
GBT_CONFIGS = (
    {"name": "gbt_d2_l50_reg20", "max_depth": 2, "min_samples_leaf": 50, "l2_regularization": 20.0, "max_iter": 80, "learning_rate": 0.03},
    {"name": "gbt_d2_l100_reg20", "max_depth": 2, "min_samples_leaf": 100, "l2_regularization": 20.0, "max_iter": 80, "learning_rate": 0.03},
    {"name": "gbt_d3_l100_reg20", "max_depth": 3, "min_samples_leaf": 100, "l2_regularization": 20.0, "max_iter": 80, "learning_rate": 0.03},
    {"name": "gbt_d3_l100_reg5", "max_depth": 3, "min_samples_leaf": 100, "l2_regularization": 5.0, "max_iter": 60, "learning_rate": 0.03},
)


def _sha256_json(obj: dict) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_predeclared_protocol() -> dict:
    """Freeze all evaluation, selection, and promotion rules before opening outer results."""
    proto = {
        "target": "y_{i,t} = 1 iff 20-session split-adjusted stock price return > Nifty 50 (^NSEI) 20-session price return",
        "horizon_sessions": HORIZON,
        "embargo_sessions": EMBARGO,
        "label_maturity_rule": "train_origin + 20 <= fit_cutoff",
        "primary_schedule": "Fixed 1 non-overlapping evaluation date every 20 NSE trading sessions",
        "robustness_schedule": "Weekly overlapping evaluation every 5 NSE trading sessions (separate report)",
        "old_holdout_exclusion": f"Dates >= {OLD_HOLDOUT_START} (previously seen in EVALUATION.md) excluded from fresh outer test",
        "outer_periods": [
            {"label": lbl, "start": s, "end": e} for lbl, s, e in OUTER_PERIODS
        ],
        "date_weighting": "Equal weight per forecast date (row weight = 1 / (N_dates * N_stocks_on_date))",
        "sample_size_selection_rule": {
            "description": "Smallest setup (fewest trailing years, preferring Nifty 50 over Nifty 100 on ties) within +0.0005 Brier AND -0.50 pp accuracy of best inner-validation setup on identical Nifty 50 validation dates.",
            "brier_tolerance": 0.0005,
            "accuracy_tolerance": 0.0050,
        },
        "candidate_selection_rule": {
            "description": "On inner validation only, select (model_family, feature_groups, hyperparams) maximizing date-weighted directional accuracy subject to inner-val Brier <= min(0.2500, best_simple_baseline_brier) and inner-val balanced_accuracy >= 0.5050 (ties broken by lowest Brier); if none meets the constraint, select lowest inner-val Brier.",
            "max_brier": 0.2500,
            "min_balanced_accuracy": 0.5050,
        },
        "outer_promotion_gates": {
            "practical_accuracy_target_pp": 3.00,
            "bootstrap_ci_level": 0.95,
            "bootstrap_replicates": 10000,
            "bootstrap_seed": 20261210,
            "ci_must_exclude_zero": True,
            "min_positive_periods": 4,
            "leave_best_period_out_min_gain_pp": 1.50,
            "max_bal_acc_regression_pp": 0.50,
            "min_outer_bal_acc": 0.5100,
            "max_brier_regression": 0.0005,
            "max_outer_brier": 0.2500,
        },
    }
    proto["protocol_sha256"] = _sha256_json(proto)
    return proto


def _rank_01(vals: np.ndarray) -> np.ndarray:
    n = len(vals)
    if n <= 1:
        return np.full(n, 0.5, dtype=np.float64)
    order = np.argsort(vals, kind="mergesort")
    ranks = np.empty(n, dtype=np.float64)
    ranks[order] = np.arange(n, dtype=np.float64) / (n - 1)
    return ranks


def _rolling_nanmean_std_count(arr: np.ndarray, w: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized O(T*E) rolling nanmean, nanstd (ddof=0), and valid count along axis=0."""
    T, E = arr.shape
    valid = np.isfinite(arr)
    x = np.where(valid, arr, 0.0)
    cs_c = np.vstack([np.zeros((1, E)), np.cumsum(valid, axis=0)])
    cs_x = np.vstack([np.zeros((1, E)), np.cumsum(x, axis=0)])
    cs_x2 = np.vstack([np.zeros((1, E)), np.cumsum(x * x, axis=0)])

    cnt = np.zeros((T, E), dtype=np.float64)
    mean = np.full((T, E), np.nan, dtype=np.float64)
    std = np.full((T, E), np.nan, dtype=np.float64)

    c_w = cs_c[w:] - cs_c[:-w]
    s_w = cs_x[w:] - cs_x[:-w]
    s2_w = cs_x2[w:] - cs_x2[:-w]
    safe_c = np.where(c_w > 0, c_w, 1.0)
    m_w = s_w / safe_c
    v_w = np.maximum(0.0, s2_w / safe_c - m_w * m_w)

    cnt[w - 1 :] = c_w
    mean[w - 1 :] = np.where(c_w > 0, m_w, np.nan)
    std[w - 1 :] = np.where(c_w > 0, np.sqrt(v_w), np.nan)
    return mean, std, cnt


def _rolling_cov_with_1d(arr: np.ndarray, vec: np.ndarray, w: int) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized O(T*E) rolling covariance(arr[:,e], vec) and valid count along axis=0."""
    T, E = arr.shape
    v2 = vec[:, None]
    valid = np.isfinite(arr) & np.isfinite(v2)
    x = np.where(valid, arr, 0.0)
    y = np.where(valid, v2, 0.0)
    cs_c = np.vstack([np.zeros((1, E)), np.cumsum(valid, axis=0)])
    cs_x = np.vstack([np.zeros((1, E)), np.cumsum(x, axis=0)])
    cs_y = np.vstack([np.zeros((1, E)), np.cumsum(y, axis=0)])
    cs_xy = np.vstack([np.zeros((1, E)), np.cumsum(x * y, axis=0)])

    cov = np.full((T, E), np.nan, dtype=np.float64)
    cnt = np.zeros((T, E), dtype=np.float64)

    c_w = cs_c[w:] - cs_c[:-w]
    safe_c = np.where(c_w > 0, c_w, 1.0)
    mx = (cs_x[w:] - cs_x[:-w]) / safe_c
    my = (cs_y[w:] - cs_y[:-w]) / safe_c
    mxy = (cs_xy[w:] - cs_xy[:-w]) / safe_c
    cov[w - 1 :] = np.where(c_w > 0, mxy - mx * my, np.nan)
    cnt[w - 1 :] = c_w
    return cov, cnt


def _rolling_corr_2d(a: np.ndarray, b: np.ndarray, w: int) -> np.ndarray:
    """Vectorized O(T*E) rolling Pearson correlation between 2D arrays a and b."""
    T, E = a.shape
    valid = np.isfinite(a) & np.isfinite(b)
    x = np.where(valid, a, 0.0)
    y = np.where(valid, b, 0.0)
    cs_c = np.vstack([np.zeros((1, E)), np.cumsum(valid, axis=0)])
    cs_x = np.vstack([np.zeros((1, E)), np.cumsum(x, axis=0)])
    cs_y = np.vstack([np.zeros((1, E)), np.cumsum(y, axis=0)])
    cs_x2 = np.vstack([np.zeros((1, E)), np.cumsum(x * x, axis=0)])
    cs_y2 = np.vstack([np.zeros((1, E)), np.cumsum(y * y, axis=0)])
    cs_xy = np.vstack([np.zeros((1, E)), np.cumsum(x * y, axis=0)])

    out = np.zeros((T, E), dtype=np.float64)
    c_w = cs_c[w:] - cs_c[:-w]
    safe_c = np.where(c_w > 0, c_w, 1.0)
    mx = (cs_x[w:] - cs_x[:-w]) / safe_c
    my = (cs_y[w:] - cs_y[:-w]) / safe_c
    vx = np.maximum(0.0, (cs_x2[w:] - cs_x2[:-w]) / safe_c - mx * mx)
    vy = np.maximum(0.0, (cs_y2[w:] - cs_y2[:-w]) / safe_c - my * my)
    cxy = (cs_xy[w:] - cs_xy[:-w]) / safe_c - mx * my
    denom = np.sqrt(vx * vy)
    ok = (c_w >= 5) & (denom > 1e-12)
    out[w - 1 :] = np.where(ok, np.clip(cxy / np.where(ok, denom, 1.0), -1.0, 1.0), 0.0)
    return out


def build_feature_table(npz_path: Path) -> dict:
    """Vectorized strictly point-in-time feature matrix and matured 20-session labels."""
    d = np.load(npz_path, allow_pickle=False)
    dates = d["dates"].tolist()
    entities = d["entities"].tolist()
    idx_close = d["idx_close"]
    high_raw = d["high_raw"]
    low_raw = d["low_raw"]
    close_raw = d["close_raw"]
    close_adj = d["close_adj"]
    trdval = d["trdval"]
    in_n50 = d["in_n50"]
    in_n100 = d["in_n100"]
    sector_id = d["sector_id"]
    disc_flag = d["discontinuity_flag"]

    T, E = close_adj.shape

    ret1 = np.full((T, E), np.nan, dtype=np.float64)
    ret1[1:] = close_adj[1:] / close_adj[:-1] - 1.0
    idx_ret1 = np.full(T, np.nan, dtype=np.float64)
    idx_ret1[1:] = idx_close[1:] / idx_close[:-1] - 1.0

    # Lagged returns
    def _lag_ret(arr, k):
        out = np.full_like(arr, np.nan, dtype=np.float64)
        out[k:] = arr[k:] / arr[:-k] - 1.0
        return out

    r1 = _lag_ret(close_adj, 1)
    r3 = _lag_ret(close_adj, 3)
    r5 = _lag_ret(close_adj, 5)
    r10 = _lag_ret(close_adj, 10)
    r20 = _lag_ret(close_adj, 20)
    r60 = _lag_ret(close_adj, 60)
    r120 = _lag_ret(close_adj, 120)

    ir1 = _lag_ret(idx_close, 1)
    ir3 = _lag_ret(idx_close, 3)
    ir5 = _lag_ret(idx_close, 5)
    ir10 = _lag_ret(idx_close, 10)
    ir20 = _lag_ret(idx_close, 20)
    ir60 = _lag_ret(idx_close, 60)
    ir120 = _lag_ret(idx_close, 120)

    rel1 = r1 - ir1[:, None]
    rel3 = r3 - ir3[:, None]
    rel5 = r5 - ir5[:, None]
    rel10 = r10 - ir10[:, None]
    rel20 = r20 - ir20[:, None]
    rel60 = r60 - ir60[:, None]
    rel120 = r120 - ir120[:, None]
    rel_accel = rel20 - rel60 / 3.0

    # Rolling volatility & downside risk
    _, vol10, cnt10 = _rolling_nanmean_std_count(ret1, 10)
    _, vol20, cnt20 = _rolling_nanmean_std_count(ret1, 20)
    _, vol60, _ = _rolling_nanmean_std_count(ret1, 60)
    vol_ratio = vol10 / np.maximum(vol60, 1e-6)

    neg_sq = np.where(np.isfinite(ret1) & (ret1 < 0.0), ret1 * ret1, np.nan)
    down_mean_sq, _, _ = _rolling_nanmean_std_count(neg_sq, 20)
    down_vol20 = np.where(np.isfinite(down_mean_sq), np.sqrt(np.maximum(0.0, down_mean_sq)), 0.0)

    _, idx_vol20_2d, _ = _rolling_nanmean_std_count(idx_ret1[:, None], 20)
    idx_vol20 = idx_vol20_2d[:, 0]
    _, idx_vol60_2d, _ = _rolling_nanmean_std_count(idx_ret1[:, None], 60)
    idx_var60 = idx_vol60_2d[:, 0] ** 2 + 1e-10
    cov60, cnt60_cov = _rolling_cov_with_1d(ret1, idx_ret1, 60)
    beta60 = cov60 / idx_var60[:, None]

    # Intraday close location, 20d hi/lo, 60d max drawdown
    hl = high_raw - low_raw
    close_loc = np.where((hl > 0) & np.isfinite(close_raw), (close_raw - low_raw) / np.where(hl > 0, hl, 1.0), 0.5)
    close_loc = np.clip(close_loc, 0.0, 1.0)
    cl5, _, _ = _rolling_nanmean_std_count(close_loc, 5)

    w20 = sliding_window_view(close_adj, 20, axis=0)  # (T-19, E, 20)
    hi20 = np.full((T, E), np.nan, dtype=np.float64)
    lo20 = np.full((T, E), np.nan, dtype=np.float64)
    hi20[19:] = np.nanmax(w20, axis=2)
    lo20[19:] = np.nanmin(w20, axis=2)
    dist_hi20 = close_adj / hi20 - 1.0
    dist_lo20 = close_adj / lo20 - 1.0

    # 60d max drawdown via chunked sliding window (keeps memory < 100 MB)
    dd60 = np.full((T, E), np.nan, dtype=np.float64)
    chunk = 512
    for s in range(59, T, chunk):
        e_end = min(T, s + chunk)
        win = sliding_window_view(close_adj[s - 59 : e_end], 60, axis=0)  # (len, E, 60)
        # Replace NaN with -inf for running peak, +inf for ratio
        win_f = np.where(np.isfinite(win), win, -1.0)
        pk = np.maximum.accumulate(win_f, axis=2)
        valid_dd = (pk > 0) & np.isfinite(win)
        dd = np.where(valid_dd, (pk - np.where(valid_dd, win, pk)) / np.where(valid_dd, pk, 1.0), 0.0)
        dd60[s:e_end] = np.max(dd, axis=2)

    # Liquidity & turnover
    tv_pos = np.where(np.isfinite(trdval) & (trdval > 0), trdval, np.nan)
    mean_tv5, _, _ = _rolling_nanmean_std_count(tv_pos, 5)
    mean_tv20, _, _ = _rolling_nanmean_std_count(tv_pos, 20)
    mean_tv60, _, _ = _rolling_nanmean_std_count(tv_pos, 60)
    mean_tv20_fill = np.where(np.isfinite(mean_tv20), mean_tv20, 1e7)
    mean_tv5_fill = np.where(np.isfinite(mean_tv5), mean_tv5, mean_tv20_fill)
    mean_tv60_fill = np.where(np.isfinite(mean_tv60), mean_tv60, mean_tv20_fill)
    log_tv20 = np.log1p(mean_tv20_fill)
    tv_shock = mean_tv5_fill / np.maximum(mean_tv60_fill, 1.0) - 1.0

    ami_daily = np.where(np.isfinite(ret1) & np.isfinite(tv_pos), np.abs(ret1) / (tv_pos / 1e7), np.nan)
    amihud20_raw, _, _ = _rolling_nanmean_std_count(ami_daily, 20)
    amihud20 = np.where(np.isfinite(amihud20_raw), amihud20_raw, 0.0)
    vol_ret_corr = _rolling_corr_2d(ret1, np.log1p(np.where(np.isfinite(tv_pos), tv_pos, np.nan)), 20)

    # Discontinuity prefix sum
    disc_csum = np.zeros((T + 1, E), dtype=np.int32)
    disc_csum[1:] = np.cumsum(disc_flag.astype(np.int32), axis=0)

    # Forward 20-session return & label
    fwd_ret = np.full((T, E), np.nan, dtype=np.float64)
    fwd_ret[:-HORIZON] = close_adj[HORIZON:] / close_adj[:-HORIZON] - 1.0
    idx_fwd = np.full(T, np.nan, dtype=np.float64)
    idx_fwd[:-HORIZON] = idx_close[HORIZON:] / idx_close[:-HORIZON] - 1.0

    # Audit masks over t in [WARMUP, T - HORIZON)
    sl = slice(WARMUP, T - HORIZON)
    act = in_n100[sl]
    has_orig_fwd = np.isfinite(close_adj[sl]) & (close_adj[sl] > 0) & np.isfinite(fwd_ret[sl])
    no_disc = (disc_csum[WARMUP + HORIZON + 1 : T + 1] - disc_csum[WARMUP + 1 : T - HORIZON + 1]) == 0
    has_lookback = (
        np.isfinite(r1[sl]) & np.isfinite(r3[sl]) & np.isfinite(r5[sl])
        & np.isfinite(r10[sl]) & np.isfinite(r20[sl]) & np.isfinite(r60[sl])
        & np.isfinite(r120[sl]) & (cnt10[sl] >= 6) & (cnt20[sl] >= 12) & (cnt60_cov[sl] >= 35)
    )

    excluded_missing_fwd = int(np.sum(act & ~has_orig_fwd))
    excluded_disc = int(np.sum(act & has_orig_fwd & ~no_disc))
    excluded_missing_lookback = int(np.sum(act & has_orig_fwd & no_disc & ~has_lookback))
    elig_mask = act & has_orig_fwd & no_disc & has_lookback

    rows_X = []
    rows_y = []
    rows_t = []
    rows_e = []
    rows_n50 = []
    rows_rel10 = []
    rows_rel20 = []
    rows_rel60 = []

    for idx_off in range(T - HORIZON - WARMUP):
        t = WARMUP + idx_off
        es = np.where(elig_mask[idx_off])[0]
        if len(es) < 10:
            continue

        n_d = len(es)
        r5_d = rel5[t, es]
        r20_d = rel20[t, es]
        r60_d = rel60[t, es]
        v20_d = vol20[t, es]
        ltv_d = log_tv20[t, es]
        ami_d = amihud20[t, es]
        sec_d = sector_id[t, es]

        cs_r5 = _rank_01(r5_d)
        cs_r20 = _rank_01(r20_d)
        cs_r60 = _rank_01(r60_d)
        cs_v20 = _rank_01(v20_d)
        cs_tv20 = _rank_01(ltv_d)
        cs_am20 = _rank_01(ami_d)

        mkt_r5, mkt_r20, mkt_r60 = float(np.mean(r5_d)), float(np.mean(r20_d)), float(np.mean(r60_d))
        sec_rel5 = r5_d - mkt_r5
        sec_rel20 = r20_d - mkt_r20
        sec_rel60 = r60_d - mkt_r60
        sec_mom20 = np.full(n_d, mkt_r20, dtype=np.float64)
        sec_rank20 = cs_r20.copy()

        for s_id in np.unique(sec_d):
            if s_id <= 0:
                continue
            peers = np.where(sec_d == s_id)[0]
            if len(peers) >= 2:
                sm5 = float(np.mean(r5_d[peers]))
                sm20 = float(np.mean(r20_d[peers]))
                sm60 = float(np.mean(r60_d[peers]))
                sec_rel5[peers] = r5_d[peers] - sm5
                sec_rel20[peers] = r20_d[peers] - sm20
                sec_rel60[peers] = r60_d[peers] - sm60
                sec_mom20[peers] = sm20
                sec_rank20[peers] = _rank_01(r20_d[peers])

        day_X = np.column_stack([
            rel10[t, es], r20_d, r60_d, rel120[t, es], rel_accel[t, es],
            np.full(n_d, ir20[t]), np.full(n_d, ir60[t]),
            rel1[t, es], rel3[t, es], r5_d, cl5[t, es], dist_hi20[t, es], dist_lo20[t, es], dd60[t, es],
            vol10[t, es], v20_d, vol60[t, es], vol_ratio[t, es], down_vol20[t, es],
            np.full(n_d, idx_vol20[t]), beta60[t, es],
            ltv_d, tv_shock[t, es], ami_d, vol_ret_corr[t, es],
            cs_r5, cs_r20, cs_r60, cs_v20, cs_tv20, cs_am20,
            sec_rel5, sec_rel20, sec_rel60, sec_mom20, sec_rank20,
        ])
        rows_X.append(day_X.astype(np.float32))
        rows_y.append((fwd_ret[t, es] > idx_fwd[t]).astype(np.int8))
        rows_t.append(np.full(n_d, t, dtype=np.int32))
        rows_e.append(es.astype(np.int32))
        rows_n50.append(in_n50[t, es])
        rows_rel10.append(rel10[t, es].astype(np.float32))
        rows_rel20.append(r20_d.astype(np.float32))
        rows_rel60.append(r60_d.astype(np.float32))

    return {
        "dates": dates,
        "entities": entities,
        "X": np.vstack(rows_X),
        "y": np.concatenate(rows_y),
        "t": np.concatenate(rows_t),
        "e": np.concatenate(rows_e),
        "in_n50": np.concatenate(rows_n50),
        "rel10": np.concatenate(rows_rel10),
        "rel20": np.concatenate(rows_rel20),
        "rel60": np.concatenate(rows_rel60),
        "audit_exclusions": {
            "excluded_discontinuity_in_horizon": excluded_disc,
            "excluded_missing_origin_or_fwd_price": excluded_missing_fwd,
            "excluded_missing_lookback_history": excluded_missing_lookback,
        },
    }


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def _fit_1d_shrunk_logistic(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    prior = float((np.sum(y) + 1.0) / (len(y) + 2.0))
    a = math.log(prior / (1.0 - prior))
    b = 0.0
    xc = np.clip(10.0 * x.astype(np.float64), -3.0, 3.0)
    yf = y.astype(np.float64)
    for _ in range(80):
        err = _sigmoid(a + b * xc) - yf
        a -= 0.4 * float(np.mean(err))
        b -= 0.4 * (float(np.mean(err * xc)) + 0.05 * b)
    return prior, a, b


def date_weighted_metrics(probs: np.ndarray, y: np.ndarray, t_arr: np.ndarray) -> dict:
    """Compute equal-forecast-date-weighted accuracy, balanced accuracy, and Brier score."""
    uniq_t = np.unique(t_arr)
    n_dates = len(uniq_t)
    if n_dates == 0:
        return {"rows": 0, "unique_dates": 0, "accuracy": 0.0, "balanced_accuracy": 0.0, "brier": 0.25}

    preds = (probs >= 0.5).astype(np.int8)
    w = np.empty(len(y), dtype=np.float64)
    date_accs = []
    date_briers = []
    for ut in uniq_t:
        m = t_arr == ut
        cnt = int(np.sum(m))
        w[m] = 1.0 / (n_dates * cnt)
        date_accs.append(float(np.mean(preds[m] == y[m])))
        date_briers.append(float(np.mean((probs[m] - y[m]) ** 2)))

    pos = y == 1
    neg = y == 0
    w_pos = float(np.sum(w[pos]))
    w_neg = float(np.sum(w[neg]))
    tpr = float(np.sum(w[pos] * (preds[pos] == 1)) / w_pos) if w_pos > 0 else 0.0
    tnr = float(np.sum(w[neg] * (preds[neg] == 0)) / w_neg) if w_neg > 0 else 0.0
    bal_acc = 0.5 * (tpr + tnr)

    return {
        "rows": int(len(y)),
        "unique_dates": int(n_dates),
        "accuracy": round(float(np.mean(date_accs)), 6),
        "balanced_accuracy": round(bal_acc, 6),
        "brier": round(float(np.mean(date_briers)), 6),
        "observed_pos_rate": round(float(np.sum(w * y)), 6),
    }


def selective_metrics(probs: np.ndarray, y: np.ndarray, t_arr: np.ndarray, tau: float) -> dict:
    """Report selective abstention accuracy and coverage separately (never conflated with 100%)."""
    active = np.abs(probs - 0.5) >= tau
    cov = float(np.mean(active))
    if not np.any(active):
        return {"tau": tau, "coverage": 0.0, "active_rows": 0, "active_dates": 0, "selective_accuracy": None, "selective_balanced_accuracy": None}
    m = date_weighted_metrics(probs[active], y[active], t_arr[active])
    return {
        "tau": tau,
        "coverage": round(cov, 6),
        "active_rows": m["rows"],
        "active_dates": m["unique_dates"],
        "selective_accuracy": m["accuracy"],
        "selective_balanced_accuracy": m["balanced_accuracy"],
        "selective_brier": m["brier"],
    }


def paired_block_bootstrap(
    probs_cand: np.ndarray,
    probs_base: np.ndarray,
    y: np.ndarray,
    t_arr: np.ndarray,
    n_boot: int = 10000,
    seed: int = 20261210,
    block_size: int = 1,
) -> dict:
    """95% paired date-cluster block-bootstrap CIs keeping all stocks on each date together."""
    uniq_t = np.unique(t_arr)
    D = len(uniq_t)
    pred_c = (probs_cand >= 0.5).astype(np.int8)
    pred_b = (probs_base >= 0.5).astype(np.int8)

    d_acc_diff = np.empty(D, dtype=np.float64)
    d_brier_diff = np.empty(D, dtype=np.float64)
    d_pos_w = np.empty(D, dtype=np.float64)
    d_neg_w = np.empty(D, dtype=np.float64)
    d_tp_c = np.empty(D, dtype=np.float64)
    d_tn_c = np.empty(D, dtype=np.float64)
    d_tp_b = np.empty(D, dtype=np.float64)
    d_tn_b = np.empty(D, dtype=np.float64)

    for i, ut in enumerate(uniq_t):
        m = t_arr == ut
        ym = y[m]
        pc = pred_c[m]
        pb = pred_b[m]
        d_acc_diff[i] = float(np.mean(pc == ym) - np.mean(pb == ym))
        d_brier_diff[i] = float(np.mean((probs_cand[m] - ym) ** 2) - np.mean((probs_base[m] - ym) ** 2))
        n_m = float(len(ym))
        pos = ym == 1
        neg = ym == 0
        d_pos_w[i] = float(np.sum(pos)) / n_m
        d_neg_w[i] = float(np.sum(neg)) / n_m
        d_tp_c[i] = float(np.sum(pc[pos] == 1)) / n_m
        d_tn_c[i] = float(np.sum(pc[neg] == 0)) / n_m
        d_tp_b[i] = float(np.sum(pb[pos] == 1)) / n_m
        d_tn_b[i] = float(np.sum(pb[neg] == 0)) / n_m

    rng = np.random.default_rng(seed)
    if block_size <= 1:
        idx = rng.integers(0, D, size=(n_boot, D))
    else:
        n_blocks = math.ceil(D / block_size)
        starts = rng.integers(0, max(1, D - block_size + 1), size=(n_boot, n_blocks))
        offsets = np.arange(block_size)
        idx = (starts[:, :, None] + offsets[None, None, :]).reshape(n_boot, -1)[:, :D]

    acc_diffs = np.mean(d_acc_diff[idx], axis=1)
    brier_diffs = np.mean(d_brier_diff[idx], axis=1)

    pos_sum = np.sum(d_pos_w[idx], axis=1)
    neg_sum = np.sum(d_neg_w[idx], axis=1)
    bal_c = 0.5 * (np.sum(d_tp_c[idx], axis=1) / np.maximum(pos_sum, 1e-12) + np.sum(d_tn_c[idx], axis=1) / np.maximum(neg_sum, 1e-12))
    bal_b = 0.5 * (np.sum(d_tp_b[idx], axis=1) / np.maximum(pos_sum, 1e-12) + np.sum(d_tn_b[idx], axis=1) / np.maximum(neg_sum, 1e-12))
    bal_diffs = bal_c - bal_b

    return {
        "block_size_dates": block_size,
        "n_dates": int(D),
        "delta_accuracy": {
            "point": round(float(np.mean(d_acc_diff)), 6),
            "ci95_low": round(float(np.percentile(acc_diffs, 2.5)), 6),
            "ci95_high": round(float(np.percentile(acc_diffs, 97.5)), 6),
        },
        "delta_balanced_accuracy": {
            "point": round(float(
                0.5 * (np.sum(d_tp_c) / max(np.sum(d_pos_w), 1e-12) + np.sum(d_tn_c) / max(np.sum(d_neg_w), 1e-12))
                - 0.5 * (np.sum(d_tp_b) / max(np.sum(d_pos_w), 1e-12) + np.sum(d_tn_b) / max(np.sum(d_neg_w), 1e-12))
            ), 6),
            "ci95_low": round(float(np.percentile(bal_diffs, 2.5)), 6),
            "ci95_high": round(float(np.percentile(bal_diffs, 97.5)), 6),
        },
        "delta_brier": {
            "point": round(float(np.mean(d_brier_diff)), 6),
            "ci95_low": round(float(np.percentile(brier_diffs, 2.5)), 6),
            "ci95_high": round(float(np.percentile(brier_diffs, 97.5)), 6),
        },
    }


def _cols_for_groups(groups: tuple[str, ...]) -> list[int]:
    return [FEATURE_IDX[fn] for g in groups for fn in FEATURE_GROUPS[g]]


def _train_mask_for_origin(
    t_arr: np.ndarray,
    in_n50: np.ndarray,
    origin_t: int,
    window_years: int,
    train_universe: str,
) -> np.ndarray:
    """Strictly matured labels inside trailing window [origin - window_sessions, origin - EMBARGO]."""
    cutoff = origin_t - EMBARGO
    start_t = origin_t - window_years * SESSIONS_PER_YEAR
    m = (t_arr >= start_t) & (t_arr <= cutoff)
    if train_universe == "nifty50":
        m = m & in_n50
    return m


def _prep_fold(X_tr: np.ndarray, y_tr: np.ndarray, X_ev: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """Fit 1%-99% winsorization & StandardScaler strictly on training fold."""
    prior = float((np.sum(y_tr) + 1.0) / (len(y_tr) + 2.0))
    lo = np.percentile(X_tr, 1.0, axis=0)
    hi = np.percentile(X_tr, 99.0, axis=0)
    Xt_c = np.clip(X_tr, lo, hi)
    Xe_c = np.clip(X_ev, lo, hi)
    scaler = StandardScaler()
    Xt_s = scaler.fit_transform(Xt_c)
    Xe_s = scaler.transform(Xe_c)
    return Xt_c, Xe_c, Xt_s, Xe_s, prior


def _fit_logreg_prepped(Xt_s: np.ndarray, y_tr: np.ndarray, Xe_s: np.ndarray, prior: float, c_val: float) -> np.ndarray:
    clf = LogisticRegression(C=c_val, solver="lbfgs", tol=1e-3, max_iter=200)
    clf.fit(Xt_s, y_tr)
    return 0.5 * prior + 0.5 * clf.predict_proba(Xe_s)[:, 1]


def _fit_gbt_prepped(Xt_c: np.ndarray, y_tr: np.ndarray, Xe_c: np.ndarray, prior: float, cfg: dict) -> np.ndarray:
    clf = HistGradientBoostingClassifier(
        max_depth=int(cfg["max_depth"]),
        min_samples_leaf=int(cfg["min_samples_leaf"]),
        l2_regularization=float(cfg["l2_regularization"]),
        max_iter=int(cfg["max_iter"]),
        learning_rate=float(cfg["learning_rate"]),
        random_state=42,
    )
    clf.fit(Xt_c, y_tr)
    return 0.5 * prior + 0.5 * clf.predict_proba(Xe_c)[:, 1]


def run_learning_curve(ds: dict, proto: dict) -> dict:
    """Step 3: Compare 4y, 8y, 12y windows and Nifty 50 vs Nifty 100 training on identical inner-val Nifty 50 rows."""
    t_arr, y_arr, X_arr, in_n50, dates = ds["t"], ds["y"], ds["X"], ds["in_n50"], ds["dates"]
    all_t = np.unique(t_arr)
    first_t = int(all_t[0])
    non_overlap_t = [int(t) for t in range(first_t, int(all_t[-1]) + 1, HORIZON) if np.any((t_arr == t) & in_n50)]
    cols = _cols_for_groups(("G1_mom", "G2_rev", "G3_vol", "G4_liq", "G5_rank"))

    def _eval_grid(val_origins: list[int], windows: tuple[int, ...]) -> list[dict]:
        results = []
        for win_y in windows:
            for univ in ("nifty50", "nifty100"):
                ps, ys, ts = [], [], []
                train_rows_list = []
                for ot in val_origins:
                    tr_m = _train_mask_for_origin(t_arr, in_n50, ot, win_y, univ)
                    ev_m = (t_arr == ot) & in_n50
                    if np.sum(tr_m) < 200 or np.sum(ev_m) == 0:
                        continue
                    train_rows_list.append(int(np.sum(tr_m)))
                    _, _, Xt_s, Xe_s, prior = _prep_fold(X_arr[tr_m][:, cols], y_arr[tr_m], X_arr[ev_m][:, cols])
                    p = _fit_logreg_prepped(Xt_s, y_arr[tr_m], Xe_s, prior, 0.05)
                    ps.extend(p.tolist())
                    ys.extend(y_arr[ev_m].tolist())
                    ts.extend(t_arr[ev_m].tolist())
                m = date_weighted_metrics(np.asarray(ps), np.asarray(ys), np.asarray(ts))
                results.append({
                    "window_years": win_y,
                    "train_universe": univ,
                    "mean_train_rows_per_origin": int(round(float(np.mean(train_rows_list)))) if train_rows_list else 0,
                    "labeled_eval_rows": m["rows"],
                    "unique_forecast_dates": m["unique_dates"],
                    "non_overlapping_forecast_dates": m["unique_dates"],
                    "accuracy": m["accuracy"],
                    "balanced_accuracy": m["balanced_accuracy"],
                    "brier": m["brier"],
                })
        return results

    pre_outer_val = [t for t in non_overlap_t if "2015-03-01" <= dates[t] <= "2019-05-31"]
    val_4_8 = [t for t in non_overlap_t if "2019-03-01" <= dates[t] <= "2025-05-31"]
    val_4_8_12 = [t for t in non_overlap_t if "2023-03-01" <= dates[t] <= "2025-05-31"]

    curve_pre_outer = _eval_grid(pre_outer_val, (4,))
    curve_4_8 = _eval_grid(val_4_8, (4, 8))
    curve_4_8_12 = _eval_grid(val_4_8_12, (4, 8, 12))

    brier_tol = proto["sample_size_selection_rule"]["brier_tolerance"]
    acc_tol = proto["sample_size_selection_rule"]["accuracy_tolerance"]
    best_brier = min(r["brier"] for r in curve_4_8_12)
    best_acc = max(r["accuracy"] for r in curve_4_8_12)
    eligible = [
        r for r in curve_4_8_12
        if r["brier"] <= best_brier + brier_tol and r["accuracy"] >= best_acc - acc_tol
    ]
    if not eligible:
        eligible = [min(curve_4_8_12, key=lambda r: r["brier"])]
    selected = min(eligible, key=lambda r: (r["window_years"], 0 if r["train_universe"] == "nifty50" else 1))

    return {
        "pre_outer_4y_breadth_check": {
            "date_range": [dates[pre_outer_val[0]], dates[pre_outer_val[-1]]],
            "rows": curve_pre_outer,
        },
        "window_4y_vs_8y_same_dates": {
            "date_range": [dates[val_4_8[0]], dates[val_4_8[-1]]],
            "rows": curve_4_8,
        },
        "window_4y_8y_12y_same_dates": {
            "date_range": [dates[val_4_8_12[0]], dates[val_4_8_12[-1]]],
            "rows": curve_4_8_12,
        },
        "selected_setup": {
            "window_years": selected["window_years"],
            "train_universe": selected["train_universe"],
            "rule": proto["sample_size_selection_rule"]["description"],
        },
    }


def _run_baselines_on_origins(
    ds: dict,
    origins: list[int],
    window_years: int,
    train_universe: str,
) -> dict[str, np.ndarray]:
    """Run all simple baselines on identical Nifty 50 evaluation rows."""
    t_arr, y_arr, in_n50 = ds["t"], ds["y"], ds["in_n50"]
    rel10, rel20, rel60 = ds["rel10"], ds["rel20"], ds["rel60"]

    out = {
        "current_strata_coin_flip": [],
        "current_strata_market_1d": [],
        "rolling_majority": [],
        "rel_mom_20": [],
        "rel_mom_60": [],
    }
    for ot in origins:
        tr_m = _train_mask_for_origin(t_arr, in_n50, ot, window_years, train_universe)
        ev_m = (t_arr == ot) & in_n50
        n_ev = int(np.sum(ev_m))
        if n_ev == 0:
            continue
        prior10, a10, b10 = _fit_1d_shrunk_logistic(rel10[tr_m], y_arr[tr_m])
        _, a20, b20 = _fit_1d_shrunk_logistic(rel20[tr_m], y_arr[tr_m])
        _, a60, b60 = _fit_1d_shrunk_logistic(rel60[tr_m], y_arr[tr_m])

        p10 = 0.5 * (prior10 + _sigmoid(a10 + b10 * np.clip(10.0 * rel10[ev_m], -3.0, 3.0)))
        p20 = 0.5 * (prior10 + _sigmoid(a20 + b20 * np.clip(10.0 * rel20[ev_m], -3.0, 3.0)))
        p60 = 0.5 * (prior10 + _sigmoid(a60 + b60 * np.clip(10.0 * rel60[ev_m], -3.0, 3.0)))

        out["current_strata_coin_flip"].extend([0.5] * n_ev)
        out["current_strata_market_1d"].extend(p10.tolist())
        out["rolling_majority"].extend([prior10] * n_ev)
        out["rel_mom_20"].extend(p20.tolist())
        out["rel_mom_60"].extend(p60.tolist())

    return {k: np.asarray(v, dtype=np.float64) for k, v in out.items()}


def run_inner_selection(ds: dict, proto: dict, window_years: int, train_universe: str) -> dict:
    """Step 4: Tune feature groups and model families strictly on pre-outer inner validation dates."""
    t_arr, y_arr, X_arr, in_n50, dates = ds["t"], ds["y"], ds["X"], ds["in_n50"], ds["dates"]
    all_t = np.unique(t_arr)
    first_t = int(all_t[0])
    non_overlap_t = [int(t) for t in range(first_t, int(all_t[-1]) + 1, HORIZON) if np.any((t_arr == t) & in_n50)]

    inner_origins = [t for t in non_overlap_t if "2015-03-01" <= dates[t] <= "2019-05-31"]
    ev_mask_all = np.isin(t_arr, inner_origins) & in_n50
    y_ev = y_arr[ev_mask_all]
    t_ev = t_arr[ev_mask_all]

    base_probs = _run_baselines_on_origins(ds, inner_origins, window_years, train_universe)
    base_metrics = {k: date_weighted_metrics(p, y_ev, t_ev) for k, p in base_probs.items()}
    best_simple_brier = min(base_metrics[k]["brier"] for k in ("rolling_majority", "rel_mom_20", "rel_mom_60"))

    # Build candidate specs first, then loop outer over origins so preprocessing runs ONCE per origin!
    specs: list[dict] = []
    for grp_label, grp_tuple in FEATURE_ABLATION_GRID:
        cols = _cols_for_groups(grp_tuple)
        for c_val in LOGREG_C_GRID:
            specs.append({
                "model_family": "logreg_l2",
                "feature_set": grp_label,
                "feature_groups": list(grp_tuple),
                "cols": cols,
                "params": {"C": c_val},
            })
        if grp_label in ("G1..G3_mom_rev_vol", "G1..G5_plus_rank", "G1..G6_all_plus_sec", "G2+G3+G5_rev_vol_rank"):
            for cfg in GBT_CONFIGS:
                specs.append({
                    "model_family": "shallow_gbt",
                    "feature_set": grp_label,
                    "feature_groups": list(grp_tuple),
                    "cols": cols,
                    "params": dict(cfg),
                })

    preds_by_spec: list[list[float]] = [[] for _ in specs]
    for i_ot, ot in enumerate(inner_origins, 1):
        tr_m = _train_mask_for_origin(t_arr, in_n50, ot, window_years, train_universe)
        ev_m = (t_arr == ot) & in_n50
        y_tr = y_arr[tr_m]
        Xt_c, Xe_c, Xt_s, Xe_s, prior = _prep_fold(X_arr[tr_m], y_tr, X_arr[ev_m])
        for i_s, sp in enumerate(specs):
            cols = sp["cols"]
            if sp["model_family"] == "logreg_l2":
                p = _fit_logreg_prepped(Xt_s[:, cols], y_tr, Xe_s[:, cols], prior, sp["params"]["C"])
            else:
                p = _fit_gbt_prepped(Xt_c[:, cols], y_tr, Xe_c[:, cols], prior, sp["params"])
            preds_by_spec[i_s].extend(p.tolist())
        if i_ot % 5 == 0 or i_ot == len(inner_origins):
            print(f"  [inner_selection] origin {i_ot}/{len(inner_origins)} ({dates[ot]})", flush=True)

    candidates_log = []
    for i_s, sp in enumerate(specs):
        m = date_weighted_metrics(np.asarray(preds_by_spec[i_s]), y_ev, t_ev)
        candidates_log.append({
            "model_family": sp["model_family"],
            "feature_set": sp["feature_set"],
            "feature_groups": sp["feature_groups"],
            "params": sp["params"],
            **m,
        })

    brier_cap = min(proto["candidate_selection_rule"]["max_brier"], best_simple_brier)
    min_bal = proto["candidate_selection_rule"]["min_balanced_accuracy"]
    passing = [
        c for c in candidates_log
        if c["brier"] <= brier_cap and c["balanced_accuracy"] >= min_bal
    ]
    if passing:
        winner = max(passing, key=lambda c: (c["accuracy"], -c["brier"]))
        selection_note = "Selected highest inner-val accuracy meeting Brier and balanced-accuracy constraints."
    else:
        winner = min(candidates_log, key=lambda c: c["brier"])
        selection_note = "No candidate met strict inner-val Brier+BalAcc constraint; selected lowest inner-val Brier for outer audit."

    return {
        "inner_val_date_range": [dates[inner_origins[0]], dates[inner_origins[-1]]],
        "inner_val_non_overlapping_dates": len(inner_origins),
        "inner_val_rows": int(len(y_ev)),
        "baselines": base_metrics,
        "candidates_tested": len(candidates_log),
        "top_10_candidates": sorted(candidates_log, key=lambda c: (c["brier"], -c["accuracy"]))[:10],
        "selected_candidate": winner,
        "selection_note": selection_note,
    }


def run_outer_evaluation(
    ds: dict,
    proto: dict,
    window_years: int,
    train_universe: str,
    selected_candidate: dict,
) -> dict:
    """Step 5: Open untouched 6-year outer walk-forward evaluation ONCE and compute bootstrap CIs."""
    t_arr, y_arr, X_arr, in_n50, dates = ds["t"], ds["y"], ds["X"], ds["in_n50"], ds["dates"]
    all_t = np.unique(t_arr)
    first_t = int(all_t[0])

    non_overlap_t = [int(t) for t in range(first_t, int(all_t[-1]) + 1, HORIZON) if np.any((t_arr == t) & in_n50)]
    outer_origins = [t for t in non_overlap_t if "2019-07-01" <= dates[t] <= "2025-06-30"]

    ev_mask_all = np.isin(t_arr, outer_origins) & in_n50
    y_ev = y_arr[ev_mask_all]
    t_ev = t_arr[ev_mask_all]

    base_probs = _run_baselines_on_origins(ds, outer_origins, window_years, train_universe)

    cols = _cols_for_groups(tuple(selected_candidate["feature_groups"]))
    cand_ps = []
    for ot in outer_origins:
        tr_m = _train_mask_for_origin(t_arr, in_n50, ot, window_years, train_universe)
        ev_m = (t_arr == ot) & in_n50
        y_tr = y_arr[tr_m]
        Xt_c, Xe_c, Xt_s, Xe_s, prior = _prep_fold(X_arr[tr_m][:, cols], y_tr, X_arr[ev_m][:, cols])
        if selected_candidate["model_family"] == "logreg_l2":
            p = _fit_logreg_prepped(Xt_s, y_tr, Xe_s, prior, selected_candidate["params"]["C"])
        else:
            p = _fit_gbt_prepped(Xt_c, y_tr, Xe_c, prior, selected_candidate["params"])
        cand_ps.extend(p.tolist())
    cand_probs = np.asarray(cand_ps, dtype=np.float64)

    all_models = {**base_probs, "selected_candidate": cand_probs}
    overall_metrics = {k: date_weighted_metrics(p, y_ev, t_ev) for k, p in all_models.items()}

    simple_keys = ("current_strata_coin_flip", "current_strata_market_1d", "rolling_majority", "rel_mom_20", "rel_mom_60")
    strongest_simple = max(simple_keys, key=lambda k: overall_metrics[k]["accuracy"])

    gates = proto["outer_promotion_gates"]
    boot_b1 = paired_block_bootstrap(
        cand_probs, all_models[strongest_simple], y_ev, t_ev,
        n_boot=gates["bootstrap_replicates"], seed=gates["bootstrap_seed"], block_size=1,
    )
    boot_b3 = paired_block_bootstrap(
        cand_probs, all_models[strongest_simple], y_ev, t_ev,
        n_boot=gates["bootstrap_replicates"], seed=gates["bootstrap_seed"], block_size=3,
    )
    boot_vs_coin = paired_block_bootstrap(
        cand_probs, all_models["current_strata_coin_flip"], y_ev, t_ev,
        n_boot=gates["bootstrap_replicates"], seed=gates["bootstrap_seed"], block_size=1,
    )

    per_period = []
    pos_periods = 0
    period_gains = []
    for lbl, p_start, p_end in OUTER_PERIODS:
        p_origins = [t for t in outer_origins if p_start <= dates[t] <= p_end]
        pm = np.isin(t_ev, p_origins)
        m_cand = date_weighted_metrics(cand_probs[pm], y_ev[pm], t_ev[pm])
        m_base = date_weighted_metrics(all_models[strongest_simple][pm], y_ev[pm], t_ev[pm])
        m_coin = date_weighted_metrics(all_models["current_strata_coin_flip"][pm], y_ev[pm], t_ev[pm])
        gain = round(m_cand["accuracy"] - m_base["accuracy"], 6)
        if gain > 0:
            pos_periods += 1
        period_gains.append((lbl, gain, p_origins))
        per_period.append({
            "period": lbl,
            "start": p_start,
            "end": p_end,
            "labeled_rows": m_cand["rows"],
            "unique_forecast_dates": m_cand["unique_dates"],
            "non_overlapping_forecast_dates": m_cand["unique_dates"],
            "candidate_accuracy": m_cand["accuracy"],
            "strongest_simple_accuracy": m_base["accuracy"],
            "coin_flip_accuracy": m_coin["accuracy"],
            "delta_accuracy_vs_strongest_simple": gain,
            "candidate_brier": m_cand["brier"],
            "strongest_simple_brier": m_base["brier"],
            "candidate_bal_acc": m_cand["balanced_accuracy"],
        })

    best_period_lbl = max(period_gains, key=lambda x: x[1])[0]
    keep_origins = [t for lbl, _, p_origs in period_gains if lbl != best_period_lbl for t in p_origs]
    km = np.isin(t_ev, keep_origins)
    lbpo_cand = date_weighted_metrics(cand_probs[km], y_ev[km], t_ev[km])
    lbpo_base = date_weighted_metrics(all_models[strongest_simple][km], y_ev[km], t_ev[km])
    lbpo_gain = round(lbpo_cand["accuracy"] - lbpo_base["accuracy"], 6)

    abstention_table = [
        selective_metrics(cand_probs, y_ev, t_ev, tau) for tau in (0.02, 0.04, 0.06)
    ]

    # Weekly overlapping robustness check (step = 5 sessions)
    weekly_origins = [
        int(t) for t in range(first_t, int(all_t[-1]) + 1, 5)
        if "2019-07-01" <= dates[t] <= "2025-06-30" and np.any((t_arr == t) & in_n50)
    ]
    w_mask = np.isin(t_arr, weekly_origins) & in_n50
    y_w = y_arr[w_mask]
    t_w = t_arr[w_mask]
    w_base = _run_baselines_on_origins(ds, weekly_origins, window_years, train_universe)
    w_cand_ps = []
    for ot in weekly_origins:
        tr_m = _train_mask_for_origin(t_arr, in_n50, ot, window_years, train_universe)
        ev_m = (t_arr == ot) & in_n50
        y_tr = y_arr[tr_m]
        Xt_c, Xe_c, Xt_s, Xe_s, prior = _prep_fold(X_arr[tr_m][:, cols], y_tr, X_arr[ev_m][:, cols])
        if selected_candidate["model_family"] == "logreg_l2":
            p = _fit_logreg_prepped(Xt_s, y_tr, Xe_s, prior, selected_candidate["params"]["C"])
        else:
            p = _fit_gbt_prepped(Xt_c, y_tr, Xe_c, prior, selected_candidate["params"])
        w_cand_ps.extend(p.tolist())
    w_cand = np.asarray(w_cand_ps, dtype=np.float64)
    weekly_robustness = {
        "labeled_rows": int(len(y_w)),
        "unique_forecast_dates": len(weekly_origins),
        "non_overlapping_forecast_dates_approx": len(outer_origins),
        "metrics": {
            "selected_candidate": date_weighted_metrics(w_cand, y_w, t_w),
            strongest_simple: date_weighted_metrics(w_base[strongest_simple], y_w, t_w),
            "current_strata_coin_flip": date_weighted_metrics(w_base["current_strata_coin_flip"], y_w, t_w),
        },
        "block_bootstrap_b4_weekly": paired_block_bootstrap(
            w_cand, w_base[strongest_simple], y_w, t_w,
            n_boot=5000, seed=gates["bootstrap_seed"], block_size=4,
        ),
    }

    delta_acc = overall_metrics["selected_candidate"]["accuracy"] - overall_metrics[strongest_simple]["accuracy"]
    delta_bal = overall_metrics["selected_candidate"]["balanced_accuracy"] - overall_metrics[strongest_simple]["balanced_accuracy"]
    delta_brier = overall_metrics["selected_candidate"]["brier"] - overall_metrics[strongest_simple]["brier"]

    gate_checks = {
        "gate_1_practical_target_3pp": delta_acc >= (gates["practical_accuracy_target_pp"] / 100.0),
        "gate_2_ci95_excludes_zero": boot_b1["delta_accuracy"]["ci95_low"] > 0.0,
        "gate_3_multi_period_stability": (
            pos_periods >= gates["min_positive_periods"]
            and lbpo_gain >= (gates["leave_best_period_out_min_gain_pp"] / 100.0)
        ),
        "gate_4_no_bal_acc_or_brier_regression": (
            delta_bal >= -(gates["max_bal_acc_regression_pp"] / 100.0)
            and overall_metrics["selected_candidate"]["balanced_accuracy"] >= gates["min_outer_bal_acc"]
            and delta_brier <= gates["max_brier_regression"]
            and overall_metrics["selected_candidate"]["brier"] <= gates["max_outer_brier"]
        ),
    }
    verdict = "PROMOTE" if all(gate_checks.values()) else "KEEP"

    return {
        "outer_date_range": [dates[outer_origins[0]], dates[outer_origins[-1]]],
        "labeled_rows": int(len(y_ev)),
        "unique_forecast_dates": len(outer_origins),
        "non_overlapping_forecast_dates": len(outer_origins),
        "strongest_simple_baseline": strongest_simple,
        "overall_metrics": overall_metrics,
        "paired_bootstrap_vs_strongest_simple_b1": boot_b1,
        "paired_bootstrap_vs_strongest_simple_b3": boot_b3,
        "paired_bootstrap_vs_coin_flip_b1": boot_vs_coin,
        "per_period": per_period,
        "leave_best_period_out": {
            "excluded_period": best_period_lbl,
            "remaining_delta_accuracy": lbpo_gain,
        },
        "selective_abstention_separate": abstention_table,
        "weekly_overlapping_robustness": weekly_robustness,
        "gate_checks": gate_checks,
        "verdict": verdict,
    }


def benchmark_runtime(npz_path: Path) -> dict:
    """Representative timing benchmark (feature build + 12 folds of LogReg + GBT)."""
    t0 = time.perf_counter()
    ds = build_feature_table(npz_path)
    t_feat = time.perf_counter() - t0

    t_arr, y_arr, X_arr, in_n50, dates = ds["t"], ds["y"], ds["X"], ds["in_n50"], ds["dates"]
    all_t = np.unique(t_arr)
    first_t = int(all_t[0])
    non_overlap_t = [int(t) for t in range(first_t, int(all_t[-1]) + 1, HORIZON) if np.any((t_arr == t) & in_n50)]
    sample_origins = [t for t in non_overlap_t if "2016-01-01" <= dates[t] <= "2017-01-01"][:12]
    cols = _cols_for_groups(("G1_mom", "G2_rev", "G3_vol", "G4_liq", "G5_rank"))

    t1 = time.perf_counter()
    for ot in sample_origins:
        tr_m = _train_mask_for_origin(t_arr, in_n50, ot, 4, "nifty100")
        ev_m = (t_arr == ot) & in_n50
        y_tr = y_arr[tr_m]
        Xt_c, Xe_c, Xt_s, Xe_s, prior = _prep_fold(X_arr[tr_m][:, cols], y_tr, X_arr[ev_m][:, cols])
        _fit_logreg_prepped(Xt_s, y_tr, Xe_s, prior, 0.05)
        _fit_gbt_prepped(Xt_c, y_tr, Xe_c, prior, GBT_CONFIGS[0])
    t_fit = time.perf_counter() - t1

    return {
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "feature_build_seconds": round(t_feat, 3),
        "representative_12fold_fit_seconds": round(t_fit, 3),
        "total_seconds": round(t_feat + t_fit, 3),
    }


def verify_existing_benchmark(out_dir: Path) -> dict:
    """Reproduce EVALUATION.md benchmark using benchmark_colab.py."""
    import benchmark_colab

    base_payload = json.loads(Path("data/nse-prices-baseline4.json").read_text())
    exp_payload = json.loads(Path("data/nse-prices-expanded12.json").read_text())
    b_dates, b_sym, b_idx = benchmark_colab.align_panel(base_payload)
    e_dates, e_sym, e_idx = benchmark_colab.align_panel(exp_payload)
    base_rep = benchmark_colab.evaluate_panel(benchmark_colab.build_dataset(b_dates, b_sym, b_idx))
    exp_rep = benchmark_colab.evaluate_panel(
        benchmark_colab.build_dataset(e_dates, e_sym, e_idx),
        subset_symbols=benchmark_colab.BASELINE_SYMBOLS,
    )
    summary = {
        "expanded12_holdout_rows": exp_rep["holdout"]["all_symbols"]["coin_flip"]["rows"],
        "expanded12_holdout_origins": exp_rep["holdout_origins"],
        "expanded12_holdout_dates": [exp_rep["holdout_from"], exp_rep["holdout_through_label_date"]],
        "expanded12_holdout": exp_rep["holdout"]["all_symbols"],
        "baseline4_holdout": base_rep["holdout"]["all_symbols"],
    }
    (out_dir / "repro_evaluation_md.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Strata PIT Nifty 100 walk-forward study")
    parser.add_argument("--npz", default="data/pit_nse/pit_nifty100_dataset.npz")
    parser.add_argument("--out-dir", default="exports/pit_study")
    parser.add_argument("--skip-repro", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--verify-repro", action="store_true")
    parser.add_argument("--benchmark-runtime", action="store_true")
    parser.add_argument("--live-quote", default="", help="Fetch current live NSE quote for symbol")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()

    if args.live_quote:
        from market import fetch_live_market_quote
        print(json.dumps(fetch_live_market_quote(args.live_quote), indent=2))
        return

    if args.benchmark_runtime:
        print(json.dumps(benchmark_runtime(Path(args.npz)), indent=2))
        return

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    if args.verify_repro:
        rep = verify_existing_benchmark(out_dir)
        e = rep["expanded12_holdout"]
        print(f"Reproduced EVALUATION.md expanded12 (n={rep['expanded12_holdout_rows']}, origins={rep['expanded12_holdout_origins']}):")
        for m in ("coin_flip", "base_rate", "momentum_10", "momentum_60", "logreg_l2", "boosted_tree"):
            print(f"  {m:14s}: acc={e[m]['accuracy']:.4f} bal={e[m]['balanced_accuracy']:.4f} brier={e[m]['brier']:.6f}")
        return

    repro = None
    if not args.skip_repro and Path("data/nse-prices-expanded12.json").exists():
        repro = verify_existing_benchmark(out_dir)

    proto = build_predeclared_protocol()
    (out_dir / "predeclared_protocol.json").write_text(json.dumps(proto, indent=2) + "\n")
    print(f"[protocol] frozen sha256={proto['protocol_sha256'][:16]}...", flush=True)

    t_f0 = time.perf_counter()
    ds = build_feature_table(Path(args.npz))
    print(
        f"[features] rows={len(ds['y'])} n50_rows={int(np.sum(ds['in_n50']))} "
        f"built in {time.perf_counter() - t_f0:.2f}s",
        flush=True,
    )

    lc_path = out_dir / "learning_curve.json"
    if args.resume and lc_path.exists():
        lc = json.loads(lc_path.read_text())
        sel_win = lc["selected_setup"]["window_years"]
        sel_univ = lc["selected_setup"]["train_universe"]
        print(f"[learning_curve] resumed selected={sel_win}y / {sel_univ}", flush=True)
    else:
        t_lc = time.perf_counter()
        lc = run_learning_curve(ds, proto)
        lc_path.write_text(json.dumps(lc, indent=2) + "\n")
        sel_win = lc["selected_setup"]["window_years"]
        sel_univ = lc["selected_setup"]["train_universe"]
        print(
            f"[learning_curve] done in {time.perf_counter() - t_lc:.1f}s | "
            f"selected={sel_win}y / {sel_univ}",
            flush=True,
        )

    t_in = time.perf_counter()
    inner = run_inner_selection(ds, proto, sel_win, sel_univ)
    (out_dir / "inner_selection.json").write_text(json.dumps(inner, indent=2) + "\n")
    cand = inner["selected_candidate"]
    print(
        f"[inner_selection] done in {time.perf_counter() - t_in:.1f}s | "
        f"winner={cand['model_family']} ({cand['feature_set']}) "
        f"acc={cand['accuracy']:.4f} bal={cand['balanced_accuracy']:.4f} brier={cand['brier']:.5f}",
        flush=True,
    )

    t_out = time.perf_counter()
    outer = run_outer_evaluation(ds, proto, sel_win, sel_univ, cand)
    outer["runtime_seconds"] = round(time.perf_counter() - t0, 2)
    outer["feature_audit_exclusions"] = ds["audit_exclusions"]
    outer["selected_training_setup"] = lc["selected_setup"]
    outer["selected_candidate"] = cand
    if repro is not None:
        outer["repro_evaluation_md"] = repro
    (out_dir / "outer_evaluation.json").write_text(json.dumps(outer, indent=2) + "\n")

    print(f"[outer_evaluation] done in {time.perf_counter() - t_out:.1f}s | total={outer['runtime_seconds']}s", flush=True)
    print(f"VERDICT: {outer['verdict']} | gates={outer['gate_checks']}", flush=True)
    ss = outer["strongest_simple_baseline"]
    oc = outer["overall_metrics"]["selected_candidate"]
    ob = outer["overall_metrics"][ss]
    b1 = outer["paired_bootstrap_vs_strongest_simple_b1"]
    print(
        f"Outer ({outer['non_overlapping_forecast_dates']} non-overlapping dates, {outer['labeled_rows']} rows): "
        f"cand acc={oc['accuracy']:.4f} vs {ss} acc={ob['accuracy']:.4f} | "
        f"delta={b1['delta_accuracy']['point']:+.4f} "
        f"CI95=[{b1['delta_accuracy']['ci95_low']:+.4f}, {b1['delta_accuracy']['ci95_high']:+.4f}] | "
        f"cand brier={oc['brier']:.5f} vs {ob['brier']:.5f}",
        flush=True,
    )


if __name__ == "__main__":
    main()
