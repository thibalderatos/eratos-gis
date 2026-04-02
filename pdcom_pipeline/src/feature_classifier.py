from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from config import AppConfig


def _classify_geometry(mask: np.ndarray, symbol_type: str, expected: str, config: AppConfig) -> str:
    if expected in {"Polygon", "LineString", "Point"}:
        return expected
    if symbol_type in {"filled polygon", "hatched polygon"}:
        return "Polygon"
    if symbol_type in {"line", "arrowed line"}:
        return "LineString"
    if symbol_type == "point marker":
        return "Point"

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    areas = [stats[i, cv2.CC_STAT_AREA] for i in range(1, num_labels)]
    if not areas:
        return "Unknown"
    if max(areas) <= config.segmentation.max_point_area_px:
        return "Point"
    return "Polygon"


def classify_features(detections: list[dict[str, Any]], config: AppConfig) -> dict[str, list[dict[str, Any]]]:
    polygons: list[dict[str, Any]] = []
    lines: list[dict[str, Any]] = []
    points: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []

    for detection in detections:
        geometry_type = _classify_geometry(
            detection["mask"],
            detection["symbol_type"],
            detection["expected_geometry_type"],
            config,
        )
        detection["geometry_type"] = geometry_type
        if geometry_type == "Polygon":
            polygons.append(detection)
        elif geometry_type == "LineString":
            lines.append(detection)
        elif geometry_type == "Point":
            points.append(detection)
        else:
            unknown.append(detection)

    return {
        "polygons": polygons,
        "lines": lines,
        "points": points,
        "unknown": unknown,
    }
