from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from pdf2image import convert_from_path

from config import AppConfig
from utils import save_image


def render_pdf_page(pdf_path: Path, config: AppConfig) -> np.ndarray:
    pages = convert_from_path(
        str(pdf_path),
        dpi=config.pdf.dpi,
        first_page=config.pdf.page_number,
        last_page=config.pdf.page_number,
        poppler_path=config.pdf.poppler_path,
    )
    if not pages:
        raise ValueError(f"Aucune page rendue pour {pdf_path}")
    rgb = np.array(pages[0])
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def save_full_page(image_bgr: np.ndarray, config: AppConfig) -> Path:
    path = config.paths.debug_dir / "full_map.png"
    save_image(path, image_bgr)
    return path
