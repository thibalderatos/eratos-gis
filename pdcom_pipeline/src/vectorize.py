from __future__ import annotations

from typing import Any

import cv2
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point, Polygon

from config import AppConfig
from utils import contour_centroid


def _base_properties(detection: dict[str, Any], feature_id: str) -> dict[str, Any]:
    return {
        "feature_id": feature_id,
        "strategy_group": detection["strategy_group"],
        "legend_label": detection["legend_label"],
        "symbol_type": detection["symbol_type"],
        "expected_geometry_type": detection["expected_geometry_type"],
        "source_pdf": detection["source_pdf"],
        "detection_confidence": detection["detection_confidence"],
        "geometry_type": detection["geometry_type"],
    }


def _polygon_geometries(mask: np.ndarray, config: AppConfig) -> list[Polygon]:
    contours, hierarchy = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if not contours or hierarchy is None:
        return []
    polygons = []
    hierarchy = hierarchy[0]
    for idx, contour in enumerate(contours):
        if hierarchy[idx][3] != -1:
            continue
        area = cv2.contourArea(contour)
        if area < config.vectorization.min_polygon_area_px:
            continue
        shell = contour[:, 0, :]
        holes = []
        child_idx = hierarchy[idx][2]
        while child_idx != -1:
            hole = contours[child_idx][:, 0, :]
            if cv2.contourArea(hole) >= config.vectorization.min_polygon_area_px:
                holes.append(hole.tolist())
            child_idx = hierarchy[child_idx][0]
        polygon = Polygon(shell.tolist(), holes=holes)
        if polygon.is_valid and not polygon.is_empty:
            polygons.append(polygon.simplify(config.vectorization.polygon_simplify_tolerance, preserve_topology=True))
    return polygons


def _line_geometries(mask: np.ndarray, config: AppConfig) -> list[LineString]:
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    lines = []
    for contour in contours:
        points = contour[:, 0, :]
        if len(points) < 2:
            continue
        line = LineString(points.tolist())
        if line.length >= config.vectorization.min_line_length_px:
            lines.append(line.simplify(config.vectorization.line_simplify_tolerance, preserve_topology=True))
    return lines


def _point_geometries(mask: np.ndarray, config: AppConfig) -> list[Point]:
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    points = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area <= 0 or area > config.segmentation.max_point_area_px:
            continue
        cx, cy = contour_centroid(contour)
        points.append(Point(cx, cy))
    return points


def _build_gdf(records: list[dict[str, Any]]) -> gpd.GeoDataFrame:
    if not records:
        frame = pd.DataFrame(
            columns=[
                "feature_id",
                "strategy_group",
                "legend_label",
                "symbol_type",
                "expected_geometry_type",
                "source_pdf",
                "detection_confidence",
                "geometry_type",
                "geometry",
            ]
        )
        return gpd.GeoDataFrame(frame, geometry="geometry", crs=None)
    return gpd.GeoDataFrame(records, geometry="geometry", crs=None)


def vectorize_layers(classified: dict[str, list[dict[str, Any]]], config: AppConfig) -> dict[str, gpd.GeoDataFrame]:
    polygon_records: list[dict[str, Any]] = []
    line_records: list[dict[str, Any]] = []
    point_records: list[dict[str, Any]] = []
    strategy_records: list[dict[str, Any]] = []

    counter = 1
    for detection in classified["polygons"]:
        geometries = _polygon_geometries(detection["mask"], config)
        if not geometries:
            continue
        for geometry in geometries:
            record = _base_properties(detection, f"poly_{counter:05d}")
            record["geometry"] = geometry
            polygon_records.append(record)
            strategy_records.append(record.copy())
            counter += 1

    for detection in classified["lines"]:
        geometries = _line_geometries(detection["mask"], config)
        if not geometries:
            continue
        for geometry in geometries:
            record = _base_properties(detection, f"line_{counter:05d}")
            record["geometry"] = geometry
            line_records.append(record)
            strategy_records.append(record.copy())
            counter += 1

    for detection in classified["points"]:
        geometries = _point_geometries(detection["mask"], config)
        if not geometries:
            continue
        for geometry in geometries:
            record = _base_properties(detection, f"point_{counter:05d}")
            record["geometry"] = geometry
            point_records.append(record)
            strategy_records.append(record.copy())
            counter += 1

    return {
        "polygons": _build_gdf(polygon_records),
        "lines": _build_gdf(line_records),
        "points": _build_gdf(point_records),
        "strategies": _build_gdf(strategy_records),
    }
