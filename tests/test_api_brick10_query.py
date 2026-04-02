from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick10 import (
    PredictionState,
    RegulatoryState,
    SimulationState,
    TerritorialObjectStore,
    create_parcel_object,
)


client = TestClient(app)


def _seed(store_dir):
    store = TerritorialObjectStore(store_dir)
    store.save(
        create_parcel_object(
            "GE-1",
            territory="CH_GE",
            context_facts={"canton": "GE", "zone": "Zone5"},
            regulatory=RegulatoryState(zone_code="Zone5"),
            prediction=PredictionState(model_id="m", scores={"ISOS": 0.9}),
            simulation=SimulationState(scenario_id="s1", outcomes={"status": "feasible"}),
            source_refs={"source_run_id": "run-ge"},
        )
    )
    store.save(
        create_parcel_object(
            "VD-1",
            territory="CH_VD",
            context_facts={"canton": "VD", "zone": "ZoneVilla"},
            regulatory=RegulatoryState(zone_code="ZoneVilla"),
            simulation=SimulationState(scenario_id="s2", outcomes={"status": "infeasible"}),
            source_refs={"source_run_id": "run-vd"},
        )
    )


def test_objects_query_filters_by_canton_and_predictions(tmp_path):
    _seed(tmp_path)
    response = client.post(
        "/objects/query",
        json={
            "object_store_dir": str(tmp_path),
            "canton": "GE",
            "has_predictions": True,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["objects"][0]["object_id"] == "GE-1"
    assert payload["summary"]["by_canton"] == {"GE": 1}


def test_objects_query_filters_by_source_run_and_status(tmp_path):
    _seed(tmp_path)
    response = client.post(
        "/objects/query",
        json={
            "object_store_dir": str(tmp_path),
            "source_run_id": "run-vd",
            "simulation_status": "infeasible",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["objects"][0]["object_id"] == "VD-1"
