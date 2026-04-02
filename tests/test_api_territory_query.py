from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick0.fetch import ParcelGeometryResponse


def test_territory_query_parcel_by_egrid(monkeypatch) -> None:
    from eratos.api import main as api_main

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
                "search": {
                    "attrs": {
                        "label": "<b>Confignon</b> 10729 (CH 4365 8263 4201)",
                        "detail": "10729 confignon 6618 ch436582634201",
                    }
                },
                "identify": {
                    "results": [
                        {
                            "bbox": [2495016.0, 1114507.8, 2495066.4, 1114562.7],
                            "attributes": {
                                "ak": "GE",
                                "number": "10729",
                                "geoportal_url": "https://map.sitg.ch/?mapresources=CADASTRE",
                            },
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
            "parcel_id": "CH436582634201",
            "fact_overrides": {"zone": "Zone5", "energy_std": "standard"},
            "include_predictions": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["egrid"] == "CH436582634201"
    assert payload["source"]["canton"] == "GE"
    assert payload["facts"]["zone"] == "Zone5"
    assert payload["geometry"]["geom"]["spatialReference"]["wkid"] == 2056
    assert payload["compiled"]["reasoning_report"]["queries"]["H_max_m"]["final_decision"]["value"] == 10.0
