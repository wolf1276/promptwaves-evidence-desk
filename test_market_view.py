import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from market_view import market_view, quote_view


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
