"""Décodage des codes-barres à partir d'une image."""

from __future__ import annotations

import cv2
import numpy as np

if __package__:
    from .image_processing import image_preprocessing_pipeline, image_rotate
else:
    from image_processing import image_preprocessing_pipeline, image_rotate


def decode_barcode(image: np.ndarray, preprocess: bool = True) -> str | None:
    """Décodé un code-barres avec pyzbar lorsque la bibliothèque est disponible."""
    try:
        from pyzbar.pyzbar import decode
    except ImportError:
        return None

    if preprocess:
        candidates = (
            cv2.cvtColor(candidate, cv2.COLOR_GRAY2BGR)
            for angle in (0, 90, 180, 270)
            for candidate in image_preprocessing_pipeline(image_rotate(image, angle))
        )
    else:
        grayscale = (
            image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        )
        candidates = (grayscale,)

    for candidate in candidates:
        try:
            decoded_codes = decode(candidate)
        except Exception:
            continue

        if decoded_codes:
            return decoded_codes[0].data.decode("utf-8")

    return None
