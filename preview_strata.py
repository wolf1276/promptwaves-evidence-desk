"""Serve the Vercel build and its actual API handler on localhost."""
import os
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

if os.environ.get("STRATA_SNAPSHOT_FILE"):
    os.environ["EVIDENCE_DESK_SNAPSHOT"] = Path(os.environ["STRATA_SNAPSHOT_FILE"]).read_text()

from api.index import handler


class Preview(handler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            return super().do_GET()
        if path in ("/", "/desk"):
            path = "/index.html" if path == "/" else "/desk.html"
        types = {".html": "text/html", ".css": "text/css", ".js": "text/javascript",
                 ".png": "image/png", ".woff2": "font/woff2"}
        file = Path("public").resolve() / path.lstrip("/")
        if not file.resolve().is_relative_to(Path("public").resolve()) or file.suffix not in types or not file.is_file():
            return self.send(404, {"error": "Not found"})
        return self.send(200, file.read_bytes(), types[file.suffix])


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8000"))), Preview).serve_forever()
