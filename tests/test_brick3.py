import pytest
from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick3.engine import EratosReasoningEngine
from tests.golden_dataset import GOLDEN_DATASET


@pytest.mark.parametrize("case", GOLDEN_DATASET, ids=[case["id"] for case in GOLDEN_DATASET])
def test_golden_dataset(case):
    engine = EratosReasoningEngine()
    result = engine.query(case["metric"], case["facts"], parcel_id="CH976380396516")

    assert result["final_decision"]["value"] == case["expected"]
    assert result["query"] == case["metric"]
    assert result["parcel_id"] == "CH976380396516"


def test_gd07_marks_plq_as_defeated():
    engine = EratosReasoningEngine()
    result = engine.query(
        "H_max_m",
        {
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 820,
            "energy_std": "standard",
            "pdcom_densification": False,
            "plq_height_m": 14.0,
            "roof_type": "terrasse",
        },
        parcel_id="CH976380396516",
    )

    plq_step = next(step for step in result["reasoning_steps"] if step["rule"] == "PLQ_height_override")
    assert plq_step["status"] == "defeated"
    assert plq_step["defeated_by"] == "ATA_2019_roof_terrace_defeater"


def test_reason_endpoint_returns_proof_tree():
    client = TestClient(app)

    response = client.post(
        "/reason",
        json={
            "parcel_id": "CH976380396516",
            "metric": "IUS",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
                "energy_std": "THPE",
                "pdcom_densification": True,
                "plq_height_m": None,
                "roof_type": "standard",
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["final_decision"]["value"] == 0.48
    assert payload["query"] == "IUS"
    assert payload["reasoning_steps"]

