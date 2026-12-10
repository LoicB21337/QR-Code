import cv2
import numpy as np

if __package__:
    from .image_processing import image_preprocessing_pipeline, image_rotate
else:
    from image_processing import image_preprocessing_pipeline, image_rotate


def decode_qr_code(
    image: np.ndarray,
    preprocess: bool = True,
    detector: cv2.QRCodeDetector | None = None,
) -> str | None:
    """Décode un QR code dans une image à l'aide d'OpenCV."""
    if detector is None:
        detector = cv2.QRCodeDetector()

    if not preprocess:
        data, _, _ = detector.detectAndDecode(image)
        return data or None

    for angle in (0, 90, 180, 270):
        rotated = image_rotate(image, angle)
        for candidate in image_preprocessing_pipeline(rotated):
            data, _, _ = detector.detectAndDecode(candidate)
            if data:
                return data

            decoded = detector.detectAndDecodeMulti(candidate)
            if isinstance(decoded, tuple) and len(decoded) == 4:
                found, values, _, _ = decoded
                if found and len(values) > 0 and values[0]:
                    return values[0]

    return None