from __future__ import annotations

from fastapi.testclient import TestClient

import eratos.api.main as api_main
from eratos.telemetry import TelemetryStore
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_events_recent_returns_logged_ontology_event(tmp_path):
    api_main.telemetry_store = TelemetryStore(str(tmp_path / "events.jsonl"))
    client = TestClient(api_main.app)

    learn_response = client.post("/ontology/learn")
    assert learn_response.status_code == 200

    events_response = client.post(
        "/events/recent",
        json={"limit": 10, "category": "ontology"},
    )
    assert events_response.status_code == 200
    payload = events_response.json()
    assert payload["count"] >= 1
    assert payload["events"][0]["category"] == "ontology"
    assert payload["events"][0]["action"] == "learn"


def test_events_recent_returns_logged_ingestion_store_save(tmp_path):
    api_main.telemetry_store = TelemetryStore(str(tmp_path / "events.jsonl"))
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(api_main.app)

    save_response = client.post(
        "/sources/store/save",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "use_case": "parcel",
            "include_legal": True,
            "include_maps": True,
            "max_jobs": 5,
            "store_dir": str(tmp_path / "runs"),
            "run_id": "ge-parcel-test",
        },
    )
    assert save_response.status_code == 200

    events_response = client.post(
        "/events/recent",
        json={"limit": 10, "category": "ingestion"},
    )
    assert events_response.status_code == 200
    payload = events_response.json()
    assert payload["count"] >= 1
    assert payload["events"][0]["action"] == "store_save"
    assert payload["events"][0]["payload"]["run_id"] == "ge-parcel-test"


def test_events_recent_returns_logged_dataset_materialization(tmp_path):
    api_main.telemetry_store = TelemetryStore(str(tmp_path / "events.jsonl"))
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    client = TestClient(api_main.app)

    save_response = client.post(
        "/sources/store/save",
        json={
            "workbook_path": str(workbook),
            "territory": "GE",
            "use_case": "parcel",
            "include_legal": True,
            "include_maps": True,
            "max_jobs": 5,
            "store_dir": str(tmp_path / "runs"),
            "run_id": "ge-parcel-materialize",
        },
    )
    assert save_response.status_code == 200

    materialize_response = client.post(
        "/datasets/materialize/from-source-run",
        json={
            "store_dir": str(tmp_path / "runs"),
            "run_id": "ge-parcel-materialize",
            "dataset_store_dir": str(tmp_path / "datasets"),
            "dataset_id": "source_run_jobs",
            "territory": "CH_GE",
            "record_type": "ingestion_job",
            "storage_format": "json",
        },
    )
    assert materialize_response.status_code == 200

    events_response = client.post(
        "/events/recent",
        json={"limit": 10, "category": "dataset"},
    )
    assert events_response.status_code == 200
    payload = events_response.json()
    assert payload["count"] >= 1
    assert payload["events"][0]["action"] == "materialize_from_source_run"
    assert payload["events"][0]["payload"]["run_id"] == "ge-parcel-materialize"


def test_events_health_returns_category_aggregates(tmp_path):
    api_main.telemetry_store = TelemetryStore(str(tmp_path / "events.jsonl"))
    client = TestClient(api_main.app)

    learn_response = client.post("/ontology/learn")
    assert learn_response.status_code == 200

    compile_response = client.post(
        "/compile",
        json={
            "parcel_id": "P_HEALTH",
            "metric": "IUS",
            "facts": {"canton": "GE", "zone": "Zone5", "area_m2": 800},
            "include_predictions": False,
        },
    )
    assert compile_response.status_code == 200

    health_response = client.get("/events/health")
    assert health_response.status_code == 200
    payload = health_response.json()
    assert payload["events_total"] >= 2
    assert payload["categories"]["ontology"] >= 1
    assert payload["categories"]["compile"] >= 1
    assert payload["last_event_at"] is not None


def test_events_health_prometheus_returns_metrics_text(tmp_path):
    api_main.telemetry_store = TelemetryStore(str(tmp_path / "events.jsonl"))
    client = TestClient(api_main.app)

    learn_response = client.post("/ontology/learn")
    assert learn_response.status_code == 200

    metrics_response = client.get("/events/health/prometheus")
    assert metrics_response.status_code == 200
    assert "text/plain" in metrics_response.headers["content-type"]
    body = metrics_response.text
    assert "eratos_telemetry_events_total" in body
    assert 'category="ontology"' in body


def test_events_health_prometheus_returns_text_metrics(tmp_path):
    api_main.telemetry_store = TelemetryStore(str(tmp_path / "events.jsonl"))
    client = TestClient(api_main.app)

    learn_response = client.post("/ontology/learn")
    assert learn_response.status_code == 200

    response = client.get("/events/health/prometheus")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "eratos_telemetry_events_total" in body
    assert 'eratos_telemetry_category_events_total{category="ontology"}' in body
    assert "eratos_telemetry_last_event_timestamp_seconds" in body
