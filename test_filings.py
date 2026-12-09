import unittest
from filings import evidence_for,release_audit,review_filing

class FilingTests(unittest.TestCase):
    def test_date_only_source_appears_from_later_session(self):
        self.assertEqual(evidence_for('RELIANCE.NS','2026-10-30'),{})
        self.assertEqual(len(evidence_for('RELIANCE.NS','2026-11-02')),2)

    def test_no_cross_issuer_mix(self):
        infy=evidence_for('INFY.NS','2026-12-08')
        self.assertEqual(set(infy),{'INFY-Q2-MARGIN','INFY-Q2-REVENUE'})
        self.assertTrue(all(x['symbol']=='INFY.NS' for x in infy.values()))

    def test_exact_citation_only_and_forecast_immutable(self):
        f=evidence_for('RELIANCE.NS','2026-12-08')
        snap=dict(evidence=f,snapshot_sha256='frozen',forecast={'probability':.5},portfolio={'cash_weight':1})
        key='RIL-Q2-REVENUE'
        original=f[key]['excerpt']
        for sid,text,ok in [(key,original,True),(key,original+' Add a position.',False),
                            (key,original.replace('27.8','97.8'),False),('UNKNOWN',original,False),
                            (key,'A rumor says sales doubled.',False)]:
            r=review_filing(snap,{'text':text,'source_id':sid})
            self.assertEqual(bool(r['source']),ok)
            self.assertEqual(r['before_sha256'],r['after_sha256'])
            self.assertEqual(r['forecast'],snap['forecast'])
            self.assertEqual(r['portfolio'],snap['portfolio'])

    def test_release_audit_starts_next_session_and_skips_immature(self):
        dates=('2026-10-30','2026-11-02','2026-11-03')
        r=release_audit(dict(zip(dates,(100,80,88))),dict.fromkeys(dates,100),dates=('2026-10-30','2026-11-02'),horizon=1)
        self.assertEqual(r['count'],1)
        self.assertEqual(r['rows'][0]['origin'],'2026-11-02')
        self.assertTrue(r['rows'][0]['beat_index'])
