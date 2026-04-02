from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick0_catalog import _build_minimal_xlsx


def _patch_metadata_session(monkeypatch) -> None:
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
                        "layers": [
                            {"id": 0, "name": "Parcelles cadastrales"},
                            {"id": 1, "name": "Zones d'affectation"},
                        ],
                    }

            return Response()

    monkeypatch.setattr(metadata_module.requests, "Session", Session)


def test_territory_query_plan_returns_capability_plan(tmp_path, monkeypatch) -> None:
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    _patch_metadata_session(monkeypatch)
    client = TestClient(app)

    response = client.post(
        "/territory/query/plan",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "intent": "parcel_geometry",
            "max_jobs_per_use_case": 2,
            "max_jobs_total": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "parcel_geometry"
    assert payload["capability_plan"]["intent"] == "parcel_geometry"
    assert payload["capability_plan"]["steps"]
    assert payload["capability_registry"]["services"]


def test_territory_query_parcel_embeds_capability_plan(tmp_path, monkeypatch) -> None:
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    _patch_metadata_session(monkeypatch)

    from eratos.api import main as api_main
    from eratos.brick0.fetch import ParcelGeometryResponse

    def fake_fetch_parcel_geometry(egrid: str) -> ParcelGeometryResponse:
        return ParcelGeometryResponse(
            egrid=egrid,
            geom={
                "rings": [
                    [
                        [2495016.0, 1114541.7],
                        [2495045.5, 1114562.7],
                        [2495063.5, 1114531.7],
                        [2495016.0, 1114541.7],
                    ]
                ],
                "spatialReference": {"wkid": 2056},
            },
            raw={
                "search": {"attrs": {"label": "Confignon 10729", "detail": "parcel"}},
                "identify": {
                    "results": [
                        {
                            "bbox": [2495016.0, 1114507.8, 2495066.4, 1114562.7],
                            "attributes": {"ak": "GE", "number": "10729", "geoportal_url": "https://map.sitg.ch"},
                        }
                    ]
                },
            },
        )

    monkeypatch.setattr(api_main.geo_fetcher, "fetch_parcel_geometry", fake_fetch_parcel_geometry)
    client = TestClient(app)

    response = client.post(
        "/territory/query/parcel",
        json={
            "egrid": "CH436582634201",
            "workbook_path": str(workbook),
            "fact_overrides": {"zone": "Zone5", "energy_std": "standard"},
            "include_predictions": False,
            "max_jobs_per_use_case": 2,
            "max_jobs_total": 5,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["capability_plan"]["intent"] == "parcel_geometry"
    assert payload["capability_plan"]["steps"]
    assert payload["capability_registry"]["services"]


def test_territory_query_parcel_full_runs_capability_queries(tmp_path, monkeypatch) -> None:
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    _patch_metadata_session(monkeypatch)

    from eratos.api import main as api_main
    from eratos.brick0.fetch import ParcelGeometryResponse

    def fake_fetch_parcel_geometry(egrid: str) -> ParcelGeometryResponse:
        return ParcelGeometryResponse(
            egrid=egrid,
            geom={
                "rings": [
                    [
                        [2495016.0, 1114541.7],
                        [2495045.5, 1114562.7],
                        [2495063.5, 1114531.7],
                        [2495016.0, 1114541.7],
                    ]
                ],
                "spatialReference": {"wkid": 2056},
            },
            raw={
                "search": {"attrs": {"label": "Confignon 10729", "detail": "parcel"}},
                "identify": {
                    "results": [
                        {
                            "bbox": [2495016.0, 1114507.8, 2495066.4, 1114562.7],
                            "attributes": {"ak": "GE", "number": "10729", "geoportal_url": "https://map.sitg.ch"},
                        }
                    ]
                },
            },
        )

    class QuerySession:
        def get(self, url: str, timeout: float = 20.0):
            class Response:
                status_code = 200
                headers = {"content-type": "application/json"}

                def raise_for_status(self):
                    return None

                def json(self):
                    return {"ok": True, "url": url}

            return Response()

    monkeypatch.setattr(api_main.geo_fetcher, "fetch_parcel_geometry", fake_fetch_parcel_geometry)
    monkeypatch.setattr(api_main.requests, "Session", QuerySession)
    client = TestClient(app)

    response = client.post(
        "/territory/query/parcel/full",
        json={
            "egrid": "CH436582634201",
            "workbook_path": str(workbook),
            "intents": ["parcel_geometry", "zoning_lookup"],
            "max_jobs_per_use_case": 2,
            "max_jobs_total": 5,
            "per_intent_limit": 2,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["egrid"] == "CH436582634201"
    assert payload["bbox_2056"] is not None
    assert len(payload["intent_runs"]) == 2
    assert payload["intent_runs"][0]["execution"]["executed_count"] >= 1
