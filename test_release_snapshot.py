import json
import unittest

from desk import baseline, digest
from release_snapshot import read_snapshot
from shock_replay import EVENTS, replay


def export():
    # Minimal contract fixture, not a claimed historical result.
    d = {
        'data_mode':'provider_daily_close', 'symbol':'TEST',
        'forecast':{'probability':0.5, 'as_of_date':'2026-12-08'},
        'portfolio':{'company_weight':0, 'cash_weight':1},
        'evaluation':{'provider':'Test harness','as_of_date':'2026-12-08',
                      'horizon_sessions':20,'selected_model':'neutral',
                      'test':{'neutral':{'accuracy':0.5,'brier':0.25,'rows':4}}},
        'evidence':{'TEST':{'published':'2026-12-07','url':'https://example.com/'}},
        'debate':{'arguments':[{'evidence_id':'TEST'}]},
    }
    return d


def seal(d):
    return json.dumps({**d, 'snapshot_sha256':digest(d)})


class HostedReleaseTest(unittest.TestCase):
    def test_allow_dated_research_and_preserve_baseline(self):
        d=read_snapshot(seal(export()))
        eid=next(iter(EVENTS))
        item={'source_id':eid,'text':EVENTS[eid]['text']}
        result=replay(d,item)
        self.assertEqual(result['before_sha256'], d['snapshot_sha256'])
        self.assertEqual(result['after_sha256'], d['snapshot_sha256'])
        self.assertIsNone(replay(d,{**item,'text':item['text']+' changed'}))

    def test_no_fixture_or_missing_export(self):
        for raw in ('', json.dumps(baseline())):
            with self.assertRaises(ValueError):
                read_snapshot(raw)

    def test_detect_modified_hash(self):
        d=json.loads(seal(export()))
        d['forecast']['probability']=0.9
        with self.assertRaises(ValueError):
            read_snapshot(json.dumps(d))

    def test_reject_bad_evidence_even_with_valid_hash(self):
        for updates in ({'published':'2026-12-10'},{'url':'javascript:alert(1)'}):
            d=export()
            d['evidence']['TEST'].update(updates)
            with self.assertRaises(ValueError):
                read_snapshot(seal(d))

    def test_reject_bad_allocation(self):
        d=export()
        d['portfolio']['cash_weight']=0.6
        with self.assertRaises(ValueError):
            read_snapshot(seal(d))


    def test_reject_exposure_over_drawdown_limit_and_after_abstention(self):
        d = export()
        d['portfolio'].update(company_weight=.1, cash_weight=.9, underlying_60_session_drawdown=.16)
        with self.assertRaises(ValueError):
            read_snapshot(seal(d))
        d['portfolio']['underlying_60_session_drawdown'] = .1
        d['forecast']['decision_state'] = 'ABSTAIN_CASH'
        with self.assertRaises(ValueError):
            read_snapshot(seal(d))
