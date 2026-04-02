from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_run_plan_endpoint_returns_execution_summary(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.post(
        "/sources/run-plan",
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
    assert "plan" in payload
    assert "run" in payload
    assert payload["run"]["executed_count"] >= 1


def test_sources_run_plan_endpoint_reports_skips_when_present(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.post(
        "/sources/run-plan",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "use_case": "maps",
            "include_legal": False,
            "max_jobs": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["run"]["executed_count"] + payload["run"]["skipped_count"] >= 1
