from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterable, Sequence

import cv2
import numpy as np


def ensure_directories(paths: Iterable[Path]) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def setup_logging(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("pdcom_pipeline")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    return logger


def read_bgr_image(path: Path) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"Impossible de lire l'image: {path}")
    return image


def save_image(path: Path, image: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), image):
        raise IOError(f"Impossible d'écrire l'image: {path}")


def crop_image(image: np.ndarray, bbox: Sequence[int]) -> np.ndarray:
    x1, y1, x2, y2 = [int(v) for v in bbox]
    return image[y1:y2, x1:x2].copy()


def to_gray(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def to_rgb(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def mask_to_uint8(mask: np.ndarray) -> np.ndarray:
    return (mask.astype(np.uint8) * 255) if mask.dtype != np.uint8 else mask


def normalize_bbox(bbox: Sequence[int], width: int, height: int) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = [int(v) for v in bbox]
    x1 = max(0, min(x1, width - 1))
    x2 = max(x1 + 1, min(x2, width))
    y1 = max(0, min(y1, height - 1))
    y2 = max(y1 + 1, min(y2, height))
    return x1, y1, x2, y2


def color_distance_map(image_bgr: np.ndarray, color_bgr: Sequence[float]) -> np.ndarray:
    ref = np.array(color_bgr, dtype=np.float32).reshape(1, 1, 3)
    diff = image_bgr.astype(np.float32) - ref
    return np.linalg.norm(diff, axis=2)


def dominant_color(image_bgr: np.ndarray, mask: np.ndarray | None = None, k: int = 4) -> list[int]:
    pixels = image_bgr.reshape(-1, 3)
    if mask is not None:
        flat_mask = mask.reshape(-1) > 0
        pixels = pixels[flat_mask]
    if len(pixels) == 0:
        return [255, 255, 255]
    pixels = np.float32(pixels)
    k = max(1, min(k, len(pixels)))
    _, labels, centers = cv2.kmeans(
        pixels,
        k,
        None,
        (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.2),
        5,
        cv2.KMEANS_PP_CENTERS,
    )
    counts = np.bincount(labels.flatten())
    center = centers[int(np.argmax(counts))]
    return [int(v) for v in center]


def texture_signature(image_bgr: np.ndarray) -> dict:
    gray = to_gray(image_bgr)
    edges = cv2.Canny(gray, 80, 160)
    horizontal = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)).mean()
    vertical = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)).mean()
    edge_density = float((edges > 0).mean())
    return {
        "edge_density": round(edge_density, 4),
        "horizontal_energy": round(float(horizontal), 3),
        "vertical_energy": round(float(vertical), 3),
    }


def contour_centroid(contour: np.ndarray) -> tuple[float, float]:
    moments = cv2.moments(contour)
    if moments["m00"] == 0:
        pts = contour.reshape(-1, 2)
        return float(pts[:, 0].mean()), float(pts[:, 1].mean())
    return moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]


def write_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def score_to_label(score: float) -> str:
    if score >= 0.8:
        return "high"
    if score >= 0.55:
        return "medium"
    return "low"
