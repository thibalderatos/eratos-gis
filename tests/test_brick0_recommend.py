from pathlib import Path

from eratos.brick0 import SourceRecommendationEngine, SwissSourceCatalog
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_recommend_prefers_role_match(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    engine = SourceRecommendationEngine(SwissSourceCatalog.from_xlsx(str(workbook)))

    results = engine.recommend(use_case="parcel", include_legal=False)

    assert results
    assert results[0].connector.compiler_role == "parcel"


def test_recommend_legal_returns_legal_corpus_first(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    engine = SourceRecommendationEngine(SwissSourceCatalog.from_xlsx(str(workbook)))

    results = engine.recommend(use_case="legal", include_maps=False)

    assert results
    assert results[0].connector.connector_kind == "legal_corpus"


def test_recommend_respects_limit(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    engine = SourceRecommendationEngine(SwissSourceCatalog.from_xlsx(str(workbook)))

    results = engine.recommend(limit=1)

    assert len(results) == 1


def test_recommend_adds_territory_reason(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    engine = SourceRecommendationEngine(SwissSourceCatalog.from_xlsx(str(workbook)))

    results = engine.recommend(territory="GE", use_case="parcel", include_legal=False)

    assert results
    assert any(reason.startswith("territory_match=") for reason in results[0].reasons)
