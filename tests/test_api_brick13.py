from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from eratos.brick0 import IngestionRunStore


client = TestClient(app)


def _seed_run(store_dir, run_id: str):
    store = IngestionRunStore(store_dir)
    store.save(
        run_id=run_id,
        stored_at="2026-04-02T10:00:00+00:00",
        payload={
            "executed_count": 2,
            "skipped_count": 1,
            "summary": "seed",
            "groups": {"ogc_services": 2, "legal": 1},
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
            "skipped_jobs": [
                {
                    "job_id": "wms:ge-rdppf",
                    "execution_mode": "manual_review",
                    "status": "skipped",
                    "batch_group": "legal",
                    "connector_name": "SITG GE — RDPPF WMS",
                    "endpoint": "https://ge.example/rdppf/WMS",
                    "score": 70,
                    "message": "manual review",
                }
            ],
        },
    )


def test_materialize_dataset_from_source_run_and_reload(tmp_path):
    run_store = tmp_path / "runs"
    dataset_store = tmp_path / "datasets"
    _seed_run(run_store, "ge-run")

    materialize = client.post(
        "/datasets/materialize/from-source-run",
        json={
            "store_dir": str(run_store),
            "dataset_store_dir": str(dataset_store),
            "run_id": "ge-run",
            "dataset_id": "source_run_jobs",
            "territory": "CH_GE",
            "record_type": "ingestion_job",
            "storage_format": "jsonl",
        },
    )
    assert materialize.status_code == 200
    payload = materialize.json()
    assert payload["dataset"]["row_count"] == 3
    assert payload["version"]["version_id"] == "000001"

    loaded = client.post(
        "/datasets/load",
        json={
            "dataset_store_dir": str(dataset_store),
            "dataset_id": "source_run_jobs",
            "territory": "CH_GE",
            "record_type": "ingestion_job",
        },
    )
    assert loaded.status_code == 200
    loaded_payload = loaded.json()
    assert loaded_payload["dataset"]["row_count"] == 3
    assert len(loaded_payload["dataset"]["records"]) == 3


def test_list_dataset_versions(tmp_path):
    run_store = tmp_path / "runs"
    dataset_store = tmp_path / "datasets"
    _seed_run(run_store, "ge-run")

    for _ in range(2):
        response = client.post(
            "/datasets/materialize/from-source-run",
            json={
                "store_dir": str(run_store),
                "dataset_store_dir": str(dataset_store),
                "run_id": "ge-run",
                "dataset_id": "source_run_jobs",
                "territory": "CH_GE",
                "record_type": "ingestion_job",
                "storage_format": "jsonl",
            },
        )
        assert response.status_code == 200

    versions = client.post(
        "/datasets/versions",
        json={
            "dataset_store_dir": str(dataset_store),
            "dataset_id": "source_run_jobs",
            "territory": "CH_GE",
            "record_type": "ingestion_job",
        },
    )
    assert versions.status_code == 200
    payload = versions.json()
    assert payload["versions"] == ["000001", "000002"]
