"""Fonctions partagées de préparation des images avant décodage."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


MAX_IMAGE_SIZE = 1600


def read_image(file_path: str | Path) -> np.ndarray:
    """Charge une image et lève une erreur si le fichier est illisible."""
    image_path = Path(file_path)
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)

    if image is None:
        raise FileNotFoundError(f"Impossible de lire l'image : {image_path}")

    return image


def image_resize(image: np.ndarray, max_size: int = MAX_IMAGE_SIZE) -> np.ndarray:
    """Redimensionne une image sans dépasser la taille maximale indiquée."""
    height, width = image.shape[:2]
    scale = min(1.0, max_size / max(height, width))

    if scale >= 1.0:
        return image

    new_size = (int(width * scale), int(height * scale))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)


def image_grayscale(image: np.ndarray) -> np.ndarray:
    """Convertit une image couleur en niveaux de gris."""
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def image_equalize(image: np.ndarray) -> np.ndarray:
    """Améliore le contraste d'une image en niveaux de gris."""
    return cv2.equalizeHist(image)


def image_clahe(image: np.ndarray) -> np.ndarray:
    """Applique le contraste limité adaptatif (CLAHE)."""
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(image)


def image_threshold(image: np.ndarray) -> np.ndarray:
    """Convertit l'image en noir et blanc avec un seuil automatique."""
    _, thresholded = cv2.threshold(
        image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    return thresholded


def image_blur(image: np.ndarray) -> np.ndarray:
    """Applique un léger flou afin de réduire le bruit."""
    return cv2.GaussianBlur(image, (3, 3), 0)


def image_sharpen(image: np.ndarray) -> np.ndarray:
    """Renforce les contours sans modifier la taille de l'image."""
    kernel = np.array(
        [[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32
    )
    return cv2.filter2D(image, -1, kernel)


def image_rotate(image: np.ndarray, angle: int) -> np.ndarray:
    """Tourne une image de l'angle donné en degrés."""
    angle = angle % 360
    if angle == 0:
        return image

    height, width = image.shape[:2]
    center = (width / 2, height / 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        image, matrix, (width, height), flags=cv2.INTER_CUBIC
    )


def image_preprocessing_pipeline(image: np.ndarray) -> list[np.ndarray]:
    """Crée plusieurs variantes en niveaux de gris pour faciliter la lecture."""
    grayscale = image_grayscale(image_resize(image))

    return [
        grayscale,
        image_equalize(grayscale),
        image_clahe(grayscale),
        image_blur(grayscale),
        image_threshold(grayscale),
        image_blur(image_equalize(grayscale)),
        image_threshold(image_clahe(grayscale)),
        image_sharpen(grayscale),
    ]