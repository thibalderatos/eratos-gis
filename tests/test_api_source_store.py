from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_store_save_and_load_endpoints(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    store_dir = tmp_path / "store"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    save = client.post(
        "/sources/store/save",
        json={
            "workbook_path": str(workbook),
            "store_dir": str(store_dir),
            "territory": "GE",
            "use_case": "parcel",
            "include_legal": False,
            "run_id": "demo-run",
            "stored_at": "2026-04-02T10:00:00+00:00",
        },
    )
    assert save.status_code == 200
    assert save.json()["run_id"] == "demo-run"

    load = client.post(
        "/sources/store/load",
        json={"store_dir": str(store_dir), "run_id": "demo-run"},
    )
    assert load.status_code == 200
    assert load.json()["run"]["run_id"] == "demo-run"


def test_sources_store_list_endpoint_returns_entries(tmp_path):
    workbook = tmp_path / "catalog.xlsx"
    store_dir = tmp_path / "store"
    _build_minimal_xlsx(workbook)
    client = TestClient(app)

    client.post(
        "/sources/store/save",
        json={
            "workbook_path": str(workbook),
            "store_dir": str(store_dir),
            "territory": "GE",
            "use_case": "parcel",
            "include_legal": False,
            "run_id": "demo-run-2",
            "stored_at": "2026-04-02T11:00:00+00:00",
        },
    )

    listed = client.post("/sources/store/list", json={"store_dir": str(store_dir)})
    assert listed.status_code == 200
    assert listed.json()["count"] >= 1
