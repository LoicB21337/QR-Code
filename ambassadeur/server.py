"""Serveur local reliant l'interface web au lecteur de codes."""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import cv2

PROJECT_ROOT = Path(__file__).resolve().parent.parent
IHM_DIRECTORY = PROJECT_ROOT / "IHM"
sys.path.insert(0, str(PROJECT_ROOT))

from job.barcode_reader import decode_barcode
from job.qrcode_reader import decode_qr_code

CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
CONTRAST_FALLBACK_DELAY_SECONDS = 10
BOUNDARY = b"frame"


class CameraScanner:
    def __init__(self, camera_index: int = CAMERA_INDEX) -> None:
        self.camera_index = camera_index
        self._lock = threading.Lock()
        self._latest_jpeg: bytes | None = None
        self._result: dict[str, str] | None = None
        self._scanning = False
        self._scan_started_at = 0.0
        self._camera_ready = threading.Event()
        self._camera_closed = threading.Event()
        self._camera_closed.set()
        self._scan_requested = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._qr_detector = cv2.QRCodeDetector()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._scan_requested.set()
        self._thread.join(timeout=2)

    def start_scan(self) -> bool:
        with self._lock:
            if not self._camera_closed.is_set() or self._stop.is_set():
                return False
            self._result = None
            self._scanning = True
            self._scan_started_at = time.monotonic()
            self._camera_closed.clear()
            self._scan_requested.set()
        return True

    def stop_scan(self) -> None:
        with self._lock:
            self._scanning = False
            scanning = not self._camera_closed.is_set()
        if scanning:
            self._camera_closed.wait(timeout=2)

    def state(self) -> dict[str, object]:
        with self._lock:
            return {
                "cameraReady": self._camera_ready.is_set(),
                "scanning": self._scanning,
                "canStart": self._camera_closed.is_set() and not self._stop.is_set(),
                "result": self._result,
            }

    def latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._latest_jpeg

    def _capture_loop(self) -> None:
        while not self._stop.is_set():
            if not self._scan_requested.wait(timeout=0.1):
                continue
            self._scan_requested.clear()
            camera = cv2.VideoCapture(self.camera_index)
            try:
                if not camera.isOpened():
                    logging.error("Impossible d'ouvrir la caméra %s.", self.camera_index)
                    continue

                camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                self._camera_ready.set()

                while not self._stop.is_set():
                    with self._lock:
                        scanning = self._scanning
                        scan_started_at = self._scan_started_at
                    if not scanning:
                        break

                    success, frame = camera.read()
                    if not success:
                        self._stop.wait(0.05)
                        continue

                    encoded, jpeg = cv2.imencode(".jpg", frame)
                    if encoded:
                        with self._lock:
                            self._latest_jpeg = jpeg.tobytes()

                    self._decode_frame(frame, scan_started_at)
            finally:
                camera.release()
                with self._lock:
                    self._camera_ready.clear()
                    self._latest_jpeg = None
                    self._scanning = False
                    self._camera_closed.set()

    def _decode_frame(self, frame: cv2.typing.MatLike, scan_started_at: float) -> None:
        try:
            result = decode_qr_code(
                frame,
                preprocess=False,
                detector=self._qr_detector,
            )
            code_type = "QR code"

            if result is None:
                result = decode_barcode(frame, preprocess=False)
                code_type = "Code-barres"

            if (
                result is None
                and time.monotonic() - scan_started_at
                >= CONTRAST_FALLBACK_DELAY_SECONDS
            ):
                grayscale = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                contrast = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(
                    grayscale
                )
                binary = cv2.threshold(
                    contrast,
                    0,
                    255,
                    cv2.THRESH_BINARY + cv2.THRESH_OTSU,
                )[1]
                result = decode_qr_code(
                    binary,
                    preprocess=False,
                    detector=self._qr_detector,
                )
                if result is None:
                    result = decode_barcode(binary, preprocess=False)
                    code_type = "Code-barres"

            if result is not None:
                with self._lock:
                    self._result = {"type": code_type, "value": result}
                    self._scanning = False
        except Exception:
            logging.exception("Échec du décodage de l'image.")


class RequestHandler(BaseHTTPRequestHandler):
    scanner: CameraScanner

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/state":
            self._send_json(self.scanner.state())
        elif path == "/video.mjpg":
            self._stream_video()
        else:
            self._serve_file(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/start":
            started = self.scanner.start_scan()
            self._send_json({"started": started}, status=200 if started else 503)
        elif path == "/api/stop":
            self.scanner.stop_scan()
            self._send_json({"stopped": True})
        else:
            self._send_json({"error": "Not found"}, status=404)

    def _send_json(self, payload: dict[str, object], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, request_path: str) -> None:
        relative_path = "index.html" if request_path == "/" else request_path.lstrip("/")
        file_path = (IHM_DIRECTORY / relative_path).resolve()
        if IHM_DIRECTORY.resolve() not in file_path.parents or not file_path.is_file():
            self.send_error(404)
            return

        content = file_path.read_bytes()
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _stream_video(self) -> None:
        self.send_response(200)
        self.send_header(
            "Content-Type",
            f"multipart/x-mixed-replace; boundary={BOUNDARY.decode()}",
        )
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()

        while not self.scanner._stop.is_set():
            jpeg = self.scanner.latest_jpeg()
            if jpeg is not None:
                try:
                    self.wfile.write(b"--" + BOUNDARY + b"\r\n")
                    self.wfile.write(b"Content-Type: image/jpeg\r\n")
                    self.wfile.write(f"Content-Length: {len(jpeg)}\r\n\r\n".encode())
                    self.wfile.write(jpeg + b"\r\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
            self.scanner._stop.wait(0.05)

    def log_message(self, format: str, *args: object) -> None:
        logging.info("%s - %s", self.address_string(), format % args)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    scanner = CameraScanner()
    scanner.start()
    RequestHandler.scanner = scanner
    server = ThreadingHTTPServer(("0.0.0.0", 8080), RequestHandler)
    print("Interface disponible sur http://127.0.0.1:8080")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        scanner.stop()


if __name__ == "__main__":
    main()