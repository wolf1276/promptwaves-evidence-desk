import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from market_view import market_view, quote_view
from market import IST


class DisplayAdapterTests(unittest.TestCase):
    def test_alignment_and_provider_failure_keep_dated_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prices.json"
            path.write_text(json.dumps({
                "provider": "NSE historical closes", "retrieved_at": "2026-12-10T12:00:00+05:30",
                "prices": {
                    "INFY.NS": {"2026-12-08": 1200, "2026-12-09": 1210},
                    "^NSEI": {"2026-12-09": 25000},
                },
            }))
            expected = [["2026-12-09", 1210, 25000]]
            self.assertEqual(market_view("INFY.NS", path)["history"], expected)
            with patch.dict("os.environ", {"STRATA_HISTORY_FILE": str(path), "NSE_LIVE_DEMO": "1"}):
                with patch("market.fetch_live_market_quote", create=True, side_effect=OSError("offline")) as provider:
                    self.assertEqual(quote_view("INVALID.NS", None)[0], 404)
                    provider.assert_not_called()
                    status, result = quote_view("INFY.NS", None)
                    self.assertEqual(status, 200)
                    self.assertFalse(result["enabled"])
                    self.assertEqual(result["reason"], "Quote provider unavailable.")
                    self.assertEqual(result["history"], expected)
                    self.assertNotIn("symbol_quote", result)


    def test_cached_quote_keeps_provider_timestamp_after_timeout(self):
        original = "2026-12-10T14:00:00+05:30"
        bar = {"source": "Yahoo Finance", "symbol_quote": {
            "symbol": "INFY.NS", "last_price": 1228.10, "quote_timestamp_ist": original,
        }}
        now = datetime(2026, 12, 10, 14, 5, tzinfo=IST)
        values = {("quote", "INFY.NS"): (bar, True)}
        with patch.dict("os.environ", {"NSE_LIVE_DEMO": "1"}), \
                patch("market_view.provider_jobs", return_value=values), \
                patch("market_view.datetime", wraps=datetime) as clock:
            clock.now.return_value = now
            _, result = quote_view("INFY.NS", None)
        self.assertTrue(result["cached"])
        self.assertTrue(result["is_delayed"])
        self.assertEqual(result["symbol_quote"]["quote_timestamp_ist"], original)


class FreshnessTests(unittest.TestCase):
    def observation(self, stamp):
        return {'source': 'Yahoo Finance', 'symbol_quote': {'symbol': 'INFY.NS', 'last_price': 123,
                'quote_timestamp_ist': stamp}, 'benchmark_quote': None}

    def test_fresh_delayed_closed_stale_and_cached_labels(self):
        cases = [
            ('2026-12-10T14:00:00+05:30', '2026-12-10T14:00:10+05:30', False, 'Provider minute bar'),
            ('2026-12-10T13:00:00+05:30', '2026-12-10T14:00:10+05:30', False, 'Delayed'),
            ('2026-12-10T15:29:00+05:30', '2026-12-10T18:00:00+05:30', False, 'Last close · market closed'),
            ('2026-12-01T15:29:00+05:30', '2026-12-10T18:00:00+05:30', True, 'Stale'),
        ]
        for stamp, now, cached, expected in cases:
            with self.subTest(expected=expected), patch.dict('os.environ', {'NSE_LIVE_DEMO': '1'}), \
                 patch('market_view.provider_jobs', return_value={('quote', 'INFY.NS'): (self.observation(stamp), cached)}), \
                 patch('market_view.datetime', wraps=datetime) as clock:
                clock.now.return_value = datetime.fromisoformat(now)
                status, result = quote_view('INFY.NS', None)
                self.assertEqual(status, 200)
                self.assertEqual(result['delay_status'], expected)
                self.assertEqual(result['cached'], cached)
                self.assertEqual(result['symbol_quote']['quote_timestamp_ist'], stamp)

    def test_missing_history_and_provider_fail_are_explicit(self):
        with patch.dict('os.environ', {'NSE_LIVE_DEMO': '1', 'STRATA_HISTORY_FILE': '/nonexistent'}), \
             patch('market_view.provider_jobs', return_value={}):
            _, result = quote_view('INFY.NS', None)
            self.assertFalse(result['enabled'])
            self.assertEqual(result['history'], [])
            self.assertEqual(result['reason'], 'Quote provider unavailable.')
