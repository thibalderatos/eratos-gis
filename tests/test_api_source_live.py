from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_run_live_endpoint_returns_live_run(tmp_path, monkeypatch):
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
        "/sources/run-live",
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
    assert "live_run" in payload
    assert payload["live_run"]["executed_count"] >= 1


def test_sources_run_live_endpoint_returns_failures_when_network_breaks(tmp_path, monkeypatch):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    import requests
    from eratos.brick0 import network_runner as network_runner_module

    class Session:
        def get(self, url: str, timeout: float = 20.0):
            raise requests.RequestException("boom")

    monkeypatch.setattr(network_runner_module.requests, "Session", Session)
    client = TestClient(app)

    response = client.post(
        "/sources/run-live",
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
    assert payload["live_run"]["failed_count"] >= 1
