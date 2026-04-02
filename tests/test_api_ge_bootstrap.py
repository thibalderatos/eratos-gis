from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_bootstrap_ge_full_runs_end_to_end(tmp_path, monkeypatch):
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
        "/bootstrap/ge/full",
        json={
            "workbook_path": str(workbook),
            "parcel_id": "P_GE_BOOT",
            "parcel_label": "Parcelle GE bootstrap",
            "run_store_dir": str(tmp_path / "runs"),
            "dataset_store_dir": str(tmp_path / "datasets"),
            "object_store_dir": str(tmp_path / "objects"),
            "execution_mode": "live",
            "max_jobs_per_use_case": 2,
            "max_jobs_total": 5,
            "include_predictions": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["territory"] == "GE"
    assert payload["stored_run"]["run_id"] == "ge-bootstrap-p_ge_boot"
    assert payload["dataset_version"]["version_id"]
    assert payload["compiled_object"]["object_id"] == "P_GE_BOOT"
    assert payload["compiled_object"]["context"]["facts"]["canton"] == "GE"
    assert payload["compiled_object"]["dsl_solution"]["status"] == "feasible"
