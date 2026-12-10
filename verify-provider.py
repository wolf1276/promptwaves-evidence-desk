"""Compare public market observations directly against Yahoo chart response rows."""
import json
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import quote
import requests

base = 'https://strata-promptwaves.vercel.app'
results=[]
for symbol in ('INFY.NS','TCS.NS'):
    with urlopen(base+'/api/live-quote?symbol='+symbol, timeout=40) as response:
        desk=json.load(response)
    assert desk['enabled'], desk
    for observation in (desk['symbol_quote'], desk.get('benchmark_quote')):
        if not observation:
            continue
        ticker=observation['symbol']
        url='https://query1.finance.yahoo.com/v8/finance/chart/'+quote(ticker,safe='')+'?interval=1m&range=5d'
        response=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=20)
        response.raise_for_status()
        raw=response.json()
        Path('exports/release/provider-'+ticker.replace('^','')+'.json').write_text(json.dumps(raw))
        chart=raw['chart']['result'][0]
        stamp=int(datetime.fromisoformat(observation['quote_timestamp_ist']).timestamp())
        index=chart['timestamp'].index(stamp)
        close=chart['indicators']['quote'][0]['close'][index]
        assert abs(close-observation['last_price']) < .00001, (close, observation)
        results.append(dict(symbol=ticker,price=close,timestamp_ist=observation['quote_timestamp_ist'],provider_url=url,status='pass'))
Path('exports/release/provider-verification.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
