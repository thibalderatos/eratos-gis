from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_recommend_endpoint_prefers_parcel_connector(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.post(
        "/sources/recommend",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "use_case": "parcel",
            "include_legal": False,
            "limit": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] >= 1
    assert payload["recommendations"][0]["connector"]["compiler_role"] == "parcel"


def test_sources_recommend_endpoint_can_target_legal(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.post(
        "/sources/recommend",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "use_case": "legal",
            "include_maps": False,
            "limit": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] >= 1
    assert payload["recommendations"][0]["connector"]["connector_kind"] == "legal_corpus"
