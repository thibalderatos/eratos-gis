from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick6.solver import PARCELLE_ENFER_DSL


def test_solve_dsl_endpoint_returns_feasible_solution():
    client = TestClient(app)

    response = client.post(
        "/solve/dsl",
        json={"dsl_text": PARCELLE_ENFER_DSL},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "feasible"
    assert payload["objective"]["variable"] == "SBP"
    assert payload["objective"]["value"] == 128.0
    assert payload["values"]["D"] >= 6.0


def test_compile_dsl_endpoint_aggregates_reasoning_and_solver():
    client = TestClient(app)

    response = client.post(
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

    assert response.status_code == 200
    payload = response.json()
    assert payload["reasoning_report"]["queries"]["IUS"]["final_decision"]["value"] == 0.48
    assert payload["dsl_solution"]["status"] == "feasible"
    assert payload["dsl_solution"]["objective"]["value"] == 128.0
    assert any(item["object_node"] == "ISOS" for item in payload["predicted_constraints"])
