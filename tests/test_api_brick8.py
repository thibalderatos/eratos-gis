from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick6.solver import PARCELLE_ENFER_DSL


def test_report_endpoint_returns_go_review_or_no_go():
    client = TestClient(app)

    compile_dsl_response = client.post(
        "/compile/dsl",
        json={
            "parcel_id": "P_TARGET",
            "dsl_text": PARCELLE_ENFER_DSL,
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
                "energy_std": "THPE",
                "pdcom_densification": True,
                "plq_height_m": None,
                "roof_type": "standard",
            },
            "deposit_date": "2023-03-01",
            "include_predictions": True,
        },
    )
    assert compile_dsl_response.status_code == 200
    compiled = compile_dsl_response.json()

    portfolio_response = client.post(
        "/compile/portfolio",
        json={
            "scenarios": [
                {
                    "id": "SAFE",
                    "label": "Safe",
                    "surface_m2": 850,
                    "cout_construction_chf": 2_000_000,
                    "revenu_projete_chf": 2_800_000,
                    "risque_reglementaire": 0.10,
                    "confiance_juridique": 0.90,
                    "notes": "Scenario prudent",
                },
                {
                    "id": "BALANCED",
                    "label": "Balanced",
                    "surface_m2": 1100,
                    "cout_construction_chf": 2_700_000,
                    "revenu_projete_chf": 4_000_000,
                    "risque_reglementaire": 0.25,
                    "confiance_juridique": 0.78,
                    "notes": "Scenario equilibre",
                },
            ]
        },
    )
    assert portfolio_response.status_code == 200
    portfolio = portfolio_response.json()["portfolio"]

    report_response = client.post(
        "/report",
        json={
            "parcel_id": "P_TARGET",
            "parcel_label": "Parcelle demo",
            "reasoning": compiled["reasoning_report"]["queries"]["IUS"],
            "dsl_solution": compiled["dsl_solution"],
            "predicted_constraints": compiled["predicted_constraints"],
            "portfolio": portfolio,
        },
    )

    assert report_response.status_code == 200
    payload = report_response.json()
    assert payload["executive_summary"]["decision"] in {"GO", "REVIEW", "NO-GO"}
    assert payload["executive_summary"]["headline"]
    assert payload["recommended_action"]


def test_report_endpoint_supports_minimal_payload():
    client = TestClient(app)

    response = client.post(
        "/report",
        json={
            "parcel_id": "MINIMAL-001",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["parcel_id"] == "MINIMAL-001"
    assert payload["executive_summary"]["decision"] in {"GO", "REVIEW", "NO-GO"}
