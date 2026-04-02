from __future__ import annotations

from dataclasses import dataclass, asdict
import logging
import re
from typing import Any

import cv2
import numpy as np
import pytesseract

from config import AppConfig
from utils import dominant_color, texture_signature, to_gray, write_json


@dataclass
class LegendEntry:
    class_id: str
    strategy_group: str
    legend_label: str
    symbol_type: str
    dominant_color: list[int]
    pattern_signature: dict[str, Any]
    icon_signature: dict[str, Any] | None
    expected_geometry_type: str
    symbol_bbox: list[int]
    text_bbox: list[int]
    parser_confidence: float
    raw_text: str


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" -:\n\t")
    return text


def _symbol_type_from_patch(patch_bgr: np.ndarray, config: AppConfig) -> tuple[str, str, dict[str, Any] | None]:
    gray = to_gray(patch_bgr)
    binary = cv2.threshold(gray, 235, 255, cv2.THRESH_BINARY_INV)[1]
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return "filled polygon", "Polygon", None

    areas = [cv2.contourArea(c) for c in contours]
    max_area = max(areas)
    h, w = gray.shape[:2]
    density = float((binary > 0).mean())
    aspect = w / max(h, 1)
    signature = texture_signature(patch_bgr)
    edge_density = signature["edge_density"]

    if max_area < config.segmentation.max_point_area_px and density < 0.28:
        return "point marker", "Point", {"contour_count": len(contours), "density": round(density, 3)}
    if edge_density > 0.16 and density < 0.45:
        return "hatched polygon", "Polygon", {"texture": signature}
    if density < 0.18 or aspect > 2.8:
        return "line", "LineString", {"texture": signature}
    if len(contours) > 1 and edge_density > 0.12:
        return "mixed symbol", "Unknown", {"texture": signature, "contour_count": len(contours)}
    return "filled polygon", "Polygon", {"texture": signature}


def _extract_items(legend_bgr: np.ndarray) -> list[tuple[list[int], list[int]]]:
    gray = to_gray(legend_bgr)
    binary = cv2.threshold(gray, 240, 255, cv2.THRESH_BINARY_INV)[1]
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 3))
    joined = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=1)
    contours, _ = cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    rows: list[tuple[int, int, int, int]] = []
    h, w = gray.shape[:2]
    for contour in contours:
        x, y, bw, bh = cv2.boundingRect(contour)
        if bw * bh < 120:
            continue
        if bh < 12:
            continue
        rows.append((x, y, x + bw, y + bh))
    rows.sort(key=lambda row: (row[1], row[0]))

    items = []
    for row in rows:
        x1, y1, x2, y2 = row
        split_x = min(x1 + max(34, int((x2 - x1) * 0.22)), w - 1)
        symbol_bbox = [x1, y1, split_x, y2]
        text_bbox = [split_x, y1, x2, y2]
        items.append((symbol_bbox, text_bbox))
    return items


def _extract_group_headers(legend_bgr: np.ndarray) -> list[tuple[int, str]]:
    gray = to_gray(legend_bgr)
    try:
        data = pytesseract.image_to_data(
            gray,
            output_type=pytesseract.Output.DICT,
            config="--psm 6",
        )
    except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError):
        return []
    headers = []
    for i, text in enumerate(data["text"]):
        clean = _clean_text(text)
        if len(clean) < 3:
            continue
        try:
            conf = int(float(data["conf"][i]))
        except (TypeError, ValueError):
            conf = -1
        height = int(data["height"][i])
        if conf >= 40 and height >= 16:
            headers.append((int(data["top"][i]), clean))
    headers.sort(key=lambda item: item[0])
    return headers


def _safe_ocr_text(image_gray: np.ndarray, psm: int) -> tuple[str, bool]:
    try:
        text = pytesseract.image_to_string(image_gray, config=f"--psm {psm}")
        return text, True
    except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError):
        return "", False


def parse_legend(legend_bgr: np.ndarray, config: AppConfig, logger: logging.Logger | None = None) -> dict[str, Any]:
    items = _extract_items(legend_bgr)
    headers = _extract_group_headers(legend_bgr)
    entries: list[LegendEntry] = []
    ocr_available = True

    if not items:
        h, w = legend_bgr.shape[:2]
        items = [([0, 0, min(80, w), h], [min(80, w), 0, w, h])]
        if logger:
            logger.warning("Aucune entrée de légende détectée automatiquement, fallback vers une entrée synthétique.")

    for index, (symbol_bbox, text_bbox) in enumerate(items, start=1):
        sx1, sy1, sx2, sy2 = symbol_bbox
        tx1, ty1, tx2, ty2 = text_bbox
        symbol_patch = legend_bgr[sy1:sy2, sx1:sx2]
        text_patch = legend_bgr[ty1:ty2, tx1:tx2]
        raw_text, success = _safe_ocr_text(to_gray(text_patch), config.legend.ocr_psm)
        ocr_available = ocr_available and success
        label = _clean_text(raw_text) or f"Classe_{index:02d}"
        symbol_type, geom_type, icon_sig = _symbol_type_from_patch(symbol_patch, config)
        color = dominant_color(symbol_patch, k=config.legend.color_quantization_k)
        pattern = texture_signature(symbol_patch)
        strategy_group = "Ungrouped"
        for y, header in headers:
            if y <= sy1:
                strategy_group = header
            else:
                break
        parser_conf = 0.85 if label != f"Classe_{index:02d}" else 0.35
        class_id = f"class_{index:03d}"
        entries.append(
            LegendEntry(
                class_id=class_id,
                strategy_group=strategy_group,
                legend_label=label,
                symbol_type=symbol_type,
                dominant_color=color,
                pattern_signature=pattern,
                icon_signature=icon_sig,
                expected_geometry_type=geom_type,
                symbol_bbox=symbol_bbox,
                text_bbox=text_bbox,
                parser_confidence=parser_conf,
                raw_text=raw_text.strip(),
            )
        )

    result = {
        "source_pdf": config.source_name,
        "legend_detection_method": "ocr+visual_heuristics",
        "ocr_available": ocr_available,
        "entry_count": len(entries),
        "strategy_groups": sorted({entry.strategy_group for entry in entries}),
        "entries": [asdict(entry) for entry in entries],
    }
    if logger and not ocr_available:
        logger.warning("OCR indisponible ou partiellement en échec, labels de fallback utilisés pour certaines classes.")
    write_json(config.paths.gis_dir / "legend_model.json", result)
    return result
