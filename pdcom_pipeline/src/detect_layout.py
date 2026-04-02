from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from config import AppConfig
from utils import crop_image, normalize_bbox, save_image, to_gray


@dataclass
class LayoutResult:
    full_bbox: tuple[int, int, int, int]
    map_bbox: tuple[int, int, int, int]
    legend_bbox: tuple[int, int, int, int]
    method: str


def _find_non_white_bbox(gray: np.ndarray, threshold: int) -> tuple[int, int, int, int]:
    non_white = gray < threshold
    coords = np.argwhere(non_white)
    if len(coords) == 0:
        h, w = gray.shape
        return 0, 0, w, h
    y1, x1 = coords.min(axis=0)
    y2, x2 = coords.max(axis=0)
    return int(x1), int(y1), int(x2 + 1), int(y2 + 1)


def _detect_legend_bbox(image_bgr: np.ndarray, config: AppConfig) -> tuple[int, int, int, int] | None:
    h, w = image_bgr.shape[:2]
    right_start = int(w * (1.0 - config.layout.right_panel_scan_ratio))
    panel = image_bgr[:, right_start:]
    gray = to_gray(panel)
    binary = (gray < config.layout.binary_threshold).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in contours:
        x, y, bw, bh = cv2.boundingRect(contour)
        area = bw * bh
        width_ratio = bw / w
        if area < 0.015 * w * h:
            continue
        if not (config.layout.legend_min_width_ratio <= width_ratio <= config.layout.legend_max_width_ratio):
            continue
        candidates.append((area, (x + right_start, y, x + right_start + bw, y + bh)))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def detect_layout(image_bgr: np.ndarray, config: AppConfig) -> LayoutResult:
    h, w = image_bgr.shape[:2]
    full_bbox = _find_non_white_bbox(to_gray(image_bgr), config.layout.binary_threshold)
    full_bbox = normalize_bbox(full_bbox, w, h)

    if config.layout.manual_legend_bbox:
        legend_bbox = normalize_bbox(config.layout.manual_legend_bbox, w, h)
        method = "manual_legend_bbox"
    else:
        detected = _detect_legend_bbox(image_bgr, config)
        if detected is not None:
            legend_bbox = normalize_bbox(detected, w, h)
            method = "auto_legend_bbox"
        else:
            x1, y1, x2, y2 = full_bbox
            fallback_x1 = int(x1 + (x2 - x1) * 0.76)
            legend_bbox = normalize_bbox((fallback_x1, y1, x2, y2), w, h)
            method = "fallback_right_panel"

    if config.layout.manual_map_bbox:
        map_bbox = normalize_bbox(config.layout.manual_map_bbox, w, h)
        method += "+manual_map_bbox"
    else:
        x1, y1, x2, y2 = full_bbox
        lx1, ly1, lx2, ly2 = legend_bbox
        map_bbox = normalize_bbox((x1, y1, max(x1 + 1, lx1 - config.layout.map_margin_px), y2), w, h)
        if map_bbox[2] - map_bbox[0] < int(w * 0.2):
            fallback_x2 = int(x1 + (x2 - x1) * 0.74)
            map_bbox = normalize_bbox((x1, y1, fallback_x2, y2), w, h)
            method += "+map_width_fallback"

    return LayoutResult(full_bbox=full_bbox, map_bbox=map_bbox, legend_bbox=legend_bbox, method=method)


def save_layout_crops(image_bgr: np.ndarray, layout: LayoutResult, config: AppConfig) -> None:
    save_image(config.paths.debug_dir / "legend_crop.png", crop_image(image_bgr, layout.legend_bbox))
    save_image(config.paths.debug_dir / "map_crop.png", crop_image(image_bgr, layout.map_bbox))
