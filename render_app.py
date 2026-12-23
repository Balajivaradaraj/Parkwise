import os
from tempfile import TemporaryDirectory
from http.server import ThreadingHTTPServer
from urllib.parse import urlparse
from app import Store, handler

with TemporaryDirectory() as folder:
    BaseHandler = handler(Store(folder + "/demo.db"))

    class PublicHandler(BaseHandler):
        def do_POST(self):
            allowed = [
                "/api/simulate",
                "/api/reserve",
                "/api/release",
                "/api/reset-demo"
            ]

            if urlparse(self.path).path not in allowed:
                return self.js(403, {
                    "error": "Available in local mode only."
                })

            super().do_POST()

    port = int(os.environ.get("PORT", 10000))
    host = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"

    server = ThreadingHTTPServer(
        (host, port), PublicHandler
    )

    print(f"Parkwise running on port {port}", flush=True)
    server.serve_forever()