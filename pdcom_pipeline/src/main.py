from __future__ import annotations

import argparse
import logging
import sys
import traceback
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from config import CONFIG
from detect_layout import LayoutResult, detect_layout, save_layout_crops
from exporters import export_detected_classes, export_gis, export_report
from feature_classifier import classify_features
from legend_parser import parse_legend
from map_segmenter import segment_map
from pdf_to_image import render_pdf_page, save_full_page
from utils import crop_image, ensure_directories, setup_logging, write_json, write_text
from vectorize import vectorize_layers


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline PDCom multicouche orienté debug-first.")
    parser.add_argument("--debug-first", action="store_true", default=CONFIG.runtime.debug_first)
    parser.add_argument("--smoke-test", action="store_true", help="Traite un sous-ensemble des classes de légende pour un premier run rapide.")
    return parser.parse_args()


def _init_outputs() -> None:
    ensure_directories(
        [
            CONFIG.paths.input_dir,
            CONFIG.paths.debug_dir,
            CONFIG.paths.gis_dir,
            CONFIG.paths.reports_dir,
            CONFIG.paths.class_previews_dir,
            CONFIG.paths.masks_dir,
            CONFIG.paths.overlays_dir,
        ]
    )


def _fallback_layout(image_bgr) -> LayoutResult:
    h, w = image_bgr.shape[:2]
    legend_x1 = int(w * 0.76)
    return LayoutResult(
        full_bbox=(0, 0, w, h),
        map_bbox=(0, 0, legend_x1, h),
        legend_bbox=(legend_x1, 0, w, h),
        method="emergency_ratio_fallback",
    )


def _default_legend_model() -> dict[str, Any]:
    result = {
        "source_pdf": CONFIG.source_name,
        "legend_detection_method": "emergency_fallback",
        "ocr_available": False,
        "entry_count": 1,
        "strategy_groups": ["Fallback"],
        "entries": [
            {
                "class_id": "class_001",
                "strategy_group": "Fallback",
                "legend_label": "Fallback_full_map_class",
                "symbol_type": "mixed symbol",
                "dominant_color": [180, 180, 180],
                "pattern_signature": {"edge_density": 0.0, "horizontal_energy": 0.0, "vertical_energy": 0.0},
                "icon_signature": None,
                "expected_geometry_type": "Unknown",
                "symbol_bbox": [0, 0, 1, 1],
                "text_bbox": [0, 0, 1, 1],
                "parser_confidence": 0.1,
                "raw_text": "",
            }
        ],
    }
    write_json(CONFIG.paths.gis_dir / "legend_model.json", result)
    return result


def _write_smoke_summary(layout: LayoutResult, legend_model: dict[str, Any], detections: list[dict[str, Any]]) -> None:
    payload = {
        "source_pdf": CONFIG.source_name,
        "layout_method": layout.method,
        "legend_entry_count": legend_model.get("entry_count", 0),
        "processed_class_count": len(detections),
        "processed_classes": [
            {
                "class_id": item["class_id"],
                "legend_label": item["legend_label"],
                "detection_status": item.get("detection_status", "unknown"),
                "detection_confidence": item.get("detection_confidence", 0.0),
                "pixel_count": item.get("pixel_count", 0),
            }
            for item in detections
        ],
    }
    write_json(CONFIG.paths.reports_dir / CONFIG.runtime.smoke_test_report_name, payload)


def _record_stage_failure(stage: str, exc: Exception, logger: logging.Logger) -> None:
    logger.exception("Échec du stage %s: %s", stage, exc)
    detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    write_text(CONFIG.paths.reports_dir / f"{stage}_error.txt", detail)


def run_pipeline(debug_first: bool = True, smoke_test: bool = False) -> int:
    _init_outputs()
    logger = setup_logging(CONFIG.paths.reports_dir / CONFIG.runtime.pipeline_log_name)
    logger.info("Démarrage du pipeline PDCom | debug_first=%s | smoke_test=%s", debug_first, smoke_test)

    if not CONFIG.paths.source_pdf.exists():
        raise FileNotFoundError(f"PDF source introuvable: {CONFIG.paths.source_pdf}")

    full_image = None
    layout = None
    legend_model = None
    detections: list[dict[str, Any]] = []
    classified = {"polygons": [], "lines": [], "points": [], "unknown": []}
    vector_layers = None

    try:
        logger.info("Stage 1/7 | Rasterisation du PDF")
        full_image = render_pdf_page(CONFIG.paths.source_pdf, CONFIG)
        save_full_page(full_image, CONFIG)
    except Exception as exc:
        _record_stage_failure("pdf_to_image", exc, logger)
        return 1

    try:
        logger.info("Stage 2/7 | Détection layout carte/légende")
        layout = detect_layout(full_image, CONFIG)
        save_layout_crops(full_image, layout, CONFIG)
        logger.info("Layout détecté | method=%s | map_bbox=%s | legend_bbox=%s", layout.method, layout.map_bbox, layout.legend_bbox)
    except Exception as exc:
        _record_stage_failure("detect_layout", exc, logger)
        if not debug_first:
            return 1
        layout = _fallback_layout(full_image)
        save_layout_crops(full_image, layout, CONFIG)
        logger.warning("Fallback layout activé | method=%s", layout.method)

    legend_image = crop_image(full_image, layout.legend_bbox)
    map_image = crop_image(full_image, layout.map_bbox)

    try:
        logger.info("Stage 3/7 | Parsing de la légende")
        legend_model = parse_legend(legend_image, CONFIG, logger=logger)
        logger.info("Légende reconstruite | entries=%s | ocr_available=%s", legend_model["entry_count"], legend_model.get("ocr_available"))
    except Exception as exc:
        _record_stage_failure("legend_parser", exc, logger)
        if not debug_first:
            return 1
        legend_model = _default_legend_model()
        logger.warning("Fallback legend_model activé avec une classe synthétique.")

    try:
        logger.info("Stage 4/7 | Segmentation guidée par la légende")
        max_classes = CONFIG.runtime.smoke_test_max_classes if smoke_test else None
        detections = segment_map(map_image, legend_model, CONFIG, logger=logger, max_classes=max_classes)
        logger.info("Segmentation terminée | classes_traitées=%s", len(detections))
        export_detected_classes(detections, CONFIG)
    except Exception as exc:
        _record_stage_failure("map_segmenter", exc, logger)
        if not debug_first:
            return 1
        export_detected_classes(detections, CONFIG)

    try:
        logger.info("Stage 5/7 | Classification géométrique")
        classified = classify_features(detections, CONFIG)
        logger.info(
            "Classification terminée | polygons=%s | lines=%s | points=%s | unknown=%s",
            len(classified["polygons"]),
            len(classified["lines"]),
            len(classified["points"]),
            len(classified["unknown"]),
        )
    except Exception as exc:
        _record_stage_failure("feature_classifier", exc, logger)
        if not debug_first:
            return 1

    try:
        logger.info("Stage 6/7 | Vectorisation")
        vector_layers = vectorize_layers(classified, CONFIG)
        logger.info(
            "Vectorisation terminée | poly=%s | line=%s | point=%s | strategies=%s",
            len(vector_layers["polygons"]),
            len(vector_layers["lines"]),
            len(vector_layers["points"]),
            len(vector_layers["strategies"]),
        )
    except Exception as exc:
        _record_stage_failure("vectorize", exc, logger)
        if not debug_first:
            return 1
        vector_layers = vectorize_layers({"polygons": [], "lines": [], "points": [], "unknown": []}, CONFIG)

    try:
        logger.info("Stage 7/7 | Exports GIS et rapport")
        if vector_layers is None:
            vector_layers = vectorize_layers({"polygons": [], "lines": [], "points": [], "unknown": []}, CONFIG)
        export_gis(vector_layers, CONFIG, logger=logger)
        export_report(legend_model, detections, classified, vector_layers, layout.method, CONFIG)
        if smoke_test:
            _write_smoke_summary(layout, legend_model, detections)
        logger.info("Pipeline terminé.")
    except Exception as exc:
        _record_stage_failure("exporters", exc, logger)
        return 1

    return 0


def main() -> None:
    args = parse_args()
    raise SystemExit(run_pipeline(debug_first=args.debug_first, smoke_test=args.smoke_test))


if __name__ == "__main__":
    main()
