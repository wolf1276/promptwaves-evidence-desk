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


def surprise(snapshot, item):
    """Mechanical, user-parameterized hypothetical overlay; never a verified event."""
    import math
    from market import INDEX, SYMBOLS

    if not isinstance(item, dict):
        raise ValueError('Provide a scenario object.')
    description = item.get('description')
    target = item.get('target')
    direction = item.get('direction')
    magnitude = item.get('magnitude_pct')
    horizon = item.get('horizon_sessions')
    if not isinstance(description, str) or not 3 <= len(description.strip()) <= 1000:
        raise ValueError('Describe the hypothetical shock in 3–1000 characters.')
    if target not in (*SYMBOLS, INDEX):
        raise ValueError('Select an affected supported ticker or Nifty benchmark.')
    if direction not in ('up', 'down'):
        raise ValueError('Explicit up or down direction is required; no direction is inferred.')
    if type(magnitude) not in (int, float) or not math.isfinite(magnitude) or not 0 < magnitude <= 100:
        raise ValueError('Explicit magnitude must be greater than 0 and at most 100 percent.')
    if type(horizon) is not int or not 1 <= horizon <= 252:
        raise ValueError('Explicit horizon must be 1–252 trading sessions.')
    move = magnitude / 100 * (1 if direction == 'up' else -1)
    stock_move = move if target == snapshot['symbol'] else 0
    benchmark_move = move if target == INDEX else 0
    weight = snapshot['portfolio']['company_weight']
    assumptions = [
        'User-specified cumulative price move over the stated horizon; not a prediction or verified event.',
        'All other tickers, benchmark prices and cash returns are held flat; no causal spillover is inferred.',
        'Paper impact = frozen company weight × assumed company return; costs and dividends excluded.',
        'Frozen 20-session probability is not recalibrated for this scenario or horizon.',
    ]
    scenario = dict(kind='hypothetical_surprise_shock', hypothetical=True,
                    description=description.strip(), target=target, direction=direction,
                    magnitude_pct=magnitude, horizon_sessions=horizon, assumptions=assumptions,
                    baseline=dict(company_return=0, benchmark_return=0, paper_return=0),
                    scenario=dict(company_return=stock_move, benchmark_return=benchmark_move,
                                  relative_return=stock_move-benchmark_move,
                                  paper_return=round(weight*stock_move, 8)),
                    decision='No change',
                    reason='A hypothetical price assumption does not pass the frozen model promotion gate. Keep the validated paper allocation.',
                    unchanged=['Frozen forecast', 'Source records', 'Paper portfolio state'],
                    forecast=snapshot['forecast'], portfolio=snapshot['portfolio'],
                    before_sha256=snapshot['snapshot_sha256'], after_sha256=snapshot['snapshot_sha256'])
    scenario['analysis_sha256'] = digest(scenario)
    return scenario
