"""Lecture en direct de QR codes et de codes-barres depuis une caméra."""

from __future__ import annotations

import argparse
import os
import sys
import time

if sys.platform.startswith("linux"):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

import cv2

if __package__:
    from .barcode_reader import decode_barcode
    from .qrcode_reader import decode_qr_code
else:
    from barcode_reader import decode_barcode
    from qrcode_reader import decode_qr_code

CONTRAST_FALLBACK_DELAY_SECONDS = 15


def read_from_camera(
    camera_index: int = 0,
    preprocess: bool = False,
    display: bool = True,
) -> tuple[str, str] | None:
    """Lit la caméra jusqu'au premier code détecté ou jusqu'à l'arrêt utilisateur."""
    camera = cv2.VideoCapture(camera_index)
    if not camera.isOpened():
        raise RuntimeError(f"Impossible d'ouvrir la caméra {camera_index}.")

    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    qr_detector = cv2.QRCodeDetector()
    clahe = None
    scan_started_at = time.monotonic()
    window_name = "Lecture de code"
    window_created = False

    try:
        while True:
            success, frame = camera.read()
            if not success:
                raise RuntimeError("Impossible de lire une image depuis la caméra.")

            use_contrast = (
                time.monotonic() - scan_started_at
                >= CONTRAST_FALLBACK_DELAY_SECONDS
            )
            binary_frame = None

            def make_binary_frame() -> cv2.typing.MatLike:
                nonlocal clahe
                if clahe is None:
                    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                grayscale = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                contrast_image = clahe.apply(grayscale)
                return cv2.threshold(
                    contrast_image,
                    0,
                    255,
                    cv2.THRESH_BINARY + cv2.THRESH_OTSU,
                )[1]

            result = decode_qr_code(
                frame,
                preprocess=preprocess,
                detector=qr_detector,
            )
            if result is None and use_contrast:
                binary_frame = make_binary_frame()
                result = decode_qr_code(
                    binary_frame,
                    preprocess=False,
                    detector=qr_detector,
                )
            code_type = "QR code"

            if result is None:
                code_type = "code-barres"
                result = decode_barcode(frame, preprocess=preprocess)
            if result is None and use_contrast:
                if binary_frame is None:
                    binary_frame = make_binary_frame()
                result = decode_barcode(binary_frame, preprocess=False)

            if result is not None:
                return code_type, result

            if display:
                cv2.imshow(window_name, binary_frame if binary_frame is not None else frame)
                window_created = True
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    return None
                if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
                    return None
    finally:
        camera.release()
        if window_created:
            cv2.destroyWindow(window_name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="Index de la caméra")
    parser.add_argument(
        "--preprocess",
        action="store_true",
        help="Active les rotations et les variantes de traitement d'image",
    )
    display_group = parser.add_mutually_exclusive_group()
    display_group.add_argument(
        "--display",
        action="store_true",
        help="Affiche le flux vidéo (nécessite un backend graphique fonctionnel)",
    )
    display_group.add_argument(
        "--no-display",
        action="store_false",
        dest="display",
        help="Désactive l'affichage du flux vidéo (comportement par défaut)",
    )
    parser.set_defaults(display=True)
    args = parser.parse_args()

    result = read_from_camera(
        camera_index=args.camera,
        preprocess=args.preprocess,
        display=args.display,
    )
    if result is None:
        print("Lecture interrompue.")
    else:
        code_type, value = result
        print(f"{code_type} détecté : {value}")


if __name__ == "__main__":
    main()