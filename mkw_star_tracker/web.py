"""Local web UI for the stats window: a tiny HTTP server on 127.0.0.1 that
serves the page (webui/index.html) and a JSON snapshot of everything it shows.

The Tk thread owns the game connection, the save watcher and the history DB;
it publishes a fresh snapshot about once a second. The server thread only
hands out the latest snapshot and queues commands (settings, quit) back to the
Tk thread, so nothing here touches the game or SQLite from another thread.
"""
from __future__ import annotations

import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UI_DIR = Path(__file__).resolve().parent / "webui"
MAX_BODY = 64 * 1024


class Bridge:
    """Shared between threads: the latest snapshot and a command queue."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: dict = {}
        self._version = 0
        self.commands: queue.Queue = queue.Queue()
        self._map: dict = {}   # the course map the page asked for (fetched on its own: it's big)
        self.page_seen = 0.0   # time.monotonic() of the page's last poll: is a stats window open?

    def publish_map(self, m: dict) -> None:
        with self._lock:
            self._map = m

    def course_map(self) -> dict:
        with self._lock:
            return self._map

    def publish(self, state: dict) -> None:
        with self._lock:
            if state != self._state:
                self._state = state
                self._version += 1

    def snapshot(self) -> tuple[int, dict]:
        with self._lock:
            return self._version, self._state


def _handler(bridge: Bridge):
    class Handler(BaseHTTPRequestHandler):
        server_version = "StarTracker"

        def log_message(self, *args):  # keep the terminal quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _local_only(self) -> bool:
            # Only this machine, and only pages served by us (no other site can poke the API).
            host = (self.headers.get("Host") or "").split(":")[0]
            if host not in ("127.0.0.1", "localhost"):
                self._send(403, b"forbidden", "text/plain")
                return False
            return True

        def do_GET(self):
            if not self._local_only():
                return
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                self._send(200, (UI_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif path == "/art.js" and (UI_DIR / "art.js").exists():
                self._send(200, (UI_DIR / "art.js").read_bytes(), "text/javascript; charset=utf-8")
            elif path == "/icon.png":
                from .install import icon_png
                self._send(200, icon_png().read_bytes(), "image/png")
            elif path == "/api/map":
                self._send(200, json.dumps(bridge.course_map()).encode(), "application/json")
            elif path == "/api/state":
                bridge.page_seen = time.monotonic()
                version, state = bridge.snapshot()
                self._send(200, json.dumps({"v": version, **state}).encode(), "application/json")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if not self._local_only():
                return
            origin = self.headers.get("Origin")
            if origin and origin.split("://")[-1].split(":")[0] not in ("127.0.0.1", "localhost"):
                self._send(403, b"forbidden", "text/plain")
                return
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                self._send(415, b"json only", "text/plain")
                return
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                self._send(413, b"too large", "text/plain")
                return
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                self._send(400, b"bad json", "text/plain")
                return
            cmd = self.path.split("?")[0].removeprefix("/api/")
            if cmd not in ("settings", "license", "save_path", "quit", "show_overlay", "update", "open", "map"):
                self._send(404, b"not found", "text/plain")
                return
            bridge.commands.put((cmd, body))
            self._send(200, b'{"ok":true}', "application/json")

    return Handler


class WebServer:
    def __init__(self, bridge: Bridge, port: int = 0) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), _handler(bridge))
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        self._thread = threading.Thread(target=self.httpd.serve_forever, name="web", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
