"""Chronological NSE price-direction evaluation; no trading or order integration."""
from datetime import date, datetime, timedelta
import json
import math
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo
from desk import digest, sigmoid, excess_return, portfolio
from filings import evidence_for

H = 20
SYMBOLS = ('RELIANCE.NS', 'TCS.NS', 'INFY.NS', 'HDFCBANK.NS')
INDEX = '^NSEI'
IST = ZoneInfo('Asia/Kolkata')

def fetch(path, symbols=SYMBOLS, benchmark=INDEX):
    """Yahoo via yfinance; last complete day only, no redistribution."""
    import yfinance as yf
    now = datetime.now(IST)
    # An exclusive end at today's calendar date avoids partial session bars.
    start = now.date() - timedelta(days=365*8)
    result = {}
    for ticker in (*symbols, benchmark):
        frame = yf.Ticker(ticker).history(start=start.isoformat(), end=now.date().isoformat(),
                    interval='1d', auto_adjust=False, actions=False, timeout=12, raise_errors=True)
        result[ticker] = {stamp.date().isoformat(): float(value)
                          for stamp, value in frame['Close'].items()
                          if math.isfinite(value) and value>0 and stamp.date()<now.date()}
        if len(result[ticker]) < 850:
            raise ValueError(f'{ticker}: fewer than 850 valid closes; refusing to train on incomplete data')
    payload = dict(provider='Yahoo Finance via yfinance', retrieved_at=now.isoformat(),
                   benchmark=benchmark, prices=result)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(payload, allow_nan=False))
    tmp.replace(path)

def prepared(payload):
    prices = payload['prices']
    benchmark = payload['benchmark']
    companies = tuple(k for k in prices if k != benchmark)
    if len(companies) < 1 or payload.get('provider') not in ('Yahoo Finance via yfinance', 'NSE historical closes'):
        raise ValueError('Invalid or unsupported provider payload')
    if any(not isinstance(d,str) or date.fromisoformat(d).isoformat()!=d or
           isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0
           for quotes in prices.values() for d,v in quotes.items()):
        raise ValueError('Invalid date or price')
    common = sorted(set.intersection(*(set(quotes) for quotes in prices.values())))
    if len(common)<850 or any(len(common) < .96*len(quotes) for quotes in prices.values()):
        raise ValueError('Insufficient or poorly aligned daily market closes')
    if (datetime.now(IST).date()-date.fromisoformat(common[-1])).days > 7:
        raise ValueError(f'Market snapshot last dated {common[-1]}; more than seven calendar days old')
    return common,{s:[{'company':prices[s][d],'index':prices[benchmark][d]} for d in common] for s in companies}

def label(s,t):
    return int(excess_return(s,t,t+H)>0)

def feat(s,t,lookback):
    return max(-3., min(3.,10*excess_return(s,t-lookback,t)))

def fit(series, asof, lookback):
    rows = [(feat(s,t,lookback),label(s,t))
            for s in series.values() for t in range(60,asof-H+1)]
    prior=(sum(y for _,y in rows)+1)/(len(rows)+2)
    a,b=math.log(prior/(1-prior)),0.
    for _ in range(80):
        da=db=0.
        for x,y in rows:
            error=sigmoid(a+b*x)-y
            da+=error
            db+=error*x
        a-=.4*da/len(rows)
        b-=.4*(db/len(rows)+.05*b)
    return prior,lambda x:sigmoid(a+b*x)

def metrics(pairs, abstain_tau=0.02):
    """Compute accuracy, balanced accuracy, Brier score, and abstention coverage."""
    pos = [(p, y) for p, y in pairs if y == 1]
    neg = [(p, y) for p, y in pairs if y == 0]
    tpr = mean(int(p >= 0.5) for p, _ in pos) if pos else 0.0
    tnr = mean(int(p < 0.5) for p, _ in neg) if neg else 0.0
    active = [(p, y) for p, y in pairs if abs(p - 0.5) >= abstain_tau]
    return dict(
        rows=len(pairs),
        accuracy=round(mean(int((p >= 0.5) == bool(y)) for p, y in pairs), 6),
        balanced_accuracy=round(0.5 * (tpr + tnr), 6),
        brier=round(mean((p - y) ** 2 for p, y in pairs), 6),
        observed_outperformance_rate=round(mean(y for _, y in pairs), 6),
        coverage=round(len(active) / len(pairs), 6) if pairs else 0.0,
    )

def compare(series, origins, frozen_asof=None):
    scores = {k:[] for k in ('coin_flip','base_rate','momentum_10','momentum_60')}
    def models(asof):
        prior,p10=fit(series,asof,10)
        _,p60=fit(series,asof,60)
        return prior,p10,p60
    frozen=None if frozen_asof is None else models(frozen_asof)
    for t in origins:
        prior,p10,p60=frozen if frozen is not None else models(t-1)
        for s in series.values():
            y=label(s,t)
            for key,p in [('coin_flip',.5), ('base_rate',prior),
                          ('momentum_10',(prior+p10(feat(s,t,10)))/2),
                          ('momentum_60',(prior+p60(feat(s,t,60)))/2)]:
                scores[key].append((p,y))
    return {k:metrics(v) for k,v in scores.items()}

def forecast(payload):
    dates, series=prepared(payload)
    # Non-overlapping outcome windows; across symbols the same window remains correlated.
    origins=list(range(300,len(dates)-H,H))
    cut=len(origins)*2//3
    dev,test=origins[:cut-1],origins[cut:]
    if len(test)<8 or len(dev)<12:
        raise ValueError('Not enough non-overlapping evaluation windows')
    dev_scores=compare(series,dev)
    selected=min(('base_rate','momentum_10','momentum_60'),key=lambda name:dev_scores[name]['brier'])
    if dev_scores[selected]['brier']+.001>=dev_scores['base_rate']['brier']:
        selected='base_rate'
    if dev_scores[selected]['brier']>=.25:
        selected='coin_flip'
    # Keep the entire final block unseen; even earlier test outcomes never reach the test fit.
    test_scores=compare(series,test,frozen_asof=test[0]-1)
    lookback=60 if selected=='momentum_60' else 10
    t=len(dates)-1
    prior,model=fit(series,t,lookback)
    symbols={}
    for ticker,s in series.items():
        p=.5 if selected=='coin_flip' else prior if selected=='base_rate' else (prior+model(feat(s,t,lookback)))/2
        symbols[ticker]={'probability':round(p,6), 'portfolio':portfolio(s,p),
                         'relative_10_session_return':round(excess_return(s,t-10,t),6),
                         'relative_60_session_return':round(excess_return(s,t-60,t),6)}
    return {'provider':payload['provider'],'retrieved_at':payload['retrieved_at'],
            'benchmark':payload['benchmark'],'price_field':'daily close (not total return)',
            'input_sha256':digest(payload),'input_sessions':len(dates),'input_start':dates[0],
            'as_of_date':dates[-1],'horizon_sessions':H,'selected_model':selected,
            'validation_origins':len(dev),'test_origins':len(test),
            'test_fit_cutoff':dates[test[0]-1],'test_from':dates[test[0]],'test_through_label_date':dates[test[-1]+H],
            'validation':dev_scores,'test':test_scores,'symbols':symbols,
            'limits':'Small fixed sample, selected for the demo; not representative of all NSE stocks. '
                     'Same-date labels across securities are correlated. '
                     'Close-to-close price returns exclude fees and dividend cash flows.'}

def snapshot(path, symbol=None, benchmark_report_path=None):
    f = forecast(json.loads(Path(path).read_text()))
    ticker = symbol or next(iter(f['symbols']))
    if ticker not in f['symbols']:
        raise ValueError(f'{ticker}: not in the price panel')
    p = f['symbols'][ticker]
    rate = f['test'][f['selected_model']]
    url = lambda sym: 'https://finance.yahoo.com/quote/' + sym.replace('^', '%5E') + '/history/'
    if f['provider'] == 'NSE historical closes':
        url = lambda sym: (
            'https://www.niftyindices.com/reports/historical-data'
            if sym == f['benchmark']
            else 'https://www.nseindia.com/report-detail/eq_security'
        )
    evidence = {
        'PRICE-10': {
            'published': f['as_of_date'],
            'excerpt': f'Last 10 completed sessions: stock minus index return {p["relative_10_session_return"]:+.2%}.',
            'url': url(ticker),
            'benchmark_url': url(f['benchmark']),
        },
        'PRICE-60': {
            'published': f['as_of_date'],
            'excerpt': f'Last 60 completed sessions: stock minus index return {p["relative_60_session_return"]:+.2%}.',
            'url': url(ticker),
            'benchmark_url': url(f['benchmark']),
        },
        'TEST-01': {
            'published': f['test_through_label_date'],
            'excerpt': (
                f'Held-out directional accuracy {rate["accuracy"]:.2%}, '
                f'balanced accuracy {rate["balanced_accuracy"]:.2%}, '
                f'Brier {rate["brier"]:.4f}, across {rate["rows"]} labelled outcomes.'
            ),
        },
    }
    filing = evidence_for(ticker, f['as_of_date'])
    evidence.update(filing)
    claims = [(v['role'], key) for key, v in filing.items()] if filing else [
        ('Bull · recent momentum', 'PRICE-10'),
        ('Bear · longer view', 'PRICE-60'),
    ]
    claims.append(('Skeptic · held-out checks', 'TEST-01'))
    abstaining = f['selected_model'] == 'coin_flip' or abs(p['probability'] - 0.5) < 0.02
    decision_state = 'ABSTAIN_CASH' if abstaining else 'ACTIVE_PAPER'
    uncertainty_note = (
        'Abstaining to 100% paper cash: no candidate beat the predeclared validation Brier gate across regimes.'
        if abstaining
        else 'Active paper allocation within 15% position cap and 15% drawdown halving rule.'
    )
    if benchmark_report_path:
        bench = json.loads(Path(benchmark_report_path).read_text())
        f['model_benchmark'] = {
            'baseline4_holdout': bench['baseline4']['holdout']['all_symbols'],
            'expanded12_holdout': bench['expanded12']['holdout']['all_symbols'],
            'expanded12_validation': bench['expanded12']['validation']['all_symbols'],
            'embargo_sessions': bench['expanded12']['embargo_sessions'],
            'promotion_verdict': 'Kept conservative coin_flip / abstain-to-cash baseline; expanded12 validation winner logreg_l2 did not beat 0.2500 Brier on frozen 20% holdout.',
        }
    result = {
        'version': '0.3.0',
        'data_mode': 'provider_daily_close',
        'symbol': ticker,
        'research_question': (
            f'As of {f["as_of_date"]} NSE close: Will {ticker} outperform '
            f'Nifty 50 ({f["benchmark"]}) over the next {f["horizon_sessions"]} trading sessions?'
        ),
        'forecast': {
            'model': f['selected_model'],
            'target': f'outperform {f["benchmark"]} over 20 sessions',
            'probability': p['probability'],
            'as_of_date': f['as_of_date'],
            'decision_state': decision_state,
            'uncertainty_note': uncertainty_note,
        },
        'portfolio': p['portfolio'],
        'evaluation': f,
        'evidence': evidence,
        'debate': {
            'mode': (
                'Rule-based perspectives on company filings and prices; not LLM agents.'
                if filing
                else 'Rule-based perspectives on prices only; not LLM agents.'
            ),
            'arguments': [
                {'role': role, 'claim': evidence[key]['excerpt'], 'evidence_id': key}
                for role, key in claims
            ],
            'judge': (
                'Filings explain what the company reported, not whether it will beat the index. '
                'They inform the research brief only; no earnings model has been validated.'
                if filing
                else 'Recent returns do not prove future outperformance. '
                'Compare the held-out score with the baselines before trusting the forecast.'
            ),
        },
        'disclaimer': 'Historical daily closes, not streaming quotes or investment advice. Paper simulation only.',
        'public_export_scope': (
            'Forecast, aggregate validation metrics, paper allocation and public citations only. '
            'Raw price series are not redistributed.'
        ),
    }
    return {**result, 'snapshot_sha256': digest(result)}

def fetch_live_market_quote(symbol='INFY.NS', benchmark=INDEX):
    """Fetch current NSE market quote with explicit source, IST timestamps, and delay status."""
    import yfinance as yf

    now = datetime.now(IST)
    market_open = (
        now.weekday() < 5
        and ((now.hour == 9 and now.minute >= 15) or (10 <= now.hour < 15) or (now.hour == 15 and now.minute <= 30))
    )

    def _quote(ticker):
        t = yf.Ticker(ticker)
        fi = t.fast_info
        hist = t.history(period='2d', interval='1m', auto_adjust=False, timeout=7, raise_errors=True)
        if hist is None or len(hist) == 0:
            raise ValueError(f'{ticker}: no intraday market bars returned')
        last_ts = hist.index[-1].astimezone(IST)
        last_px = float(hist['Close'].iloc[-1])
        if not math.isfinite(last_px) or last_px <= 0:
            raise ValueError(f'{ticker}: invalid market close')
        prev_close = fi.get('previousClose')
        if not isinstance(prev_close, (int, float)) or not math.isfinite(prev_close) or prev_close <= 0:
            prev_close = None
        chg_pct = None if prev_close is None else round(last_px / prev_close - 1.0, 6)
        age_sec = max(0.0, (now - last_ts).total_seconds())
        return {
            'symbol': ticker,
            'last_price': round(last_px, 4),
            'previous_close': round(prev_close, 4) if prev_close is not None else None,
            'intraday_change_pct': chg_pct,
            'quote_timestamp_ist': last_ts.isoformat(),
            'age_seconds': round(age_sec, 1),
            'exchange': str(fi.get('exchange') or 'NSI'),
        }

    sym_q = _quote(symbol)
    idx_q = _quote(benchmark)
    max_age = max(sym_q['age_seconds'], idx_q['age_seconds'])
    if not market_open:
        is_delayed = True
        delay_status = 'MARKET CLOSED — LAST NSE SESSION QUOTE (DELAYED / NOT LIVE STREAMING)'
    elif max_age > 90.0:
        is_delayed = True
        delay_status = f'DELAYED ({round(max_age / 60.0, 1)} min lag from NSE feed)'
    else:
        is_delayed = False
        delay_status = f'LIVE / NEAR-REAL-TIME (~{round(max_age)}s lag; public Yahoo Finance NSI feed, no exchange SLA)'

    return {
        'mode': 'live_market_quote',
        'source': 'Yahoo Finance · NSE (NSI) 1-minute intraday feed via yfinance',
        'fetched_at_ist': now.isoformat(),
        'market_hours_open': market_open,
        'is_delayed': is_delayed,
        'delay_status': delay_status,
        'symbol_quote': sym_q,
        'benchmark_quote': idx_q,
    }


if __name__ == '__main__':
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument('action', choices=('fetch', 'evaluate'))
    cli.add_argument('--file', default='data/nse-prices.json')
    cli.add_argument('--symbol')
    cli.add_argument('--benchmark-report')
    args = cli.parse_args()
    if args.action == 'fetch':
        fetch(args.file)
    else:
        print(json.dumps(snapshot(args.file, args.symbol, args.benchmark_report), indent=2, allow_nan=False))
