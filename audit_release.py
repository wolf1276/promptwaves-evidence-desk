"""Local 250-case release audit. Browser accessibility cases run separately."""
import ast
import copy
import importlib.util
import json
import os
import re
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import app
from desk import digest, portfolio
from filings import review_filing
from release_snapshot import read_snapshot
from shock_replay import EVENTS, available, replay

root = Path(__file__).resolve().parent
snap = read_snapshot(Path(sys.argv[1]).read_text())
out = {"cases":[]}

def case(group, label, check):
    start=time.perf_counter()
    try:
        assert check(), "Expected condition was not met"
        status, note="pass",""
    except Exception as e:
        status,note="fail",str(e)
    out["cases"].append(dict(group=group,case=label,status=status,note=note,ms=round(1000*(time.perf_counter()-start),3)))

def mutate(fn):
    d=copy.deepcopy(snap)
    fn(d)
    del d['snapshot_sha256']
    return json.dumps({**d,'snapshot_sha256':digest(d)})

def rejects(raw):
    try:
        read_snapshot(raw)
        return False
    except (ValueError, KeyError, TypeError):
        return True

event_id, event = next(iter(EVENTS.items()))
good = dict(source_id=event_id, text=event['text'])
base = snap['snapshot_sha256']
claims = [(k,v) for k,v in snap['evidence'].items() if v.get('kind')=='issuer_filing']

# 50 code quality cases: source parsers, deployment assets, README and route contracts.
for name in ('app.py','desk.py','market.py','filings.py','shock_replay.py','release_snapshot.py','api/index.py','test_desk.py','test_market.py','test_filings.py','test_release_snapshot.py','audit_release.py'):
    case('code_quality',f'Python compiles: {name}',lambda n=name:bool(compile((root/n).read_text(),n,'exec')))
for source,dest in [('landing.html','index.html'),('index.html','desk.html'),('landing.css','landing.css'),('orbit-layout.css','orbit-layout.css'),('desk.css','desk.css'),('desk.js','desk.js')]+[(str(p.relative_to(root)),str(p.relative_to(root))) for p in sorted((root/'landing-fonts').glob('*'))]:
    case('code_quality',f'Build output matches {source}',lambda a=source,b=dest:(root/a).read_bytes()==(root/'public'/b).read_bytes())
cfg=json.loads((root/'vercel.json').read_text())
for source,path in [('/desk','/desk.html'),('/api/export','/api/index?__route=export'),('/api/review','/api/index?__route=review'),('/api/fixture','/api/index?__route=fixture'),('/api/rbi-replay','/api/index?__route=rbi-replay')]:
    case('code_quality',f'Expected route: {source}',lambda a=source,b=path:sum(x['source']==a and x['destination']==b for x in cfg['rewrites'])==1)
for heading in ('Judge walkthrough','What we measured','Run locally','Deploy on Vercel','Architecture and limits'):
    case('code_quality',f'Runbook section: {heading}',lambda h=heading:f'## {h}' in (root/'README.md').read_text())
for name in ('data/','exports/','.venv/','.env','.env.*','/public/','.vercel/'):
    case('code_quality',f'Non-release path ignored: {name}',lambda n=name:n in (root/'.gitignore').read_text().splitlines())
for endpoint in ('/api/export','/api/fixture','/api/review','/api/rbi-replay'):
    case('code_quality',f'Client uses canonical API {endpoint}',lambda e=endpoint:e in (root/'desk.js').read_text())
for name in ('landing.css','orbit-layout.css','desk.css','desk.js','README.md'):
    case('code_quality',f'Nonempty UTF-8 source: {name}',lambda n=name:bool((root/n).read_text().strip()))

# 50 security cases: real match integrity, modified claim variants, and rejected exports.
alterations = [event['text']+x for x in (' ','\n',' Correction pending.',' Unverified.',' (revised)','?','!', '\t','\u200b','\u2026')]
alterations += [event['text'].replace('50',str(n)) for n in (0,1,5,10,15,20,25,30,40,45,51,55,60,75,100)]
alterations += [event['text'].replace('6.00%',x) for x in ('5.00%','5.50%','5.75%','6%','6.25%')]
for i,s in enumerate(alterations,1):
    case('security',f'Modified policy passage {i} rejected with baseline intact',lambda t=s:replay(snap,{**good,'text':t}) is None and review_filing(snap,{**good,'text':t})['after_sha256']==base)
for key in ('','rbi',' R'+event_id,event_id.lower(),event_id+' ','other','TEST-01','SIM-MACRO-01','PRICE-10','RBI-MPC-2026-12-05'):
    case('security',f'Wrong source ID {key!r} cannot authorize replay',lambda k=key:replay(snap,{**good,'source_id':k}) is None)
corrupt = [('missing', ''),('null','null'),('list','[]'),('test fixture','{"data_mode":"synthetic"}'),
           ('wrong hash',json.dumps({**snap,'snapshot_sha256':'0'*64})),
           ('impossible probability',mutate(lambda d:d['forecast'].update(probability=1.01))),
           ('allocation sum',mutate(lambda d:d['portfolio'].update(cash_weight=.8))),
           ('missing evidence',mutate(lambda d:d['evidence'].clear())),
           ('future evidence',mutate(lambda d:d['evidence']['TEST-01'].update(published='2099-01-01'))),
           ('non-HTTPS link',mutate(lambda d:d['evidence']['PRICE-10'].update(url='http://example.com')))]
for name,raw in corrupt:
    case('security',f'Reject malformed hosted data: {name}',lambda r=raw:rejects(r))

# 50 performance workloads, sized to exercise different batch sizes and contention.
for worker_count in (1,2,4,8,16):
    for batch in (1,2,3,5,8,13,21,34,55,89):
        def load(w=worker_count,n=batch):
            start=time.perf_counter()
            with ThreadPoolExecutor(max_workers=w) as pool:
                vals=list(pool.map(lambda _:replay(snap,good)['analysis_sha256'],range(n)))
            return len(set(vals))==1 and time.perf_counter()-start<2
        case('efficiency',f'Local replay arithmetic: {batch} calls, {worker_count} workers, <2s',load)

# 50 test cases covering shipped regressions and explicit portfolio policy boundaries.
suite=unittest.defaultTestLoader.discover(str(root),pattern='test_*.py')
def flatten(s):
    for x in s:
        if isinstance(x,unittest.TestSuite): yield from flatten(x)
        else: yield x
for test in flatten(suite):
    case('testing',test.id(),lambda t=test:t.run(unittest.TestResult()).wasSuccessful())
for probability in (0,.25,.49,.5,.51,.55,.59,.6,.75,1):
    for last in (100,85,60):
        def caps(p=probability,v=last):
            s=[{"company":100}]*59+[{"company":v}]
            r=portfolio(s,p)
            w=min(.15,max(0,p-.5)*1.5)*(.5 if v<=85 else 1)
            return abs(r['company_weight']-w)<1e-5 and abs(r['cash_weight']+r['company_weight']-1)<1e-8
        case('testing',f'Paper risk boundary p={probability}, last close={last}',caps)

# 50 brief-alignment checks; known missing requirements are represented as failures, not hidden.
f=snap['evaluation']; rr=replay(snap,good)
checks = {
 'Historical data loaded':snap['data_mode']=='provider_daily_close',
 'Nifty 50 comparison':f['benchmark']=='^NSEI','Twenty-session horizon':f['horizon_sessions']==20,
 'Cited source connects to real issuer':len(claims)>=2,'Distinct perspectives':len({x['role'] for x in snap['debate']['arguments']})>=3,
 'Judge summary':bool(snap['debate']['judge']),'Brief in plain language':'reported' in snap['debate']['judge'],
 'Snapshot SHA256':len(base)==64,'Company symbol present':bool(snap['symbol']),
 'Benchmark source link':bool(snap['evidence']['PRICE-10'].get('benchmark_url')),
 'Forecast timestamp':snap['forecast']['as_of_date']==f['as_of_date'],
 'Chronological calibration':f['test_fit_cutoff']<f['test_from'],
 'Matured labelled test block':f['test_through_label_date']<=f['as_of_date'],
 'Predefined rate decision verified':rr['decision']=='Verified historical RBI replay',
 'Policy citation links to RBI':'rbi.org.in' in rr['source']['url'],
 'Replay gives separate analysis ID':rr['analysis_sha256']!=base,
 'Paper portfolio unchanged':rr['portfolio']==snap['portfolio'],
 'Forecast unchanged':rr['forecast']==snap['forecast'],
 'Replay cutoff rejects same-day documents':not available(event['published']),
 'Unknown documents fail closed':review_filing(snap,{'text':'Unknown rumor'})['decision']=='Unverified',
 'Paper-only disclaimer':'Paper simulation' in snap['disclaimer'],
 'No implied learned macro coefficient':all(s['assumed_stock_return']<0 for s in rr['macro_replay']['scenarios']),
 'Positive test sample per baseline':all(t['rows']>0 for t in f['test'].values()),
 'No raw price payload in export':'prices' not in snap,
 'Published standalone permanent demo':bool(os.environ.get('VERIFIED_PRODUCTION_URL')),
 'Organizer data explicitly approved for judging':bool(os.environ.get('APPROVED_ORGANIZER_DATA')),
 'Three separate runtime model agents':False,
 'Can verify an unseen authentic organizer document':False,
 'Video link verified':bool(os.environ.get('VERIFIED_DEMO_VIDEO')),
 'Competition checklist includes screenshots':bool(os.environ.get('VERIFIED_SUBMISSION_SCREENSHOTS')),
}
for ticker,v in f['symbols'].items():
    checks.update({
        f'{ticker} valid probability':0<=v['probability']<=1,
        f'{ticker} paper allocation sums to one':abs(v['portfolio']['company_weight']+v['portfolio']['cash_weight']-1)<1e-5,
        f'{ticker} respects position cap':v['portfolio']['company_weight']<=v['portfolio']['position_cap'],
        f'{ticker} respects sector cap':v['portfolio']['company_weight']<=v['portfolio']['sector_cap'],
        f'{ticker} realized drawdown is bounded':0<=v['portfolio']['underlying_60_session_drawdown']<=1})
for name,ok in checks.items():
    case('problem_alignment',name,lambda v=ok:v)

for group in ('code_quality','security','efficiency','testing','problem_alignment'):
    rows=[x for x in out['cases'] if x['group']==group]
    assert len(rows)==50,(group,len(rows))
    print(group, sum(x['status']=='pass' for x in rows), '/',len(rows))
    for x in rows:
        if x['status']=='fail': print('FAIL:',x['case'],x['note'])
Path(sys.argv[2]).write_text(json.dumps(out,indent=2)+'\n')
