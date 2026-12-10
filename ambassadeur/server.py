from __future__ import annotations

import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

DATA_PROCESS_URL = os.environ["DATA_PROCESS_URL"].rstrip("/")
DATA_ACCESS_URL = os.environ["DATA_ACCESS_URL"].rstrip("/")


def http_json(method: str, url: str, payload: dict | None = None) -> tuple[int, dict | list]:
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            data = json.loads(error.read().decode("utf-8"))
        except Exception:
            data = {"code": "SERVER_UNAVAILABLE", "message": "Le serveur est injoignable"}
        return error.code, data
    except (URLError, TimeoutError):
        return 503, {"code": "SERVER_UNAVAILABLE", "message": "Le serveur est injoignable"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path)
        if path.path == "/health":
            self.send_json({"status": "ok"})
        elif path.path == "/api/state":
            status, data = http_json("GET", f"{DATA_PROCESS_URL}/state")
            self.send_json(data, status)
        elif path.path == "/api/codes":
            query = urlencode({key: values[0] for key, values in parse_qs(path.query).items()})
            status, data = http_json("GET", f"{DATA_ACCESS_URL}/codes?{query}" if query else f"{DATA_ACCESS_URL}/codes")
            self.send_json(data, status)
        elif path.path.startswith("/api/codes/"):
            status, data = http_json("GET", f"{DATA_ACCESS_URL}/codes/{path.path.rsplit('/', 1)[-1]}")
            self.send_json(data, status)
        elif path.path == "/video.mjpg":
            self._proxy_mjpeg()
        else:
            self.send_json({"code": "UNKNOWN_COMMAND", "message": "Commande inconnue"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path in ("/api/start", "/api/stop"):
            status, data = http_json("POST", f"{DATA_PROCESS_URL}{path[len('/api'):]}")
            self.send_json(data, status)
        elif path == "/api/codes":
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
            status, data = http_json("POST", f"{DATA_ACCESS_URL}/codes", payload)
            self.send_json(data, status)
        elif path == "/api/decode":
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 5_000_000:
                self.send_json({"code": "INVALID_REQUEST", "message": "Image invalide"}, 400)
                return
            payload = json.loads(self.rfile.read(length) or b"{}")
            status, data = http_json("POST", f"{DATA_PROCESS_URL}/decode", payload)
            self.send_json(data, status)
        else:
            self.send_json({"code": "UNKNOWN_COMMAND", "message": "Commande inconnue"}, 404)

    def _proxy_mjpeg(self):
        try:
            response = urlopen(f"{DATA_PROCESS_URL}/video.mjpg", timeout=5)
            self.send_response(200)
            self.send_header("Content-Type", response.headers.get("Content-Type", "multipart/x-mixed-replace"))
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            while True:
                chunk = response.read(8192)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (HTTPError, URLError, TimeoutError, BrokenPipeError, ConnectionResetError):
            self.send_json({"code": "CAMERA_UNAVAILABLE", "message": "Caméra indisponible"}, 503)

    def send_json(self, payload: dict | list, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        logging.info("%s - %s", self.address_string(), fmt % args)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    server = ThreadingHTTPServer(("0.0.0.0", 8081), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
