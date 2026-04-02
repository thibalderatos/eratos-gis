from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_catalog_endpoint_returns_summary(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.get("/sources/catalog", params={"workbook_path": str(workbook)})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_sheets"] == 2
    assert payload["compiler_ready_count"] == 2


def test_sources_maps_endpoint_returns_map_connectors(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.get("/sources/maps", params={"workbook_path": str(workbook)})

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["connectors"][0]["connector_kind"] == "arcgis"


def test_sources_legal_endpoint_returns_legal_connectors(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.get("/sources/legal", params={"workbook_path": str(workbook)})

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["connectors"][0]["connector_kind"] == "legal_corpus"
