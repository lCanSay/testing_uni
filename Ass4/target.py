import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def env_float(name, default):
    return float(os.environ.get(name, default))


WORKERS = int(os.environ.get("WORKERS", 8))
ITEMS_SECONDS = env_float("ITEMS_SECONDS", 0.05)        # GET /items
ITEM_SECONDS = env_float("ITEM_SECONDS", 0.05)          # GET /items/<id>
CHECKOUT_SECONDS = env_float("CHECKOUT_SECONDS", 0.20)  # GET /checkout (slow on purpose)

HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", 8000))

# One semaphore shared by every endpoint: a slow /checkout holds a worker
# slot that /items and /items/<id> are also waiting for.
gate = threading.Semaphore(WORKERS)

ITEM_RE = re.compile(r"^/items/(\d+)$")


def work_seconds(path):
    """Processing time for a path, or None if the path is unknown (404)."""
    if path == "/items":
        return ITEMS_SECONDS
    if ITEM_RE.match(path):
        return ITEM_SECONDS
    if path == "/checkout":
        return CHECKOUT_SECONDS
    return None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        seconds = work_seconds(path)
        if seconds is None:
            # Unknown path: answered right away, never enters the semaphore.
            self._send(404, {"ok": False, "error": "not found", "path": self.path})
            return
        with gate:
            time.sleep(seconds)
            self._send(200, {"ok": True, "path": self.path})

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Default listen backlog is 5; a few hundred users connecting within one
    # second would otherwise get connection errors that have nothing to do
    # with the semaphore being measured.
    request_queue_size = 256


if __name__ == "__main__":
    print("target config:")
    print(f"  WORKERS          = {WORKERS}")
    print(f"  ITEMS_SECONDS    = {ITEMS_SECONDS}  (GET /items)")
    print(f"  ITEM_SECONDS     = {ITEM_SECONDS}  (GET /items/<id>)")
    print(f"  CHECKOUT_SECONDS = {CHECKOUT_SECONDS}  (GET /checkout)")
    print(f"listening on http://{HOST}:{PORT}", flush=True)
    Server((HOST, PORT), Handler).serve_forever()
