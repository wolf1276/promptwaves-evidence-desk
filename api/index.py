"""Vercel serverless adapter serving the integrity-checked historical market research snapshot."""
import os
from pathlib import Path
from sys import path
from urllib.parse import urlsplit, parse_qs

path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as evidence_desk
from app import App
from release_snapshot import read_snapshot

if os.environ.get("VERCEL_ENV") == "production":
    os.environ.setdefault("NSE_LIVE_DEMO", "1")

try:
    evidence_desk.ACTIVE = read_snapshot(os.environ.get("EVIDENCE_DESK_SNAPSHOT", ""))
except (TypeError, ValueError, KeyError, AttributeError):
    evidence_desk.ACTIVE = None


class handler(App):
    """Reuse the same validated request handling as the local prototype."""

    def _canonical_path(self):
        parsed = urlsplit(self.path)
        if parsed.path in ("/api/index", "/api/index.py", "/api"):
            route = parse_qs(parsed.query).get("__route", [""])[0]
            return {"export": "/api/export", "fixture": "/api/fixture",
                    "evidence": "/api/evidence", "evaluation": "/api/evaluation", "review": "/api/review", "shock": "/api/shock", "live-quote": "/api/live-quote", "rbi-replay": "/api/rbi-replay"}.get(route, "/not-found")
        return parsed.path

    def do_GET(self):
        parsed = urlsplit(self.path)
        self.path = self._canonical_path()
        if self.path in ("/api/live-quote", "/api/evidence", "/api/evaluation"):
            self.path += "?" + parsed.query
            return super().do_GET()
        if evidence_desk.ACTIVE is None:
            return self.send(503, {"error": "Research snapshot not configured. No forecast is displayed."})
        super().do_GET()

    def do_POST(self):
        self.path = self._canonical_path()
        if evidence_desk.ACTIVE is None:
            return self.send(503, {"error": "Research snapshot not configured. No claim has been evaluated."})
        super().do_POST()
