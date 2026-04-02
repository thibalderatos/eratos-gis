from __future__ import annotations

import logging
from typing import Any

import geopandas as gpd
import pandas as pd

from config import AppConfig
from utils import write_json, write_text


EXPORT_COLUMNS = [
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


def _empty_gdf() -> gpd.GeoDataFrame:
    frame = pd.DataFrame(columns=EXPORT_COLUMNS)
    return gpd.GeoDataFrame(frame, geometry="geometry", crs=None)


def export_detected_classes(detections: list[dict[str, Any]], config: AppConfig) -> None:
    serializable = []
    for detection in detections:
        serializable.append(
            {
                "class_id": detection["class_id"],
                "strategy_group": detection["strategy_group"],
                "legend_label": detection["legend_label"],
                "symbol_type": detection["symbol_type"],
                "expected_geometry_type": detection["expected_geometry_type"],
                "source_pdf": detection["source_pdf"],
                "detection_confidence": detection["detection_confidence"],
                "geometry_type": detection.get("geometry_type", "Unknown"),
                "detection_status": detection.get("detection_status", "unknown"),
                "pixel_count": detection.get("pixel_count", 0),
                "mask_path": f"output/debug/masks/{detection['class_id']}.png",
            }
        )
    write_json(config.paths.gis_dir / "detected_classes.json", serializable)


def _write_empty_geojson(path, geometry_type: str) -> None:
    payload = {
        "type": "FeatureCollection",
        "name": path.stem,
        "features": [],
        "metadata": {
            "geometry_type": geometry_type,
            "status": "empty_layer",
        },
    }
    write_json(path, payload)


def export_gis(vector_layers: dict[str, gpd.GeoDataFrame], config: AppConfig, logger: logging.Logger | None = None) -> None:
    gpkg_path = config.paths.gis_dir / "strategies.gpkg"
    polygon_path = config.paths.gis_dir / "polygons.geojson"
    line_path = config.paths.gis_dir / "lines.geojson"
    point_path = config.paths.gis_dir / "points.geojson"

    strategies = vector_layers["strategies"] if not vector_layers["strategies"].empty else _empty_gdf()
    if strategies.empty:
        if logger:
            logger.warning("Aucune géométrie vectorisée pour le layer strategies, tentative d'export d'un GPKG vide.")
    try:
        strategies.to_file(gpkg_path, layer="strategies", driver="GPKG")
    except Exception as exc:
        if logger:
            logger.exception("Échec export GeoPackage: %s", exc)
        write_text(config.paths.reports_dir / "gpkg_export_error.txt", str(exc))

    for layer_name, path, geometry_type in (
        ("polygons", polygon_path, "Polygon"),
        ("lines", line_path, "LineString"),
        ("points", point_path, "Point"),
    ):
        gdf = vector_layers[layer_name] if not vector_layers[layer_name].empty else _empty_gdf()
        if gdf.empty:
            _write_empty_geojson(path, geometry_type)
            continue
        try:
            gdf.to_file(path, driver="GeoJSON")
        except Exception as exc:
            if logger:
                logger.exception("Échec export GeoJSON pour %s: %s", layer_name, exc)
            _write_empty_geojson(path, geometry_type)


def export_report(
    legend_model: dict[str, Any],
    detections: list[dict[str, Any]],
    classified: dict[str, list[dict[str, Any]]],
    vector_layers: dict[str, gpd.GeoDataFrame],
    layout_method: str,
    config: AppConfig,
) -> None:
    ambiguous = [d for d in detections if d["detection_confidence"] < 0.55]
    reliable = [d for d in detections if d["detection_confidence"] >= 0.8]
    overlap_count = sum(1 for d in detections if d["symbol_type"] in {"mixed symbol", "hatched polygon"})
    lines = [
        "# Rapport d'extraction PDCom",
        "",
        f"- Source PDF : `{legend_model['source_pdf']}`",
        f"- Méthode de détection du layout : `{layout_method}`",
        f"- Groupes stratégiques détectés : {len(legend_model['strategy_groups'])}",
        f"- Entrées de légende détectées : {legend_model['entry_count']}",
        f"- Classes jugées fiables : {len(reliable)}",
        f"- Classes ambiguës : {len(ambiguous)}",
        f"- Couches potentiellement superposées : {overlap_count}",
        "",
        "## Groupes stratégiques détectés",
        "",
    ]
    for group in legend_model["strategy_groups"]:
        lines.append(f"- {group}")

    lines.extend(["", "## Entrées de légende détectées", ""])
    for entry in legend_model["entries"]:
        lines.append(
            f"- `{entry['class_id']}` | {entry['strategy_group']} | {entry['legend_label']} | "
            f"{entry['symbol_type']} | attendu: {entry['expected_geometry_type']}"
        )

    lines.extend(["", "## Classes fiables", ""])
    for detection in reliable:
        lines.append(f"- {detection['class_id']} | {detection['legend_label']} | confiance {detection['detection_confidence']}")

    lines.extend(["", "## Classes ambiguës", ""])
    if ambiguous:
        for detection in ambiguous[: config.report.top_ambiguous_limit]:
            lines.append(
                f"- {detection['class_id']} | {detection['legend_label']} | "
                f"{detection['symbol_type']} | confiance {detection['detection_confidence']}"
            )
    else:
        lines.append("- Aucune classe ambiguë détectée par les heuristiques actuelles.")

    lines.extend(
        [
            "",
            "## Qualité de séparation géométrique",
            "",
            f"- Polygones : {len(vector_layers['polygons'])} entités",
            f"- Lignes : {len(vector_layers['lines'])} entités",
            f"- Points : {len(vector_layers['points'])} entités",
            f"- Inconnues : {len(classified['unknown'])} classes non résolues",
            "",
            "## Limitations sur ce PDF",
            "",
            "- Les heuristiques de légende peuvent mélanger certaines lignes de texte si l'espacement est irrégulier.",
            "- Les hachures fines et symboles mixtes sont les plus sensibles au bruit de rasterisation.",
            "- Sans géoréférencement explicite, les géométries sont exportées en coordonnées image.",
            "- Les lignes épaisses sont vectorisées comme contours/axes approchés, pas comme réseau topologique parfait.",
            "",
            "## Points recommandés pour revue manuelle",
            "",
            "- Vérifier les classes à faible confiance dans `detected_classes.json`.",
            "- Contrôler la correspondance exacte symbole ↔ libellé dans `legend_model.json`.",
            "- Examiner les masques des classes hachurées et mixtes dans `output/debug/masks/`.",
            "- Vérifier les recouvrements stratégiques dans `strategies.gpkg` avant usage métier.",
        ]
    )
    (config.paths.reports_dir / "extraction_report.md").write_text("\n".join(lines), encoding="utf-8")
