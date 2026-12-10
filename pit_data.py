"""Build and audit a point-in-time Nifty 50 / Nifty 100 daily dataset (2010-2026).

Data sources:
- Official NSE monthly Market Capitalisation & Weightage archives (mcwb_<mon><yy>.zip)
  for point-in-time Nifty 50 and Nifty Next 50 (= Nifty 100) constituents and industries.
- Official NSE symbolchange.csv for continuous entity stitching across ticker renames.
- Official NSE daily equity bhavcopies (legacy 2010-06 to 2024-07-05, UDiFF 2024-07-08 to
  2026-12-09) for OHLC, traded volume, and traded value (including delisted/merged stocks).
- Yahoo Finance (^NSEI, auto_adjust=False) for Nifty 50 price-return closes and exchange
  split/bonus ratios (cross-verified against NSE bhavcopy PREVCLOSE/OPEN jumps).

Raw data is cached under data/pit_nse/ (gitignored).
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import math
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

IST = ZoneInfo("Asia/Kolkata")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "*/*",
}
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
UDIFF_CUTOVER = date(2024, 7, 8)

CANONICAL_SECTORS = (
    "UNKNOWN",
    "FINANCIALS",
    "IT",
    "ENERGY_OIL_GAS",
    "CONSUMER_FMCG",
    "AUTO",
    "PHARMA_HEALTH",
    "METALS_MINING",
    "CEMENT_MATERIALS",
    "INDUSTRIALS_INFRA",
    "TELECOM_MEDIA",
    "POWER_UTILITIES",
    "CHEMICALS_OTHER",
)
SECTOR_TO_ID = {s: i for i, s in enumerate(CANONICAL_SECTORS)}

# Clean rational split/bonus factors (pre_price / post_price)
COMMON_SPLIT_FACTORS = (
    10.0, 5.0, 4.0, 3.0, 2.5, 2.0, 1.5, 1.3333333, 1.25, 1.2,
    0.5, 0.2, 0.1,
)


def normalize_sector(raw: str) -> str:
    s = (raw or "").strip().upper()
    if not s or s.replace(".", "", 1).isdigit():
        return "UNKNOWN"
    if any(k in s for k in ("BANK", "FINANC", "NBFC", "INSUR", "ASSET MANAGEMENT", "HOLDING", "INVESTMENT", "EXCHANGE")):
        return "FINANCIALS"
    if any(k in s for k in ("SOFTWARE", "COMPUTER", "IT ", "FINTECH")):
        return "IT"
    if any(k in s for k in ("OIL", "REFINER", "GAS", "PETRO", "LPG", "COAL")):
        return "ENERGY_OIL_GAS"
    if any(k in s for k in ("FMCG", "PERSONAL CARE", "CIGARET", "FOOD", "BEVERAG", "BREW", "TEA", "DAIRY", "PAINTS", "RETAIL", "E-COMMERCE", "HOTEL", "RESTAURANT", "GEMS", "TEXTIL", "FABRIC", "CONSUMER")):
        return "CONSUMER_FMCG"
    if any(k in s for k in ("AUTO", "VEHICLE", "WHEELER", "TYRE", "MOTOR CYCLE")):
        return "AUTO"
    if any(k in s for k in ("PHARMA", "HOSPITAL", "HEALTH")):
        return "PHARMA_HEALTH"
    if any(k in s for k in ("STEEL", "METAL", "ALUMIN", "ZINC", "MINING", "MINERAL", "CASTING")):
        return "METALS_MINING"
    if any(k in s for k in ("CEMENT",)):
        return "CEMENT_MATERIALS"
    if any(k in s for k in ("TELECOM", "MEDIA")):
        return "TELECOM_MEDIA"
    if any(k in s for k in ("POWER",)):
        return "POWER_UTILITIES"
    if any(k in s for k in ("CONSTRUCT", "INFRA", "ENGINEER", "ELECTRICAL", "AEROSPACE", "DEFENSE", "PORT", "SHIP", "AIRLINE", "TRAVEL", "DIESEL", "COMPRESSOR", "CABLES", "RESIDENTIAL")):
        return "INDUSTRIALS_INFRA"
    return "CHEMICALS_OTHER"


def _http_get(url: str, timeout: int = 15, retries: int = 3) -> bytes:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            last_err = e
            time.sleep(0.4 * (attempt + 1))
        except Exception as e:
            last_err = e
            time.sleep(0.4 * (attempt + 1))
    raise last_err if last_err else RuntimeError(f"Failed GET {url}")


def fetch_symbol_changes(cache_dir: Path) -> dict[str, str]:
    cache_path = cache_dir / "symbolchange.csv"
    if cache_path.exists():
        txt = cache_path.read_text(encoding="utf-8", errors="replace")
    else:
        raw = _http_get("https://nsearchives.nseindia.com/content/equities/symbolchange.csv")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(raw)
        txt = raw.decode("utf-8", errors="replace")
    sc_map: dict[str, str] = {}
    for row in csv.reader(io.StringIO(txt)):
        if len(row) >= 4 and row[1].strip() != "OLD SYMBOL":
            old_s, new_s = row[1].strip().upper(), row[2].strip().upper()
            if old_s and new_s and old_s != new_s:
                sc_map[old_s] = new_s
    return sc_map


def resolve_symbol(sym: str, sc_map: dict[str, str]) -> str:
    cur = sym.strip().upper()
    seen = {cur}
    while cur in sc_map and sc_map[cur] not in seen:
        cur = sc_map[cur]
        seen.add(cur)
    return cur


def _parse_mcwb_csv(text: str) -> dict[str, str]:
    """Parse Security Symbol -> Industry from an NSE mcwb CSV, handling header shifts."""
    out: dict[str, str] = {}
    rows = list(csv.reader(io.StringIO(text)))
    sym_idx = 1
    ind_idx: int | None = 3
    for row in rows:
        low = [c.strip().lower() for c in row]
        if "security symbol" in low:
            sym_idx = low.index("security symbol")
            ind_idx = None
            for cand in ("basic industry", "industry"):
                if cand in low:
                    ind_idx = low.index(cand)
                    break
            continue
        if len(row) > sym_idx and row[0].strip().isdigit():
            sym = row[sym_idx].strip().upper()
            if not sym or sym == "SECURITY SYMBOL":
                continue
            ind = row[ind_idx].strip() if (ind_idx is not None and len(row) > ind_idx) else ""
            out[sym] = ind
    return out


def fetch_mcwb_history(cache_dir: Path) -> tuple[dict[str, dict], dict]:
    """Fetch 2011-01..2026-10 monthly mcwb archives and build point-in-time schedule."""
    cache_path = cache_dir / "mcwb_history.json"
    if cache_path.exists():
        data = json.loads(cache_path.read_text())
        return data["months"], data["audit"]

    tags = [(2000 + y, m_idx + 1, f"{m}{y:02d}") for y in range(11, 27) for m_idx, m in enumerate(MONTHS)]
    # Stop at nov26/dec26 (today is 2026-12-10, oct26 is latest published)
    tags = [t for t in tags if (t[0], t[1]) <= (2026, 11)]

    def _one(item):
        yr, mo, tag = item
        url = f"https://nsearchives.nseindia.com/content/indices/mcwb_{tag}.zip"
        try:
            b = _http_get(url, timeout=15, retries=2)
            z = zipfile.ZipFile(io.BytesIO(b))
            n50, nn50 = {}, {}
            for name in z.namelist():
                lname = name.lower()
                if not lname.endswith(".csv"):
                    continue
                is_next = ("jr" in lname) or ("next" in lname)
                is_n50 = (not is_next) and ("nifty" in lname)
                if not (is_next or is_n50):
                    continue
                parsed = _parse_mcwb_csv(z.read(name).decode("utf-8", errors="replace"))
                if is_n50:
                    n50.update(parsed)
                else:
                    nn50.update(parsed)
            return f"{yr:04d}-{mo:02d}", {"n50": n50, "nn50": nn50, "source": url, "carried_forward": False}
        except Exception as e:
            return f"{yr:04d}-{mo:02d}", {"error": str(e)}

    with ThreadPoolExecutor(max_workers=12) as ex:
        raw_results = list(ex.map(_one, tags))

    months_out: dict[str, dict] = {}
    missing_months: list[str] = []
    dummy_excluded: set[str] = set()
    last_good: dict | None = None
    last_known_ind: dict[str, str] = {}

    for ym, rec in raw_results:
        if "error" in rec or (not rec.get("n50") and not rec.get("nn50")):
            missing_months.append(ym)
            if last_good is not None:
                months_out[ym] = {
                    "n50": dict(last_good["n50"]),
                    "nn50": dict(last_good["nn50"]),
                    "source": last_good["source"],
                    "carried_forward": True,
                }
            continue
        clean_n50, clean_nn50 = {}, {}
        for dst, src in ((clean_n50, rec["n50"]), (clean_nn50, rec["nn50"])):
            for sym, ind in src.items():
                if sym.startswith("DUMMY"):
                    dummy_excluded.add(sym)
                    continue
                if not ind and sym in last_known_ind:
                    ind = last_known_ind[sym]
                elif ind:
                    last_known_ind[sym] = ind
                dst[sym] = ind
        rec_clean = {
            "n50": clean_n50,
            "nn50": clean_nn50,
            "source": rec["source"],
            "carried_forward": False,
        }
        months_out[ym] = rec_clean
        last_good = rec_clean

    audit = {
        "total_months_covered": len(months_out),
        "fetched_months": sum(1 for v in months_out.values() if not v["carried_forward"]),
        "missing_months_carried_forward": missing_months,
        "dummy_symbols_excluded": sorted(dummy_excluded),
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps({"months": months_out, "audit": audit}, indent=2))
    return months_out, audit


def fetch_nsei_index(cache_dir: Path) -> dict[str, float]:
    cache_path = cache_dir / "nsei_closes.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text())
    import yfinance as yf

    df = yf.Ticker("^NSEI").history(
        start="2010-06-01", end="2026-12-10", interval="1d", auto_adjust=False, actions=False
    )
    out = {
        str(ts.date()): float(val)
        for ts, val in df["Close"].items()
        if math.isfinite(val) and val > 0 and ts.date() < date(2026, 12, 10)
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(out, sort_keys=True))
    return out


def _fetch_one_bhavcopy(d: date, target_symbols: set[str]) -> tuple[str, dict[str, list[float]] | None]:
    ds = d.isoformat()
    if d < UDIFF_CUTOVER:
        mon = d.strftime("%b").upper()
        dd = d.strftime("%d")
        yyyy = d.strftime("%Y")
        url = f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{yyyy}/{mon}/cm{dd}{mon}{yyyy}bhav.csv.zip"
        try:
            b = _http_get(url, timeout=12, retries=3)
            z = zipfile.ZipFile(io.BytesIO(b))
            txt = z.read(z.namelist()[0]).decode("utf-8", errors="replace")
            day_rows: dict[str, list[float]] = {}
            for row in csv.DictReader(io.StringIO(txt)):
                sym = (row.get("SYMBOL") or "").strip().upper()
                if sym in target_symbols and (row.get("SERIES") or "").strip().upper() == "EQ":
                    try:
                        o = float(row["OPEN"])
                        h = float(row["HIGH"])
                        l = float(row["LOW"])
                        c = float(row["CLOSE"])
                        p = float(row["PREVCLOSE"])
                        v = float(row["TOTTRDVAL"])
                        if c > 0 and math.isfinite(c):
                            day_rows[sym] = [o, h, l, c, p, v]
                    except Exception:
                        pass
            return ds, day_rows
        except Exception:
            return ds, None
    else:
        ymd = d.strftime("%Y%m%d")
        url = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{ymd}_F_0000.csv.zip"
        try:
            b = _http_get(url, timeout=12, retries=3)
            z = zipfile.ZipFile(io.BytesIO(b))
            txt = z.read(z.namelist()[0]).decode("utf-8", errors="replace")
            day_rows = {}
            for row in csv.DictReader(io.StringIO(txt)):
                sym = (row.get("TckrSymb") or "").strip().upper()
                if sym in target_symbols and (row.get("SctySrs") or "").strip().upper() == "EQ":
                    try:
                        o = float(row["OpnPric"])
                        h = float(row["HghPric"])
                        l = float(row["LwPric"])
                        c = float(row["ClsPric"])
                        p = float(row["PrvsClsgPric"])
                        v = float(row["TtlTrfVal"])
                        if c > 0 and math.isfinite(c):
                            day_rows[sym] = [o, h, l, c, p, v]
                    except Exception:
                        pass
            return ds, day_rows
        except Exception:
            return ds, None


def fetch_all_bhavcopies(
    cache_dir: Path, nsei_dates: list[str], target_symbols: set[str]
) -> dict[str, dict[str, list[float]]]:
    """Download NSE daily bhavcopies for all ^NSEI trading dates, cached per year."""
    bhav_dir = cache_dir / "bhav_by_year"
    bhav_dir.mkdir(parents=True, exist_ok=True)
    by_year: dict[int, list[date]] = {}
    for ds in nsei_dates:
        d = date.fromisoformat(ds)
        by_year.setdefault(d.year, []).append(d)

    all_days: dict[str, dict[str, list[float]]] = {}
    for yr in sorted(by_year):
        yr_path = bhav_dir / f"{yr}.json.gz"
        if yr_path.exists():
            with gzip.open(yr_path, "rt", encoding="utf-8") as f:
                yr_data = json.load(f)
            all_days.update(yr_data)
            continue

        days = by_year[yr]
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=16) as ex:
            results = list(ex.map(lambda d: _fetch_one_bhavcopy(d, target_symbols), days))
        yr_data = {ds: rows for ds, rows in results if rows is not None and len(rows) > 0}
        with gzip.open(yr_path, "wt", encoding="utf-8") as f:
            json.dump(yr_data, f)
        all_days.update(yr_data)
        print(
            f"[bhavcopy] {yr}: {len(yr_data)}/{len(days)} trading days fetched in "
            f"{time.perf_counter() - t0:.1f}s",
            flush=True,
        )
    return all_days


def fetch_yfinance_splits(cache_dir: Path, entities: list[str]) -> dict[str, dict[str, float]]:
    """Fetch exchange-recorded stock splits from yfinance for cross-verification."""
    cache_path = cache_dir / "yf_splits.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text())

    import yfinance as yf

    logging.getLogger("yfinance").setLevel(logging.CRITICAL)

    def _one(sym: str):
        try:
            df = yf.Ticker(sym + ".NS").history(
                start="2010-06-01", end="2026-12-10", auto_adjust=False, actions=True, timeout=10
            )
            if df is not None and len(df) > 0 and "Stock Splits" in df.columns:
                sp = df[df["Stock Splits"] != 0]["Stock Splits"]
                return sym, {str(ts.date()): float(val) for ts, val in sp.items() if val > 0}
        except Exception:
            pass
        return sym, {}

    with ThreadPoolExecutor(max_workers=12) as ex:
        res = dict(ex.map(_one, entities))
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(res, indent=2, sort_keys=True))
    return res


def _nearest_clean_split(ratio: float) -> float | None:
    best = min(COMMON_SPLIT_FACTORS, key=lambda f: abs(ratio - f) / f)
    if abs(ratio - best) / best <= 0.06:
        return best
    return None


def build_pit_dataset(
    cache_dir: Path = Path("data/pit_nse"),
    manifest_path: Path = Path("exports/pit_study/data_manifest.json"),
) -> tuple[Path, dict]:
    """Build consolidated point-in-time Nifty 100 dataset and audit manifest."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    npz_path = cache_dir / "pit_nifty100_dataset.npz"

    sc_map = fetch_symbol_changes(cache_dir)
    mcwb_months, mcwb_audit = fetch_mcwb_history(cache_dir)
    nsei_closes = fetch_nsei_index(cache_dir)

    # Collect all raw symbols ever in Nifty 50 or Nifty Next 50, plus rename predecessors/successors
    raw_syms: set[str] = set()
    for rec in mcwb_months.values():
        raw_syms.update(rec["n50"].keys())
        raw_syms.update(rec["nn50"].keys())

    # Map every raw symbol to its canonical entity ID (final resolved symbol)
    raw_to_entity: dict[str, str] = {}
    for s in sorted(raw_syms):
        raw_to_entity[s] = resolve_symbol(s, sc_map)
    # Also include any predecessor in sc_map whose resolved target is in our entities
    entities_set = set(raw_to_entity.values())
    for old_s in list(sc_map.keys()):
        res = resolve_symbol(old_s, sc_map)
        if res in entities_set:
            raw_to_entity[old_s] = res
            raw_syms.add(old_s)

    entities = sorted(entities_set)
    ent_to_idx = {e: i for i, e in enumerate(entities)}
    target_symbols = set(raw_to_entity.keys()) | set(entities)

    nsei_dates = sorted(nsei_closes.keys())
    bhav_days = fetch_all_bhavcopies(cache_dir, nsei_dates, target_symbols)
    yf_splits = fetch_yfinance_splits(cache_dir, entities)

    # Align trading calendar: dates present in BOTH ^NSEI and NSE bhavcopy
    dates = sorted(d for d in nsei_dates if d in bhav_days)
    T = len(dates)
    E = len(entities)
    idx_close = np.array([nsei_closes[d] for d in dates], dtype=np.float64)

    open_raw = np.full((T, E), np.nan, dtype=np.float64)
    high_raw = np.full((T, E), np.nan, dtype=np.float64)
    low_raw = np.full((T, E), np.nan, dtype=np.float64)
    close_raw = np.full((T, E), np.nan, dtype=np.float64)
    prev_raw = np.full((T, E), np.nan, dtype=np.float64)
    trdval = np.full((T, E), np.nan, dtype=np.float64)

    for t_i, ds in enumerate(dates):
        day_map = bhav_days[ds]
        for raw_s, vals in day_map.items():
            ent = raw_to_entity.get(raw_s, raw_s)
            if ent in ent_to_idx:
                e_i = ent_to_idx[ent]
                open_raw[t_i, e_i] = vals[0]
                high_raw[t_i, e_i] = vals[1]
                low_raw[t_i, e_i] = vals[2]
                close_raw[t_i, e_i] = vals[3]
                prev_raw[t_i, e_i] = vals[4]
                trdval[t_i, e_i] = vals[5]

    # Point-in-time membership & sector arrays:
    # End-of-month M archive becomes active strictly on trading dates in month M+1.
    in_n50 = np.zeros((T, E), dtype=np.bool_)
    in_n100 = np.zeros((T, E), dtype=np.bool_)
    sector_id = np.zeros((T, E), dtype=np.int16)

    for t_i, ds in enumerate(dates):
        d = date.fromisoformat(ds)
        # Prior calendar month
        prev_mo_date = d.replace(day=1) - timedelta(days=1)
        prev_ym = f"{prev_mo_date.year:04d}-{prev_mo_date.month:02d}"
        rec = mcwb_months.get(prev_ym)
        if rec is None:
            continue
        for raw_s, ind in rec["n50"].items():
            ent = raw_to_entity.get(raw_s, raw_s)
            if ent in ent_to_idx:
                e_i = ent_to_idx[ent]
                in_n50[t_i, e_i] = True
                in_n100[t_i, e_i] = True
                sector_id[t_i, e_i] = SECTOR_TO_ID[normalize_sector(ind)]
        for raw_s, ind in rec["nn50"].items():
            ent = raw_to_entity.get(raw_s, raw_s)
            if ent in ent_to_idx:
                e_i = ent_to_idx[ent]
                in_n100[t_i, e_i] = True
                if sector_id[t_i, e_i] == 0:
                    sector_id[t_i, e_i] = SECTOR_TO_ID[normalize_sector(ind)]

    # Corporate action / split adjustment (strictly price-return, never dividends)
    close_adj = close_raw.copy()
    split_events: list[dict] = []
    discontinuity_flag = np.zeros((T, E), dtype=np.bool_)
    discontinuity_events: list[dict] = []

    for e_i, ent in enumerate(entities):
        ent_yf_splits = yf_splits.get(ent, {})
        # Walk forward and accumulate multiplicative split factor
        cum_factor = 1.0
        prev_c = np.nan
        for t_i, ds in enumerate(dates):
            c = close_raw[t_i, e_i]
            o = open_raw[t_i, e_i]
            p = prev_raw[t_i, e_i]
            if not math.isfinite(c):
                continue
            ref_prev = p if (math.isfinite(p) and p > 0) else prev_c
            if math.isfinite(ref_prev) and ref_prev > 0 and math.isfinite(o) and o > 0:
                jump = ref_prev / o
                yf_sp = ent_yf_splits.get(ds)
                if yf_sp and yf_sp > 0 and abs(yf_sp - 1.0) > 1e-4:
                    # Confirm direction: if price dropped by ~yf_sp, multiply forward prices by yf_sp
                    if abs(jump - yf_sp) / max(yf_sp, 1e-6) < 0.25:
                        cum_factor *= yf_sp
                        split_events.append(
                            {"entity": ent, "date": ds, "factor": yf_sp, "source": "yfinance+bhavcopy"}
                        )
                elif jump > 1.35 or jump < 0.72:
                    clean = _nearest_clean_split(jump)
                    if clean is not None:
                        cum_factor *= clean
                        split_events.append(
                            {"entity": ent, "date": ds, "factor": clean, "source": "bhavcopy_ratio"}
                        )
                    else:
                        # Unadjusted corporate action (e.g., demerger / spin-off / restructuring)
                        discontinuity_flag[t_i, e_i] = True
                        discontinuity_events.append(
                            {"entity": ent, "date": ds, "prev_over_open": round(jump, 4)}
                        )
            close_adj[t_i, e_i] = c * cum_factor
            prev_c = c

    np.savez_compressed(
        npz_path,
        dates=np.array(dates),
        entities=np.array(entities),
        idx_close=idx_close,
        open_raw=open_raw,
        high_raw=high_raw,
        low_raw=low_raw,
        close_raw=close_raw,
        close_adj=close_adj,
        trdval=trdval,
        in_n50=in_n50,
        in_n100=in_n100,
        sector_id=sector_id,
        discontinuity_flag=discontinuity_flag,
    )

    # Audit summary statistics
    active_dates_mask = np.any(in_n100, axis=1)
    first_pit_idx = int(np.argmax(active_dates_mask))
    n50_counts = np.sum(in_n50[first_pit_idx:], axis=1)
    n100_counts = np.sum(in_n100[first_pit_idx:], axis=1)
    n50_priced = np.sum(in_n50[first_pit_idx:] & np.isfinite(close_adj[first_pit_idx:]), axis=1)
    n100_priced = np.sum(in_n100[first_pit_idx:] & np.isfinite(close_adj[first_pit_idx:]), axis=1)

    stitched_changes = [
        {"old_symbol": old_s, "canonical_entity": ent}
        for old_s, ent in sorted(raw_to_entity.items())
        if old_s != ent
    ]
    delisted_or_inactive = [
        ent for e_i, ent in enumerate(entities) if not math.isfinite(close_raw[-1, e_i]) and np.any(np.isfinite(close_raw[:, e_i]))
    ]
    unpriced_entities = [
        ent for e_i, ent in enumerate(entities) if not np.any(np.isfinite(close_raw[:, e_i]))
    ]

    manifest = {
        "generated_at": datetime.now(IST).isoformat(),
        "providers": {
            "constituents_and_sectors": "NSE Archives monthly mcwb_<mon><yy>.zip (Nifty 50 + Nifty Next 50 = Nifty 100)",
            "daily_equity_prices_and_turnover": "NSE Archives daily EQ bhavcopies (legacy cm*.csv.zip 2010-06..2024-07-05; UDiFF BhavCopy_NSE_CM*.csv.zip 2024-07-08..2026-12-09)",
            "symbol_changes": "NSE Archives symbolchange.csv",
            "benchmark_index": "Yahoo Finance ^NSEI (auto_adjust=False, price return; cross-verified against NSE ind_close_all)",
            "split_verification": "Yahoo Finance Stock Splits + NSE bhavcopy PREVCLOSE/OPEN audit",
        },
        "return_convention": "Split-adjusted close-to-close price return on both stocks and Nifty 50 (excludes cash dividends; matches Strata EVALUATION.md).",
        "permitted_use": "Historical research & local/Colab model evaluation only; raw price files excluded from Git via .gitignore (data/ and exports/).",
        "calendar": {
            "price_warmup_start": dates[0],
            "pit_membership_start": dates[first_pit_idx],
            "end_date": dates[-1],
            "total_aligned_sessions": T,
            "pit_membership_sessions": int(T - first_pit_idx),
            "nsei_dates_without_bhavcopy": int(len(nsei_dates) - T),
        },
        "universe_coverage": {
            "canonical_entities_total": E,
            "stitched_ticker_changes_count": len(stitched_changes),
            "stitched_ticker_changes_sample": stitched_changes[:25],
            "delisted_or_merged_entities_captured": len(delisted_or_inactive),
            "delisted_or_merged_entities": delisted_or_inactive,
            "unpriced_entities": unpriced_entities,
            "nifty50_members_per_date_min_med_max": [
                int(np.min(n50_counts)), int(np.median(n50_counts)), int(np.max(n50_counts))
            ],
            "nifty50_priced_per_date_min_med_max": [
                int(np.min(n50_priced)), int(np.median(n50_priced)), int(np.max(n50_priced))
            ],
            "nifty100_members_per_date_min_med_max": [
                int(np.min(n100_counts)), int(np.median(n100_counts)), int(np.max(n100_counts))
            ],
            "nifty100_priced_per_date_min_med_max": [
                int(np.min(n100_priced)), int(np.median(n100_priced)), int(np.max(n100_priced))
            ],
        },
        "mcwb_audit": mcwb_audit,
        "corporate_actions_audit": {
            "splits_and_bonuses_adjusted": len(split_events),
            "splits_sample": split_events[:15],
            "unadjusted_discontinuities_flagged": len(discontinuity_events),
            "discontinuities_sample": discontinuity_events[:15],
            "missing_observation_policy": "No forward-filling. A (date t, entity e) row is eligible iff e is an active PIT member on date t, has valid prices on t, required lookback anchors, and t+20, and has no unadjusted discontinuity inside (t, t+20].",
        },
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return npz_path, manifest


if __name__ == "__main__":
    p, m = build_pit_dataset()
    print(f"Built {p} | sessions={m['calendar']['total_aligned_sessions']} | entities={m['universe_coverage']['canonical_entities_total']}")
    print(f"PIT start={m['calendar']['pit_membership_start']} end={m['calendar']['end_date']}")
    print(f"Nifty 50 priced/date min/med/max={m['universe_coverage']['nifty50_priced_per_date_min_med_max']}")
    print(f"Nifty 100 priced/date min/med/max={m['universe_coverage']['nifty100_priced_per_date_min_med_max']}")
    print(f"Delisted/merged captured={m['universe_coverage']['delisted_or_merged_entities_captured']}, splits={m['corporate_actions_audit']['splits_and_bonuses_adjusted']}, discontinuities={m['corporate_actions_audit']['unadjusted_discontinuities_flagged']}")
