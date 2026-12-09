"""Synthetic test data only. The provider evaluation is run separately."""
from datetime import timedelta, datetime
import unittest
from unittest.mock import patch
import market

def fixture(n=1100):
    end=datetime.now(market.IST).date()-timedelta(days=1)
    dates=[(end-timedelta(days=i)).isoformat() for i in reversed(range(n))]
    return {'provider':'Yahoo Finance via yfinance','retrieved_at':str(end),
      'benchmark':'INDEX','prices':{'AAA.NS':{d:100+i/20+(i%17)/20 for i,d in enumerate(dates)},
                                  'INDEX':{d:1000+i/5 for i,d in enumerate(dates)}}}

class PriceTests(unittest.TestCase):
    def test_bad_close_fails_closed(self):
        d=fixture()
        d['prices']['INDEX'][next(iter(d['prices']['INDEX']))]=float('nan')
        with self.assertRaises(ValueError):
            market.prepared(d)

    def test_label_uses_end_date(self):
        s=[dict(company=100+i,index=100) for i in range(30)]
        self.assertEqual(market.label(s,1),1)
        with self.assertRaises(IndexError):
            market.label(s,10)

    def test_no_test_dates_in_training_and_report_all_baselines(self):
        d=fixture()
        dates,_=market.prepared(d)
        def fast_fit(_,asof,__):
            return .6,lambda x:.6
        with patch('market.fit',side_effect=fast_fit) as fit:
            result=market.forecast(d)
        cutoff=dates.index(result['test_fit_cutoff'])
        test_start=dates.index(result['test_from'])
        fits=[call.args[1] for call in fit.call_args_list]
        self.assertEqual(cutoff+1,test_start)
        self.assertEqual(fits.count(cutoff),2)
        self.assertTrue(all(day<=cutoff for day in fits[:-1]))
        self.assertEqual(fits[-1],len(dates)-1)
        self.assertIn('base_rate',result['test'])
        self.assertEqual(result['test']['coin_flip']['brier'],.25)
        self.assertEqual(result['test']['coin_flip']['rows'],result['test_origins'])

if __name__=='__main__':
    unittest.main()
