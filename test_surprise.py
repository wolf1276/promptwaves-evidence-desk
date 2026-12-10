import unittest
from copy import deepcopy
from shock_replay import surprise


class SurpriseTests(unittest.TestCase):
    def setUp(self):
        self.base = dict(symbol='INFY.NS', snapshot_sha256='sealed',
                         forecast={'probability': .5}, portfolio={'company_weight': 0, 'cash_weight': 1},
                         evidence={'primary': {'passage': 'immutable'}})
        self.item = dict(description='Novel export demand collapse', target='INFY.NS', direction='down',
                         magnitude_pct=12, horizon_sessions=7)

    def test_opposing_repeat_runs_do_not_mutate_baseline(self):
        before = deepcopy(self.base)
        down = surprise(self.base, self.item)
        up = surprise(self.base, {**self.item, 'description': 'Novel productivity breakthrough', 'direction': 'up'})
        self.assertEqual(down['scenario']['company_return'], -.12)
        self.assertEqual(up['scenario']['company_return'], .12)
        self.assertEqual(down['scenario']['paper_return'], 0)
        self.assertEqual(down['decision'], 'No change')
        self.assertTrue(down['hypothetical'])
        self.assertEqual(down, surprise(self.base, self.item))
        self.assertEqual(self.base, before)

    def test_benchmark_extreme_and_active_exposure(self):
        self.base['portfolio']['company_weight'] = .1
        self.assertEqual(surprise(self.base, self.item)['scenario']['paper_return'], -.012)
        result = surprise(self.base, {**self.item, 'target': '^NSEI', 'magnitude_pct': 100})
        self.assertEqual(result['scenario']['relative_return'], 1)
        self.assertEqual(result['scenario']['paper_return'], 0)

    def test_invalid_ambiguous_and_nonfinite_fail_closed(self):
        for field, value in [('direction', None), ('target', 'UNKNOWN'), ('magnitude_pct', float('nan')),
                             ('magnitude_pct', True), ('magnitude_pct', 101), ('magnitude_pct', 0),
                             ('horizon_sessions', 1.5), ('horizon_sessions', 0), ('description', '')]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                surprise(self.base, {**self.item, field: value})
