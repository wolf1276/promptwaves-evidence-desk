import math
import unittest
from desk import baseline, review, synthetic_market, eligible_rows, FIXTURE_SHOCKS, digest, HORIZON

class DeskTests(unittest.TestCase):
    def test_snapshot_is_reproducible(self):
        d=baseline()
        self.assertEqual(d,baseline())
        self.assertEqual(d["snapshot_sha256"],digest({k:v for k,v in d.items() if k!="snapshot_sha256"}))
    def test_constraints(self):
        p=baseline()["portfolio"]
        self.assertLessEqual(p["company_weight"],min(p["position_cap"],p["sector_cap"]))
        self.assertTrue(math.isclose(p["cash_weight"]+p["company_weight"],1))
    def test_deadline_respects_label_horizon(self):
        self.assertEqual(len(eligible_rows(synthetic_market(),55)),55-HORIZON-10+1)
    def test_rumor_changes_nothing(self):
        d=baseline()
        o=review({"text":"Unverified claim about A17"})
        self.assertEqual(o["forecast"],d["forecast"])
        self.assertEqual(o["portfolio"],d["portfolio"])
        self.assertIsNone(o["scenario"])
    def test_wrong_excerpt_cannot_inherit_trust(self):
        o=review({"source_id":"SIM-MACRO-01","text":"Altered fixture passage"})
        self.assertEqual(o["decision"],"Unverified")
    def test_verified_fixture_separate_from_base(self):
        o=review({"source_id":"SIM-MACRO-01","text":FIXTURE_SHOCKS["SIM-MACRO-01"]["text"]})
        self.assertEqual(o["scenario"]["rate_delta_bp"],50)
        self.assertEqual(o["before_sha256"],o["after_sha256"])
        self.assertEqual(o["forecast"],baseline()["forecast"])
    def test_invalid_input(self):
        for item in ([],{"text":""},{"text":"x"*4001},{"text":"a","source_id":[]}):
            with self.subTest(item=type(item).__name__),self.assertRaises(ValueError):review(item)
    def test_evidence_is_present_and_point_in_time(self):
        d=baseline()
        for a in d["debate"]["arguments"]:
            s=d["evidence"][a["evidence_id"]]
            self.assertLessEqual(s["published"],d["forecast"]["as_of_day"])
            self.assertTrue(s["excerpt"])
if __name__=="__main__":unittest.main()
