from __future__ import annotations

import logging
from typing import Any

import cv2
import numpy as np

from config import AppConfig
from utils import color_distance_map, mask_to_uint8, save_image, texture_signature


def _threshold_by_color(image_bgr: np.ndarray, color_bgr: list[int], threshold: float) -> np.ndarray:
    dist = color_distance_map(image_bgr, color_bgr)
    return (dist <= threshold).astype(np.uint8)


def _refine_mask(mask: np.ndarray, symbol_type: str, config: AppConfig) -> np.ndarray:
    if mask.size == 0:
        return mask
    if symbol_type in {"filled polygon", "hatched polygon", "mixed symbol"}:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        refined = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
        refined = cv2.morphologyEx(refined, cv2.MORPH_CLOSE, kernel, iterations=2)
    elif symbol_type in {"line", "arrowed line"}:
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        refined = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    else:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        refined = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(refined, connectivity=8)
    output = np.zeros_like(refined)
    for label_idx in range(1, num_labels):
        area = stats[label_idx, cv2.CC_STAT_AREA]
        if area >= config.segmentation.min_component_area_px:
            output[labels == label_idx] = 1
    return output


def _detection_confidence(mask: np.ndarray, class_entry: dict[str, Any], map_patch: np.ndarray) -> float:
    coverage = float(mask.mean())
    patch_signature = texture_signature(map_patch)
    legend_edge = class_entry["pattern_signature"]["edge_density"]
    map_edge = patch_signature["edge_density"]
    texture_gap = abs(legend_edge - map_edge)
    parser_conf = float(class_entry.get("parser_confidence", 0.5))
    score = 0.50 * parser_conf + 0.25 * max(0.0, 1.0 - min(texture_gap, 1.0)) + 0.25 * min(coverage * 8.0, 1.0)
    return round(float(score), 3)


def _save_overlay(map_bgr: np.ndarray, mask: np.ndarray, color: list[int], path: Any) -> None:
    overlay = map_bgr.copy()
    if np.any(mask > 0):
        overlay[mask > 0] = (0.45 * overlay[mask > 0] + 0.55 * np.array(color)).astype(np.uint8)
    save_image(path, overlay)


def segment_map(
    map_bgr: np.ndarray,
    legend_model: dict[str, Any],
    config: AppConfig,
    logger: logging.Logger | None = None,
    max_classes: int | None = None,
) -> list[dict[str, Any]]:
    detections: list[dict[str, Any]] = []
    entries = legend_model["entries"][:max_classes] if max_classes else legend_model["entries"]
    for entry in entries:
        base_threshold = config.segmentation.color_distance_threshold
        if entry["symbol_type"] == "hatched polygon":
            threshold = base_threshold + 12.0
        elif entry["symbol_type"] in {"line", "arrowed line", "point marker"}:
            threshold = base_threshold - 4.0
        else:
            threshold = base_threshold

        raw_mask = _threshold_by_color(map_bgr, entry["dominant_color"], threshold)
        refined_mask = _refine_mask(raw_mask, entry["symbol_type"], config)
        confidence = _detection_confidence(refined_mask, entry, map_bgr)
        has_pixels = bool(np.any(refined_mask > 0))
        detection_status = "detected" if has_pixels else "empty_mask"
        if logger and not has_pixels:
            logger.warning("Masque vide pour %s (%s). Classe conservée comme détection incertaine.", entry["class_id"], entry["legend_label"])

        detections.append(
            {
                "class_id": entry["class_id"],
                "strategy_group": entry["strategy_group"],
                "legend_label": entry["legend_label"],
                "symbol_type": entry["symbol_type"],
                "expected_geometry_type": entry["expected_geometry_type"],
                "dominant_color": entry["dominant_color"],
                "mask": refined_mask,
                "detection_confidence": confidence,
                "source_pdf": legend_model["source_pdf"],
                "detection_status": detection_status,
                "pixel_count": int(np.count_nonzero(refined_mask)),
            }
        )

        mask_path = config.paths.masks_dir / f"{entry['class_id']}.png"
        save_image(mask_path, mask_to_uint8(refined_mask))

        preview_path = config.paths.class_previews_dir / f"{entry['class_id']}.png"
        overlay_path = config.paths.overlays_dir / f"{entry['class_id']}.png"
        _save_overlay(map_bgr, refined_mask, entry["dominant_color"], preview_path)
        _save_overlay(map_bgr, refined_mask, entry["dominant_color"], overlay_path)
    return detections
