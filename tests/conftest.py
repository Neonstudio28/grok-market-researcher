import os
import sys
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


class Site:
    """A tiny fake website. Set site.pages[path] = body or (status, body, type)."""

    def __init__(self):
        self.pages = {}
        self.methods = []

        site = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                site.methods.append((self.command, self.path))
                entry = site.pages.get(self.path, (404, "not found", "text/plain"))
                if isinstance(entry, str):
                    entry = (200, entry, "text/html; charset=utf-8")
                status, body, content_type = entry
                self.send_response(status)
                if status in (301, 302):
                    self.send_header("Location", body)
                self.send_header("Content-Type", content_type)
                self.end_headers()
                self.wfile.write(body.encode("utf-8"))

            do_GET = do_POST = _serve

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def site():
    fake = Site()
    yield fake
    fake.server.shutdown()
