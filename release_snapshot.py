"""Validate a dated, publication-approved research export for hosted use."""
import json
from datetime import date
from math import isfinite
from urllib.parse import urlsplit

from desk import DRAWDOWN_THRESHOLD, POSITION_CAP, SECTOR_CAP, digest


def read_snapshot(raw):
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 48000:
        raise ValueError("Expected a research export no larger than 48 KB")
    obj = json.loads(raw)
    if not isinstance(obj, dict) or obj.get("data_mode") != "provider_daily_close":
        raise ValueError("Expected a historical-market research export")
    payload = {k: v for k, v in obj.items() if k != "snapshot_sha256"}
    if obj.get("snapshot_sha256") != digest(payload):
        raise ValueError("Export integrity check failed")
    forecast, portfolio, evaluation = obj["forecast"], obj["portfolio"], obj["evaluation"]
    as_of = date.fromisoformat(forecast["as_of_date"])
    if forecast["as_of_date"] != evaluation["as_of_date"]:
        raise ValueError("Forecast and evaluation dates disagree")
    if not isinstance(obj["symbol"], str) or not isinstance(evaluation["provider"], str):
        raise ValueError("Missing source or symbol")
    if evaluation["horizon_sessions"] != 20:
        raise ValueError("Expected a 20-session forecast")
    def fraction(n):
        if type(n) not in (float, int) or not isfinite(n) or not 0 <= n <= 1:
            raise ValueError("Invalid probability or weight")
        return n
    fraction(forecast["probability"])
    if abs(fraction(portfolio["company_weight"]) + fraction(portfolio["cash_weight"]) - 1) > 1e-6:
        raise ValueError("Paper allocations must sum to one")
    cap = min(fraction(portfolio.get("position_cap", POSITION_CAP)),
              fraction(portfolio.get("sector_cap", SECTOR_CAP)), POSITION_CAP, SECTOR_CAP)
    if fraction(portfolio.get("underlying_60_session_drawdown", 0)) >= DRAWDOWN_THRESHOLD:
        cap *= .5
    if portfolio["company_weight"] > cap + 1e-6 or (
        forecast.get("decision_state") == "ABSTAIN_CASH" and portfolio["company_weight"] != 0
    ):
        raise ValueError("Paper allocation breaks the frozen risk limits")
    selected = evaluation["test"][evaluation["selected_model"]]
    fraction(selected["accuracy"])
    fraction(selected["brier"])
    if type(selected["rows"]) is not int or selected["rows"] < 1:
        raise ValueError("Missing labelled holdout")
    evidence = obj["evidence"]
    for record in evidence.values():
        if date.fromisoformat(record["published"]) > as_of:
            raise ValueError("Evidence cannot postdate the snapshot")
        for key in ("url", "benchmark_url"):
            if key in record:
                u = urlsplit(record[key])
                if u.scheme != "https" or not u.hostname or u.username or u.password:
                    raise ValueError("Evidence links must be HTTPS URLs")
    for arg in obj["debate"]["arguments"]:
        if arg["evidence_id"] not in evidence:
            raise ValueError("Missing evidence for debate claim")
    return obj
