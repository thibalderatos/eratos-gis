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


def _seed_objects(store_dir):
    store = TerritorialObjectStore(store_dir)
    store.save(
        create_parcel_object(
            "OBJ-GE",
            territory="CH_GE",
            context_facts={"canton": "GE", "zone": "Zone5"},
            regulatory=RegulatoryState(
                zone_code="Zone5",
                active_rules=["LCI GE Art.59", "ATA/2019/00832 — confirmé TF 1C_451/2019"],
                constraints={"IUS": 0.25},
            ),
            prediction=PredictionState(model_id="m", scores={"ISOS": 0.9}),
            simulation=SimulationState(scenario_id="s1", outcomes={"status": "feasible"}),
            source_refs={"source_run_id": "ge-run"},
            lineage={"dataset_version_ref": "source_run_jobs:CH_GE:ingestion_job:000001"},
        )
    )
    store.save(
        create_parcel_object(
            "OBJ-VD",
            territory="CH_VD",
            context_facts={"canton": "VD", "zone": "ZoneVilla"},
            regulatory=RegulatoryState(
                zone_code="ZoneVilla",
                active_rules=["LATC VD Art.79"],
                constraints={"IUS": 0.4},
            ),
            simulation=SimulationState(scenario_id="s2", outcomes={"status": "infeasible"}),
            source_refs={"source_run_id": "vd-run"},
        )
    )


def test_recompute_plan_for_source_change(tmp_path):
    _seed_objects(tmp_path)
    response = client.post(
        "/recompute/plan",
        json={
            "object_store_dir": str(tmp_path),
            "changed_dependencies": [{"kind": "source", "ref_id": "ge-run"}],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["plan"]["candidates"][0]["object_id"] == "OBJ-GE"


def test_recompute_plan_for_dataset_and_jurisprudence_change(tmp_path):
    _seed_objects(tmp_path)
    response = client.post(
        "/recompute/plan",
        json={
            "object_store_dir": str(tmp_path),
            "changed_dependencies": [
                {"kind": "dataset", "ref_id": "source_run_jobs:CH_GE:ingestion_job:000001"},
                {"kind": "jurisprudence", "ref_id": "ATA/2019/00832 — confirmé TF 1C_451/2019"},
            ],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    candidate = payload["plan"]["candidates"][0]
    assert candidate["object_id"] == "OBJ-GE"
    assert len(candidate["triggered_by"]) == 2
