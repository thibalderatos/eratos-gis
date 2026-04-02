from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Tuple


BBox = Tuple[int, int, int, int]


@dataclass(frozen=True)
class Paths:
    root: Path = Path(__file__).resolve().parents[1]
    input_dir: Path = root / "input"
    output_dir: Path = root / "output"
    debug_dir: Path = output_dir / "debug"
    gis_dir: Path = output_dir / "gis"
    reports_dir: Path = output_dir / "reports"
    class_previews_dir: Path = debug_dir / "class_previews"
    masks_dir: Path = debug_dir / "masks"
    overlays_dir: Path = debug_dir / "overlays"
    source_pdf: Path = input_dir / "PDCom_Pregny-Chambesy_2e_synthese.pdf"


@dataclass(frozen=True)
class PdfConfig:
    dpi: int = 500
    page_number: int = 1
    image_format: str = "png"
    poppler_path: Optional[str] = None


@dataclass(frozen=True)
class LayoutConfig:
    legend_min_width_ratio: float = 0.18
    legend_max_width_ratio: float = 0.38
    right_panel_scan_ratio: float = 0.45
    map_margin_px: int = 12
    binary_threshold: int = 240
    manual_legend_bbox: Optional[BBox] = None
    manual_map_bbox: Optional[BBox] = None


@dataclass(frozen=True)
class LegendConfig:
    block_merge_distance_px: int = 30
    item_merge_distance_px: int = 16
    min_symbol_area_px: int = 45
    ocr_psm: int = 6
    color_quantization_k: int = 4
    pattern_patch_size: int = 24


@dataclass(frozen=True)
class SegmentationConfig:
    color_distance_threshold: float = 42.0
    texture_similarity_threshold: float = 0.45
    min_component_area_px: int = 50
    max_point_area_px: int = 400
    line_thickness_hint_px: int = 6
    overlay_alpha: float = 0.45


@dataclass(frozen=True)
class VectorizationConfig:
    polygon_simplify_tolerance: float = 1.5
    line_simplify_tolerance: float = 1.0
    point_merge_distance_px: float = 6.0
    min_polygon_area_px: float = 80.0
    min_line_length_px: float = 20.0


@dataclass(frozen=True)
class ReportConfig:
    top_ambiguous_limit: int = 8


@dataclass(frozen=True)
class RuntimeConfig:
    debug_first: bool = True
    smoke_test_max_classes: int = 5
    pipeline_log_name: str = "pipeline.log"
    smoke_test_report_name: str = "smoke_test_summary.json"


@dataclass(frozen=True)
class AppConfig:
    paths: Paths = field(default_factory=Paths)
    pdf: PdfConfig = field(default_factory=PdfConfig)
    layout: LayoutConfig = field(default_factory=LayoutConfig)
    legend: LegendConfig = field(default_factory=LegendConfig)
    segmentation: SegmentationConfig = field(default_factory=SegmentationConfig)
    vectorization: VectorizationConfig = field(default_factory=VectorizationConfig)
    report: ReportConfig = field(default_factory=ReportConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    source_name: str = "PDCom_Pregny-Chambesy_2e_synthese.pdf"


CONFIG = AppConfig()
