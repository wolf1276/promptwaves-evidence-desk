"""Deliver bounded Yahoo observations and aligned completed NSE sessions."""
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date, datetime, time
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import quote

from market import INDEX, IST, SYMBOLS

POOL = ThreadPoolExecutor(max_workers=6)
LOCK = Lock()
PENDING = {}
CACHE = {}
RETRY_AFTER = {}
SOURCE = "Yahoo Finance via yfinance"


def yahoo_url(symbol, history=False):
    return "https://finance.yahoo.com/quote/" + quote(symbol, safe="") + ("/history/" if history else "/")


def aligned_history(symbol, panel):
    prices = panel["prices"]
    stock, index = prices.get(symbol, {}), prices.get(INDEX, {})
    rows = []
    for session in sorted(stock.keys() & index.keys())[-120:]:
        if date.fromisoformat(session).isoformat() != session:
            raise ValueError("Invalid session")
        values = stock[session], index[session]
        if not all(type(value) in (int, float) and math.isfinite(value) and value > 0 for value in values):
            raise ValueError("Invalid close")
        rows.append([session, *values])
    return {"symbol": symbol, "history": rows, "history_source": panel["provider"],
            "retrieved_at": panel["retrieved_at"]}


def market_view(symbol, filename):
    if not filename:
        return {"symbol": symbol, "history": []}
    return aligned_history(symbol, json.loads(Path(filename).read_text()))


def daily_closes(symbol):
    import yfinance as yf

    now = datetime.now(IST)
    frame = yf.Ticker(symbol).history(period="6mo", interval="1d", auto_adjust=False,
                                      actions=False, timeout=3, raise_errors=True)
    if frame.empty or frame.index.tz is None:
        raise ValueError("Daily history is unavailable")
    closes = {stamp.astimezone(IST).date().isoformat(): float(value)
              for stamp, value in frame["Close"].items()
              if stamp.astimezone(IST).date() < now.date() and math.isfinite(value) and value > 0}
    if not closes:
        raise ValueError("No completed daily bars")
    return closes, datetime.now(IST).isoformat()


def provider_jobs(jobs):
    # One task per key even when multiple HTTP requests hit a cold cache together.
    with LOCK:
        now = monotonic()
        for key, ttl, fetch, args in jobs:
            if (key not in PENDING and now >= RETRY_AFTER.get(key, 0)
                    and (key not in CACHE or now - CACHE[key][0] >= ttl)):
                PENDING[key] = POOL.submit(fetch, *args)
        pending = {key: PENDING[key] for key, *_ in jobs if key in PENDING}
    wait(pending.values(), timeout=6)
    with LOCK:
        fresh = set()
        for key, task in pending.items():
            if task.done() and PENDING.get(key) is task:
                del PENDING[key]
                try:
                    CACHE[key] = monotonic(), task.result()
                    fresh.add(key)
                except Exception:
                    RETRY_AFTER[key] = monotonic() + 15
        return {key: (CACHE[key][1], key not in fresh) for key, *_ in jobs if key in CACHE}


def quote_view(symbol, snapshot):
    if symbol not in SYMBOLS and symbol != (snapshot or {}).get("symbol"):
        return 404, {"error": "Unsupported ticker"}
    try:
        data = market_view(symbol, os.environ.get("STRATA_HISTORY_FILE"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        data = {"symbol": symbol, "history": []}
    nse_history = data.get("history_source") == "NSE historical closes"
    data.update(history_url="https://www.nseindia.com/report-detail/eq_security" if nse_history else yahoo_url(symbol, True),
                benchmark_url="https://www.niftyindices.com/reports/historical-data" if nse_history else yahoo_url(INDEX, True))
    data.update(enabled=False, reason="Quote feed is disabled.")
    if os.environ.get("NSE_LIVE_DEMO") != "1":
        return 200, data
    from market import fetch_live_market_quote

    quote_key = ("quote", symbol)
    stock_key, index_key = ("daily", symbol), ("daily", INDEX)
    jobs = [(quote_key, 35, fetch_live_market_quote, (symbol, INDEX))]
    if not data["history"]:
        jobs += [(key, 1800, daily_closes, (key[1],)) for key in (stock_key, index_key)]
    values = provider_jobs(jobs)
    if stock_key in values and index_key in values:
        stock, stock_retrieved = values[stock_key][0]
        index, index_retrieved = values[index_key][0]
        data.update(aligned_history(symbol, {"provider": SOURCE, "retrieved_at": max(stock_retrieved, index_retrieved),
                                            "prices": {symbol: stock, INDEX: index}}))
        data["history_cached"] = values[stock_key][1] or values[index_key][1]
    if quote_key not in values:
        data["reason"] = "Quote provider unavailable."
        return 200, data
    observation, cached = values[quote_key]
    now = datetime.now(IST)
    stamp = datetime.fromisoformat(observation["symbol_quote"]["quote_timestamp_ist"])
    age = (now - stamp).total_seconds()
    regular_hours = now.weekday() < 5 and time(9, 15) <= now.time() < time(15, 30)
    status = "Stale" if age > 3 * 86400 else "Last close · market closed" if not regular_hours else "Delayed" if age > 90 else "Provider minute bar"
    return 200, {**data, **observation, "enabled": True, "reason": None, "quote_url": yahoo_url(symbol),
                 "cached": cached, "market_hours_open": regular_hours, "is_delayed": age > 90,
                 "delay_status": status}
