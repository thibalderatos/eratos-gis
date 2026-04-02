from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_ingest_plan_endpoint_returns_jobs(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.post(
        "/sources/ingest-plan",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "use_case": "parcel",
            "include_legal": False,
            "max_jobs": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_jobs"] >= 1
    assert payload["executable_now_count"] >= 1


def test_sources_ingest_plan_endpoint_respects_limit(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.post(
        "/sources/ingest-plan",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "use_case": "maps",
            "max_jobs": 1,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_jobs"] == 1
