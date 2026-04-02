from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app


client = TestClient(app)


def test_benchmark_run_perfect_regulatory_match():
    response = client.post(
        "/benchmark/run",
        json={
            "cases": [
                {
                    "case_id": "ge_ius_base",
                    "parcel_id": "P1",
                    "metric": "IUS",
                    "facts": {
                        "canton": "GE",
                        "zone": "Zone5",
                        "area_m2": 820,
                        "energy_std": "standard",
                        "pdcom_densification": False,
                        "plq_height_m": None,
                        "roof_type": "standard",
                    },
                    "expected_items": ["LCI GE Art.59 al.1"],
                    "expected_regulatory": {
                        "IUS": 0.25,
                        "source": "LCI GE Art.59 al.1",
                    },
                }
            ]
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    result = payload["report"]["results"][0]
    assert result["regulatory_exact_match"] is True
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0


def test_benchmark_run_two_cases_returns_sorted_report():
    response = client.post(
        "/benchmark/run",
        json={
            "cases": [
                {
                    "case_id": "b",
                    "parcel_id": "P2",
                    "metric": "H_max_m",
                    "facts": {
                        "canton": "GE",
                        "zone": "Zone5",
                        "area_m2": 820,
                        "energy_std": "standard",
                        "pdcom_densification": False,
                        "plq_height_m": None,
                        "roof_type": "standard",
                    },
                    "expected_items": ["LCI GE Art.26"],
                    "expected_regulatory": {
                        "H_max_m": 10.0,
                        "source": "LCI GE Art.26",
                    },
                },
                {
                    "case_id": "a",
                    "parcel_id": "P3",
                    "metric": "IUS",
                    "facts": {
                        "canton": "VD",
                        "zone": "ZoneVilla",
                        "area_m2": 900,
                        "energy_std": "Minergie_P",
                        "ius_pga_communal": 0.4,
                        "h_pga_communal": 7.0,
                    },
                    "expected_items": ["LATC VD Art.79 al.3"],
                    "expected_regulatory": {
                        "IUS": 0.46,
                        "source": "LATC VD Art.79 al.3",
                    },
                },
            ]
        },
    )
    assert response.status_code == 200
    payload = response.json()
    case_ids = [row["case_id"] for row in payload["report"]["results"]]
    assert case_ids == ["a", "b"]
