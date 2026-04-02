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


def test_compile_from_source_run_returns_end_to_end_payload(tmp_path):
    _seed_ge_run(tmp_path, "ge-run")

    response = client.post(
        "/compile/from-source-run",
        json={
            "store_dir": str(tmp_path),
            "run_id": "ge-run",
            "parcel_id": "P_TARGET",
            "parcel_label": "Parcelle cible",
            "include_predictions": True,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["context"]["facts"]["canton"] == "GE"
    assert payload["reasoning_report"]["queries"]["IUS"]["final_decision"]["value"] == 0.25
    assert payload["dsl_solution"]["status"] == "feasible"
    assert payload["report"]["executive_summary"]["decision"] in {"GO", "REVIEW", "NO_GO"}


def test_compile_from_source_run_returns_not_found_error(tmp_path):
    response = client.post(
        "/compile/from-source-run",
        json={
            "store_dir": str(tmp_path),
            "run_id": "missing",
            "parcel_id": "P_TARGET",
        },
    )
    assert response.status_code == 404
    payload = response.json()
    assert payload["detail"]["code"] == "stored_run_not_found"
