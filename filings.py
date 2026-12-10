"""Dated issuer evidence, kept outside the numeric model until validated."""
from bisect import bisect_right
from datetime import date
from statistics import mean

RIL='https://www.ril.com/sites/default/files/2026-10/SE_30102026_MR.pdf'
TCS='https://www.tcs.com/who-we-are/newsroom/press-release/tcs-financial-results-q2-fy-2027'
INFY='https://www.infosys.com/investors/documents/exchange-filings/2026/outcome-board-meeting23oct2026.pdf'
RIL_ARCHIVE='https://www.ril.com/investors/financial-reporting'
# These are company-reported facts, not independent estimates or consensus surprises.
ROWS=(
    ('RIL-Q2-REVENUE','RELIANCE.NS','2026-10-30',RIL+'#page=2','Consolidated results table, Gross Revenue',
     'Reliance reported Q2 FY27 consolidated gross revenue of ₹362,268 crore, up 27.8% year over year.','Bull · growth'),
    ('RIL-Q2-RETAIL','RELIANCE.NS','2026-10-30',RIL+'#page=3','Quarterly Performance, Retail EBITDA',
     'Reliance Retail EBITDA fell 8.6% year over year to ₹6,228 crore in Q2 FY27.','Bear · retail pressure'),
    ('TCS-Q2-REVENUE','TCS.NS','2026-10-08',TCS,'Highlights of the Quarter Ended September 30, 2026, Revenue',
     'TCS reported Q2 FY27 revenue of $7,642 million, up 2.4% year over year in USD.','Bull · growth'),
    ('TCS-Q2-MARGIN','TCS.NS','2026-10-08',TCS,'Highlights of the Quarter Ended September 30, 2026, Operating Margin',
     'TCS reported a 24.0% operating margin for Q2 FY27.','Analyst · operating margin'),
    ('INFY-Q2-REVENUE','INFY.NS','2026-10-23',INFY+'#page=33','IFRS USD earnings release, opening paragraph',
     'Infosys reported Q2 FY27 revenue of $5,145 million and 1.5% year-over-year growth in constant currency.','Bull · growth'),
    ('INFY-Q2-MARGIN','INFY.NS','2026-10-23',INFY+'#page=6','Consolidated Financial Data, Operating margin',
     'Infosys reported a Q2 FY27 operating margin of 21.0%, unchanged year over year.','Analyst · flat margin'),
)
RIL_RELEASES=('2024-07-19','2024-10-14','2025-01-16','2025-04-25','2025-07-18','2025-10-17',
              '2026-01-16','2026-04-24','2026-07-17','2026-10-30')

def evidence_for(symbol, as_of):
    cutoff=date.fromisoformat(as_of)
    # Date-only disclosure metadata: only use from a strictly later trading session.
    return {key:dict(published=published,url=url,locator=loc,excerpt=text,role=role,kind='issuer_filing',symbol=ticker)
            for key,ticker,published,url,loc,text,role in ROWS
            if ticker==symbol and date.fromisoformat(published)<cutoff}

def review_filing(snapshot, item):
    text = item.get('text') if isinstance(item, dict) else None
    source_id = item.get('source_id', '') if isinstance(item, dict) else None
    if (
        not isinstance(text, str)
        or not 1 <= len(text.strip()) <= 4000
        or not isinstance(source_id, str)
        or len(source_id) > 80
    ):
        raise ValueError('Invalid item')
    source = snapshot['evidence'].get(source_id)
    is_filing = bool(source and source.get('kind') == 'issuer_filing')
    exact = bool(is_filing and text == source['excerpt'])
    if exact:
        reason = (
            'The document ID and exact recorded claim match a dated issuer source. '
            'This gives context, not a new model signal.'
        )
    elif is_filing:
        reason = (
            f'Numeric/text mismatch against recorded primary source {source_id}. '
            'The altered claim was refused and excluded from calculations.'
        )
    else:
        reason = 'Unrecognized or unverified source ID. The claim was refused and excluded.'
    return dict(
        decision='Matched issuer evidence' if exact else 'Unverified',
        reason=reason,
        source={**source, 'id': source_id} if exact else None,
        forecast=snapshot['forecast'],
        portfolio=snapshot['portfolio'],
        scenario=None,
        before_sha256=snapshot['snapshot_sha256'],
        after_sha256=snapshot['snapshot_sha256'],
    )

def release_audit(prices, benchmark, dates=RIL_RELEASES, horizon=20):
    common=sorted(prices.keys() & benchmark.keys())
    rows=[]
    for pub in sorted(set(dates)):
        start=bisect_right(common,pub)
        end=start+horizon
        if end>=len(common):
            continue
        a,b=common[start],common[end]
        excess=prices[b]/prices[a]-benchmark[b]/benchmark[a]
        rows.append(dict(published=pub,origin=a,label_date=b,beat_index=(excess>0)))
    return dict(source=RIL_ARCHIVE,count=len(rows),outperformed=sum(x['beat_index'] for x in rows),
                rows=rows,status='Diagnostic only: one issuer, too few independent events to train or validate a filings model.')
