from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_profile_ge_returns_multi_use_case_plan(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    response = client.get(
        "/sources/profile/ge",
        params={
            "workbook_path": str(workbook),
            "max_jobs_per_use_case": 2,
            "max_jobs_total": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["territory"] == "GE"
    assert payload["use_cases"] == ["parcel", "zoning", "legal_text", "jurisprudence", "risk"]
    assert payload["total_jobs"] <= 5


def test_sources_profile_ge_run_live_returns_live_run(tmp_path, monkeypatch):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    from eratos.brick0 import network_runner as network_runner_module

    class Response:
        status_code = 200
        text = '{"ok": true}'
        headers = {"content-type": "application/json"}

        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True}

    class Session:
        def get(self, url: str, timeout: float = 20.0):
            return Response()

    monkeypatch.setattr(network_runner_module.requests, "Session", Session)
    client = TestClient(app)

    response = client.post(
        "/sources/profile/ge/run-live",
        params={
            "workbook_path": str(workbook),
            "max_jobs_per_use_case": 2,
            "max_jobs_total": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["territory"] == "GE"
    assert "live_run" in payload
    assert payload["live_run"]["executed_count"] >= 1
