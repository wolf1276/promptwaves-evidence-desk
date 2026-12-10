"""Unit tests for point-in-time dataset audit and walk-forward evaluation protocol."""
import unittest
import numpy as np

import pit_data
import run_pit_experiment as exp


class PitExperimentTests(unittest.TestCase):
    def test_sector_normalization_and_split_detection(self):
        self.assertEqual(pit_data.normalize_sector("PRIVATE SECTOR BANK"), "FINANCIALS")
        self.assertEqual(pit_data.normalize_sector("Computers - Software & Consulting"), "IT")
        self.assertEqual(pit_data.normalize_sector("10057"), "UNKNOWN")
        self.assertEqual(pit_data._nearest_clean_split(1.99), 2.0)
        self.assertIsNone(pit_data._nearest_clean_split(1.75))

    def test_label_maturity_embargo_enforced(self):
        t_arr = np.arange(0, 500, dtype=np.int32)
        in_n50 = np.ones_like(t_arr, dtype=np.bool_)
        mask = exp._train_mask_for_origin(t_arr, in_n50, origin_t=300, window_years=1, train_universe="nifty50")
        self.assertTrue(np.all(t_arr[mask] <= 300 - exp.EMBARGO))
        self.assertFalse(np.any(t_arr[mask] > 280))

    def test_date_weighted_metrics_weights_dates_equally(self):
        # Date 1 has 2 stocks (100% acc), Date 2 has 4 stocks (50% acc) -> equal-date avg = 75%
        probs = np.array([0.8, 0.2, 0.8, 0.8, 0.2, 0.2])
        y = np.array([1, 0, 1, 0, 1, 0])
        t = np.array([10, 10, 30, 30, 30, 30])
        m = exp.date_weighted_metrics(probs, y, t)
        self.assertAlmostEqual(m["accuracy"], 0.75, places=6)
        self.assertEqual(m["unique_dates"], 2)
        self.assertEqual(m["rows"], 6)

    def test_paired_block_bootstrap_identical_models_zero_diff(self):
        probs = np.array([0.6, 0.4, 0.7, 0.3, 0.6, 0.4])
        y = np.array([1, 0, 1, 0, 0, 1])
        t = np.array([10, 10, 30, 30, 50, 50])
        b = exp.paired_block_bootstrap(probs, probs, y, t, n_boot=500, seed=42, block_size=1)
        self.assertEqual(b["delta_accuracy"]["point"], 0.0)
        self.assertEqual(b["delta_accuracy"]["ci95_low"], 0.0)
        self.assertEqual(b["delta_accuracy"]["ci95_high"], 0.0)

    def test_predeclared_protocol_has_sha256_and_3pp_target(self):
        proto = exp.build_predeclared_protocol()
        self.assertEqual(len(proto["protocol_sha256"]), 64)
        self.assertEqual(proto["outer_promotion_gates"]["practical_accuracy_target_pp"], 3.0)
        self.assertEqual(proto["embargo_sessions"], 20)


if __name__ == "__main__":
    unittest.main()
