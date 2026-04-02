from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick10 import TerritorialObjectStore, create_parcel_object


client = TestClient(app)


def test_copilot_plan_reasoning():
    response = client.post(
        "/copilot/plan",
        json={"signals": ["reasoning"]},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent_kind"] == "reasoning"
    assert payload["plan"]["steps"][0]["operation"] == "validate_context"


def test_copilot_query_simulation():
    response = client.post(
        "/copilot/query",
        json={
            "signals": ["scenario"],
            "parcel_id": "P1",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
                "energy_std": "standard",
            },
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent_kind"] == "simulation"
    assert payload["result"]["simulation"]["status"] == "feasible"


def test_copilot_query_object_lookup(tmp_path):
    store = TerritorialObjectStore(tmp_path)
    store.save(
        create_parcel_object(
            "OBJ-1",
            territory="CH_GE",
            context_facts={"canton": "GE", "zone": "Zone5"},
        )
    )

    response = client.post(
        "/copilot/query",
        json={
            "signals": ["parcel"],
            "object_store_dir": str(tmp_path),
            "facts": {"canton": "GE", "zone": "Zone5"},
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent_kind"] == "object_lookup"
    assert payload["result"]["count"] == 1
    assert payload["result"]["objects"][0]["object_id"] == "OBJ-1"


def test_copilot_query_source_lookup():
    response = client.post(
        "/copilot/query",
        json={
            "signals": ["source", "catalog"],
            "facts": {"canton": "GE"},
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent_kind"] == "source_lookup"
    assert "sources" in payload["result"]
