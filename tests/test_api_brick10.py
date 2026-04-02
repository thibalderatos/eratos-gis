from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick0 import IngestionRunStore


client = TestClient(app)


def _seed_ge_run(store_dir, run_id: str):
    store = IngestionRunStore(store_dir)
    store.save(
        run_id=run_id,
        stored_at="2026-04-02T10:00:00+00:00",
        payload={
            "executed_count": 2,
            "skipped_count": 0,
            "summary": "seed",
            "groups": {"ogc_services": 2},
            "executed_jobs": [
                {
                    "job_id": "arcgis:ge-cadastre",
                    "execution_mode": "executable_now",
                    "status": "executed",
                    "batch_group": "ogc_services",
                    "connector_name": "Ville de Genève — Cadastre REST",
                    "endpoint": "https://ge.example/cadastre/MapServer",
                    "score": 95,
                    "message": "ok",
                },
                {
                    "job_id": "wfs:ge-zones",
                    "execution_mode": "executable_now",
                    "status": "executed",
                    "batch_group": "ogc_services",
                    "connector_name": "GE — PLQ WFS",
                    "endpoint": "https://ge.example/plq?service=WFS",
                    "score": 90,
                    "message": "ok",
                },
            ],
            "skipped_jobs": [],
        },
    )


def test_compile_from_source_run_store_object_persists_parcel_object(tmp_path):
    run_store = tmp_path / "runs"
    object_store = tmp_path / "objects"
    _seed_ge_run(run_store, "ge-run")

    response = client.post(
        "/compile/from-source-run/store-object",
        json={
            "store_dir": str(run_store),
            "object_store_dir": str(object_store),
            "run_id": "ge-run",
            "parcel_id": "P_TARGET",
            "parcel_label": "Parcelle cible",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["stored_object"]["object_id"] == "P_TARGET"
    assert payload["stored_object"]["territory"] == "CH_GE"
    assert payload["stored_object"]["regulatory"]["zone_code"] == "Zone5"
    assert payload["stored_object"]["simulation"]["outcomes"]["status"] == "feasible"
    assert payload["geometry_envelope"]["parcel_id"] == "P_TARGET"
    assert "buildable_area" in payload["geometry_envelope"]
    assert "parcel_polygon" in payload["stored_object"]["geometry_refs"]
    assert "build_envelope" in payload["stored_object"]["geometry_refs"]
    assert payload["stored_object"]["lineage"]["pipeline"] == "source_run->context->reasoning->dsl->report->object"
    assert len(payload["stored_object"]["lineage"]["graph"]["nodes"]) == 6
    assert len(payload["stored_object"]["lineage"]["graph"]["edges"]) == 6
    assert "prov_json" in payload["stored_object"]["lineage"]
    assert "entity" in payload["stored_object"]["lineage"]["prov_json"]
    assert "prov_text" in payload["stored_object"]["lineage"]
    assert "entity(" in payload["stored_object"]["lineage"]["prov_text"]
    assert "prov_json" in payload
    assert "entity" in payload["prov_json"]
    assert "prov_document" in payload
    assert payload["provenance_trace"]["forward_node_ids"][0] == "ge-run"
    assert payload["provenance_trace"]["forward_node_ids"][-1] == "P_TARGET"


def test_objects_load_and_list_roundtrip(tmp_path):
    run_store = tmp_path / "runs"
    object_store = tmp_path / "objects"
    _seed_ge_run(run_store, "ge-run")

    store_response = client.post(
        "/compile/from-source-run/store-object",
        json={
            "store_dir": str(run_store),
            "object_store_dir": str(object_store),
            "run_id": "ge-run",
            "parcel_id": "P_TARGET",
            "parcel_label": "Parcelle cible",
        },
    )
    assert store_response.status_code == 200

    load_response = client.post(
        "/objects/load",
        json={
            "object_store_dir": str(object_store),
            "object_id": "P_TARGET",
        },
    )
    assert load_response.status_code == 200
    loaded = load_response.json()["object"]
    assert loaded is not None
    assert loaded["object_id"] == "P_TARGET"

    list_response = client.post(
        "/objects/list",
        json={
            "object_store_dir": str(object_store),
            "territory": "CH_GE",
        },
    )
    assert list_response.status_code == 200
    rows = list_response.json()["objects"]
    assert len(rows) == 1
    assert rows[0]["object_id"] == "P_TARGET"
