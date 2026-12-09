"""Run with python3 app.py; stdlib only."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from desk import baseline, review, FIXTURE_SHOCKS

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
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)
    def do_GET(self):
        if self.path == "/api/export":
            return self.send(200,ACTIVE if ACTIVE is not None else baseline())
        if self.path == "/api/fixture":
            if ACTIVE is not None:
                return self.send(404,{"error":"Synthetic replay is disabled in provider-price mode."})
            return self.send(200,{"source_id":"SIM-MACRO-01",**FIXTURE_SHOCKS["SIM-MACRO-01"]})
        assets={"/":("index.html","text/html"),"/desk.js":("desk.js","text/javascript"),"/desk.css":("desk.css","text/css")}
        if self.path in assets:
            path,typ=assets[self.path]
            return self.send(200,(HERE/path).read_bytes(),typ+"; charset=utf-8")
        self.send(404,{"error":"Not found"})
    def do_POST(self):
        if self.path != "/api/review":
            return self.send(404,{"error":"Not found"})
        if self.headers.get_content_type() != "application/json":
            return self.send(415,{"error":"Expected JSON"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=22000:
                return self.send(413,{"error":"Body too large or empty"})
            item=json.loads(self.rfile.read(n))
            if ACTIVE is not None:
                if not isinstance(item,dict) or not isinstance(item.get('text'),str) or not 1<=len(item['text'].strip())<=4000:
                    raise ValueError("Invalid item")
                return self.send(200,dict(decision="Unverified",reason="External claims have no verified source in this price-only build.",
                    forecast=ACTIVE["forecast"],portfolio=ACTIVE["portfolio"],scenario=None,
                    before_sha256=ACTIVE["snapshot_sha256"],after_sha256=ACTIVE["snapshot_sha256"]))
            return self.send(200,review(item))
        except (ValueError, UnicodeError):
            return self.send(400,{"error":"Provide valid JSON containing non-empty text and an optional source ID."})

if __name__=="__main__":
    if os.environ.get("NSE_PRICE_FILE"):
        from market import snapshot
        ACTIVE=snapshot(os.environ["NSE_PRICE_FILE"])
    host=os.environ.get("HOST","127.0.0.1")
    port=int(os.environ.get("PORT","8000"))
    print(f"Evidence Desk: http://{host}:{port}",flush=True)
    ThreadingHTTPServer((host,port),App).serve_forever()
