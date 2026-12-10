from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
import base64
import binascii
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from job.barcode_reader import decode_barcode
from job.qrcode_reader import decode_qr_code

CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
CONTRAST_FALLBACK_SECONDS = 10
BOUNDARY = b"frame"


def is_valid_ean13(value: str) -> bool:
    if len(value) != 13 or not value.isascii() or not value.isdigit():
        return False
    digits = [int(char) for char in value]
    checksum = sum(digits[index] * (1 if index % 2 == 0 else 3) for index in range(12))
    return (10 - checksum % 10) % 10 == digits[12]


def normalize_qr(value: str) -> str | None:
    if not value:
        return None
    if len(value) > 2000:
        return None
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return None
    return value


def decode_image(frame: np.ndarray) -> tuple[str | None, str | None]:
    qr_detector = cv2.QRCodeDetector()
    qr_value = decode_qr_code(frame, preprocess=False, detector=qr_detector)
    normalized = normalize_qr(qr_value) if qr_value is not None else None
    if normalized is not None:
        return "QR code", normalized

    barcode_value = decode_barcode(frame, preprocess=False)
    if barcode_value is not None:
        if is_valid_ean13(barcode_value):
            return "Code-barres", barcode_value
        return "INVALID_EAN13", None

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    binary = cv2.threshold(
        clahe,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )[1]
    qr_value = decode_qr_code(binary, preprocess=False, detector=qr_detector)
    normalized = normalize_qr(qr_value) if qr_value is not None else None
    if normalized is not None:
        return "QR code", normalized

    barcode_value = decode_barcode(binary, preprocess=False)
    if barcode_value is not None:
        if is_valid_ean13(barcode_value):
            return "Code-barres", barcode_value
        return "INVALID_EAN13", None
    return None, None


class CameraScanner:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.scanning = False
        self.camera_ready = False
        self.result = None
        self.latest_jpeg = None
        self.stop_event = threading.Event()
        self.request = threading.Event()
        self.thread = threading.Thread(target=self.capture_loop, daemon=True)
        self.thread.start()

    def start(self) -> tuple[bool, dict, int]:
        with self.lock:
            if self.scanning:
                return False, {"code": "SCAN_ALREADY_RUNNING", "message": "Un scan est déjà en cours"}, 409
            self.result = None
            self.scanning = True
        return True, {"started": True}, 200

    def stop(self) -> dict:
        with self.lock:
            self.scanning = False
        return {"stopped": True}

    def state(self) -> dict:
        with self.lock:
            return {
                "cameraReady": self.camera_ready,
                "scanning": self.scanning,
                "canStart": not self.scanning and not self.stop_event.is_set(),
                "result": self.result,
            }

    def capture_loop(self) -> None:
        while not self.stop_event.wait(0.05):
            if not self.request.wait(0.05):
                continue
            self.request.clear()
            camera = cv2.VideoCapture(CAMERA_INDEX)
            if not camera.isOpened():
                camera.release()
                with self.lock:
                    self.camera_ready = False
                    self.scanning = False
                continue

            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            with self.lock:
                self.camera_ready = True
            started_at = time.monotonic()
            qr_detector = cv2.QRCodeDetector()

            try:
                while not self.stop_event.is_set():
                    with self.lock:
                        if not self.scanning:
                            break
                    success, frame = camera.read()
                    if not success:
                        time.sleep(0.05)
                        continue

                    ok, jpeg = cv2.imencode(".jpg", frame)
                    if ok:
                        with self.lock:
                            self.latest_jpeg = jpeg.tobytes()

                    qr_value = decode_qr_code(frame, preprocess=False, detector=qr_detector)
                    normalized = normalize_qr(qr_value) if qr_value is not None else None
                    if normalized is not None:
                        self.set_result("QR code", normalized)
                        break

                    barcode_value = decode_barcode(frame, preprocess=False)
                    if barcode_value is not None:
                        if is_valid_ean13(barcode_value):
                            self.set_result("Code-barres", barcode_value)
                            break
                        self.set_error("INVALID_EAN13", "Le code-barres EAN13 est invalide")
                        break

                    if time.monotonic() - started_at >= CONTRAST_FALLBACK_SECONDS:
                        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
                        binary = cv2.threshold(clahe, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
                        qr_value = decode_qr_code(binary, preprocess=False, detector=qr_detector)
                        normalized = normalize_qr(qr_value) if qr_value is not None else None
                        if normalized is not None:
                            self.set_result("QR code", normalized)
                            break
                        barcode_value = decode_barcode(binary, preprocess=False)
                        if barcode_value is not None and is_valid_ean13(barcode_value):
                            self.set_result("Code-barres", barcode_value)
                            break
                        if barcode_value is not None:
                            self.set_error("INVALID_EAN13", "Le code-barres EAN13 est invalide")
                            break
            finally:
                camera.release()
                with self.lock:
                    self.camera_ready = False
                    self.scanning = False
                    self.latest_jpeg = None

    def set_result(self, code_type: str, value: str) -> None:
        with self.lock:
            self.result = {
                "type": code_type,
                "valeur": value,
                "cle": f"{code_type}:{value}",
            }
            self.scanning = False

    def set_error(self, code: str, message: str) -> None:
        with self.lock:
            self.result = {"error": {"code": code, "message": message}}
            self.scanning = False


scanner = CameraScanner()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            self.send_json({"status": "ok"})
        elif path == "/state":
            self.send_json(scanner.state())
        elif path == "/video.mjpg":
            self.stream()
        else:
            self.send_json({"code": "UNKNOWN_COMMAND", "message": "Commande inconnue"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/start":
            success, payload, status = scanner.start()
            self.send_json(payload, status)
        elif path == "/stop":
            self.send_json(scanner.stop())
        elif path == "/decode":
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 5_000_000:
                self.send_json({"code": "INVALID_REQUEST", "message": "Image invalide"}, 400)
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                encoded = payload.get("image", "")
                if "," in encoded:
                    encoded = encoded.split(",", 1)[1]
                raw = base64.b64decode(encoded, validate=True)
                frame = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    raise ValueError("invalid image")
            except (json.JSONDecodeError, ValueError, binascii.Error):
                self.send_json({"code": "INVALID_REQUEST", "message": "Image invalide"}, 400)
                return

            code_type, value = decode_image(frame)
            if code_type == "INVALID_EAN13":
                self.send_json({
                    "code": "INVALID_EAN13",
                    "message": "Le code-barres EAN13 est invalide",
                }, 400)
            elif code_type is None:
                self.send_json({
                    "code": "NO_RESULT",
                    "message": "Aucune lecture trouvée",
                }, 404)
            else:
                result = {
                    "type": code_type,
                    "valeur": value,
                    "cle": f"{code_type}:{value}",
                }
                scanner.set_result(code_type, value)
                self.send_json(result)
        else:
            self.send_json({"code": "UNKNOWN_COMMAND", "message": "Commande inconnue"}, 404)

    def stream(self):
        self.send_response(200)
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY.decode()}")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        while not scanner.stop_event.is_set():
            with scanner.lock:
                jpeg = scanner.latest_jpeg
            if jpeg:
                try:
                    self.wfile.write(b"--" + BOUNDARY + b"\r\n")
                    self.wfile.write(b"Content-Type: image/jpeg\r\n")
                    self.wfile.write(f"Content-Length: {len(jpeg)}\r\n\r\n".encode())
                    self.wfile.write(jpeg + b"\r\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
            time.sleep(0.05)

    def send_json(self, payload: dict, status: int = 200):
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
    server = ThreadingHTTPServer(("0.0.0.0", 8082), Handler)
    try:
        server.serve_forever()
    finally:
        scanner.stop_event.set()
        server.server_close()


if __name__ == "__main__":
    main()
