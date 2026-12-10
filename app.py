"""Run with python3 app.py; stdlib only."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from market_view import quote_view
from market import SYMBOLS
from judge import approved_sources, review_evidence
from desk import baseline, review, FIXTURE_SHOCKS
from shock_replay import available, surprise

ACTIVE = None

HERE = Path(__file__).resolve().parent
class App(BaseHTTPRequestHandler):
    def send(self, status, payload, typ="application/json; charset=utf-8"):
        if isinstance(payload,dict):
            payload=json.dumps(payload,allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",typ)
        self.send_header("Content-Length",str(len(payload)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)
    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path == "/api/export":
            return self.send(200,ACTIVE if ACTIVE is not None else baseline())
        if self.path == "/api/rbi-replay":
            options=available(ACTIVE['forecast']['as_of_date']) if ACTIVE else {}
            key=next(iter(options),None)
            return self.send(200,{'source_id':key,**options[key]}) if key else self.send(404,{'error':'No dated RBI replay for this snapshot.'})
        if self.path == "/api/fixture":
            if ACTIVE is not None:
                return self.send(404,{"error":"Synthetic replay is disabled in provider-price mode."})
            return self.send(200,{"source_id":"SIM-MACRO-01",**FIXTURE_SHOCKS["SIM-MACRO-01"]})
        if parsed.path == "/api/live-quote":
            symbol = parse_qs(parsed.query).get("symbol", [(ACTIVE or {}).get("symbol", "INFY.NS")])[0]
            return self.send(*quote_view(symbol, ACTIVE))
        if parsed.path == "/api/evidence":
            symbol = parse_qs(parsed.query).get("symbol", [(ACTIVE or {}).get("symbol", "INFY.NS")])[0]
            if symbol not in SYMBOLS and symbol != (ACTIVE or {}).get("symbol"):
                return self.send(404, {"error": "Unsupported ticker"})
            return self.send(200, {"symbol": symbol, "sources": approved_sources(symbol)})
        if parsed.path == "/api/evaluation":
            return self.send(200, (HERE / "research/pit/outer_evaluation.json").read_bytes())
        assets = {
            "/": ("landing.html", "text/html"),
            "/desk": ("index.html", "text/html"),
            "/index.html": ("index.html", "text/html"),
            "/landing.css": ("landing.css", "text/css"),
            "/orbit-layout.css": ("orbit-layout.css", "text/css"),
            "/desk-api.js": ("desk-api.js", "text/javascript"),
            "/desk-model.js": ("desk-model.js", "text/javascript"),
            "/desk.js": ("desk.js", "text/javascript"),
            "/desk.css": ("desk.css", "text/css"),
            "/strata-logo.png": ("strata-logo.png", "image/png"),
        }
        for font in ("poppins-300.woff2","poppins-400.woff2","poppins-500.woff2","geist-mono.woff2"):
            assets["/landing-fonts/"+font]=("landing-fonts/"+font,"font/woff2")
        if parsed.path in assets:
            path,typ=assets[parsed.path]
            return self.send(200,(HERE/path).read_bytes(),typ+"; charset=utf-8" if typ.startswith("text/") else typ)
        self.send(404,{"error":"Not found"})
    def do_POST(self):
        if self.path not in ("/api/review", "/api/shock"):
            return self.send(404,{"error":"Not found"})
        if self.headers.get_content_type() != "application/json":
            return self.send(415,{"error":"Expected JSON"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=22000:
                return self.send(413,{"error":"Body too large or empty"})
            item=json.loads(self.rfile.read(n))
            if self.path == "/api/shock":
                if ACTIVE is None:
                    return self.send(503, {"error": "Validated baseline unavailable."})
                return self.send(200, surprise(ACTIVE, item))
            if ACTIVE is not None:
                return self.send(200,review_evidence(ACTIVE,item))
            return self.send(200,review(item))
        except (ValueError, UnicodeError) as error:
            return self.send(400,{"error":str(error)})

if __name__=="__main__":
    if os.environ.get("STRATA_SNAPSHOT_FILE"):
        from release_snapshot import read_snapshot
        ACTIVE = read_snapshot(Path(os.environ["STRATA_SNAPSHOT_FILE"]).read_text())
    elif os.environ.get("NSE_PRICE_FILE"):
        from market import snapshot
        ACTIVE=snapshot(os.environ["NSE_PRICE_FILE"],os.environ.get("NSE_SYMBOL"))
    host=os.environ.get("HOST","127.0.0.1")
    port=int(os.environ.get("PORT","8000"))
    print(f"Strata: http://{host}:{port}",flush=True)
    ThreadingHTTPServer((host,port),App).serve_forever()
