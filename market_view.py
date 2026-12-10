"""Read Gemini's market artifacts for display without fitting or fetching prices."""
import json
import math
import os
from datetime import date
from pathlib import Path

from market import INDEX, SYMBOLS


def market_view(symbol, filename):
    if not filename:
        return {"symbol": symbol, "history": []}
    panel = json.loads(Path(filename).read_text())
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


def quote_view(symbol, snapshot):
    if symbol not in SYMBOLS and symbol != (snapshot or {}).get("symbol"):
        return 404, {"error": "Unsupported ticker"}
    try:
        data = market_view(symbol, os.environ.get("STRATA_HISTORY_FILE"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        data = {"symbol": symbol, "history": []}
    if os.environ.get("NSE_LIVE_DEMO") != "1":
        return 200, {**data, "enabled": False, "reason": "Quote feed is disabled."}
    try:
        from market import fetch_live_market_quote
    except ImportError:
        return 200, {**data, "enabled": False, "reason": "Live quote provider is not integrated on this branch."}
    try:
        return 200, {**data, **fetch_live_market_quote(symbol), "enabled": True}
    except Exception:
        return 200, {**data, "enabled": False, "reason": "Quote provider unavailable."}
