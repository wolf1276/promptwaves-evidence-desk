"""Cited historical macro replay, separate from the frozen forecast."""
from datetime import date
from desk import digest

EVENTS={
    'RBI-MPC-2026-12-04':{
        'published':'2026-12-04','url':'https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64116',
        'locator':'Monetary Policy Decisions, paragraph 10',
        'publisher':'Reserve Bank of India',
        'passage':'the MPC voted to increase the policy repo rate by 50 basis points to 6.00 per cent.',
        'text':'The RBI Monetary Policy Committee raised the policy repo rate by 50 basis points to 6.00%.',
        'change_bp':50,'repo_pct':6.00,
    }
}

def available(as_of):
    return {key:e for key,e in EVENTS.items() if date.fromisoformat(e['published'])<date.fromisoformat(as_of)}

def replay(snapshot,item):
    source_id=item.get('source_id') if isinstance(item,dict) else None
    if not isinstance(source_id,str):
        return None
    event=available(snapshot['forecast']['as_of_date']).get(source_id)
    if event is None or item.get('text')!=event['text']:
        return None
    weight=snapshot['portfolio']['company_weight']
    alternatives=(-.02,-.05,-.08)
    # These standardized examples are explicitly hypothetical. No causal beta, rate-to-
    # stock mapping, trade recommendation or learned return is inferred from one event.
    scenarios=[{'assumed_stock_return':s,'current_paper_return':round(s*weight,6),
                'example_10pct_exposure_return':round(s*.1,6)} for s in alternatives]
    after={'kind':'historical_rate_shock_replay','source_id':source_id,'source':event,'scenarios':scenarios}
    h=snapshot['snapshot_sha256']
    return {'decision':'Verified historical RBI replay',
            'reason':'The claim matches the dated RBI decision. Only the illustrative stress view updates.',
            'source':{**event,'id':source_id},'forecast':snapshot['forecast'],'portfolio':snapshot['portfolio'],
            'before_sha256':h,'after_sha256':h,'analysis_sha256':digest({'baseline':h,'overlay':after}),
            'scenario':None,'macro_replay':after}
