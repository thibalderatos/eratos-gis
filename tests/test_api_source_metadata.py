from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_sources_metadata_harvest_endpoint(monkeypatch) -> None:
    from eratos.brick0 import metadata as metadata_module

    class Session:
        def get(self, url: str, timeout: float = 20.0):
            class Response:
                headers = {"content-type": "application/json"}

                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "mapName": "Cadastre GE",
                        "layers": [{"id": 0, "name": "Parcelles"}],
                    }

            return Response()

    monkeypatch.setattr(metadata_module.requests, "Session", Session)
    client = TestClient(app)

    response = client.post(
        "/sources/metadata/harvest",
        json={
            "name": "Cadastre ArcGIS",
            "endpoint": "https://example.test/arcgis/rest/services/Cadastre/MapServer",
            "connector_kind": "arcgis",
            "compiler_role": "parcel",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service_title"] == "Cadastre GE"
    assert payload["layers_count"] == 1


def test_sources_profile_ge_metadata_endpoint(tmp_path, monkeypatch) -> None:
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    from eratos.brick0 import metadata as metadata_module

    class Session:
        def get(self, url: str, timeout: float = 20.0):
            class Response:
                headers = {"content-type": "application/json"}
                text = ""

                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "mapName": "Cadastre GE",
                        "layers": [{"id": 0, "name": "Parcelles"}],
                    }

            return Response()

    monkeypatch.setattr(metadata_module.requests, "Session", Session)
    client = TestClient(app)

    response = client.get(
        "/sources/profile/ge/metadata",
        params={
            "workbook_path": str(workbook),
            "max_jobs_per_use_case": 2,
            "max_jobs_total": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["territory"] == "GE"
    assert payload["harvested_count"] >= 1
    assert payload["harvested"][0]["status"] in {"ok", "error", "unsupported"}
