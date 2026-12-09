"""Vercel function adapter for the public, explicitly synthetic demo."""
from pathlib import Path
from sys import path
from urllib.parse import urlsplit, parse_qs

path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import App


class handler(App):
    """Reuse the same validated request handling as the local prototype."""

    def _canonical_path(self):
        parsed = urlsplit(self.path)
        if parsed.path in ("/api/index", "/api/index.py", "/api"):
            route = parse_qs(parsed.query).get("__route", [""])[0]
            return {"export": "/api/export", "fixture": "/api/fixture",
                    "review": "/api/review", "rbi-replay": "/api/rbi-replay"}.get(route, "/not-found")
        return parsed.path

    def do_GET(self):
        self.path = self._canonical_path()
        super().do_GET()

    def do_POST(self):
        self.path = self._canonical_path()
        super().do_POST()
