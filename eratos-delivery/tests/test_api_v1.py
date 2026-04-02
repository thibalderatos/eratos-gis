"""Tests — /v1 delivery API routes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from eratos.api.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ERATOS_STORE_DIR", str(tmp_path / "store"))
    return TestClient(app)


def test_v1_store_roundtrip(client):
    r = client.post(
        "/v1/store/runs",
        json={"run_id": "x1", "payload": {"executed_count": 1, "skipped_count": 0}},
    )
    assert r.status_code == 200
    assert r.json()["run_id"] == "x1"

    r2 = client.get("/v1/store/runs/x1")
    assert r2.status_code == 200
    assert r2.json()["payload"]["executed_count"] == 1


def test_v1_lineage_trace(client):
    body = {
        "target_id": "REA",
        "nodes": [
            {"node_id": "SR", "node_type": "source_run"},
            {"node_id": "REA", "node_type": "reasoning"},
        ],
        "edges": [{"source_id": "SR", "target_id": "REA", "edge_type": "generated"}],
    }
    r = client.post("/v1/lineage/trace", json=body)
    assert r.status_code == 200
    assert r.json()["forward_node_ids"] == ["SR", "REA"]


def test_v1_geometry_setback(client):
    r = client.post(
        "/v1/geometry/setback",
        json={"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10, "left": 2, "right": 2, "bottom": 2, "top": 2},
    )
    assert r.status_code == 200
    assert r.json()["is_buildable"] is True


def test_v1_recompute_plan(client):
    r = client.post(
        "/v1/recompute/plan",
        json={
            "objects": [
                {
                    "object_id": "O1",
                    "priority": 1,
                    "dependencies": [{"kind": "source", "ref_id": "S1"}],
                }
            ],
            "changed_dependencies": [{"kind": "source", "ref_id": "S1"}],
        },
    )
    assert r.status_code == 200
    assert len(r.json()["candidates"]) == 1


def test_v1_copilot_plan(client):
    r = client.post("/v1/copilot/plan", json={"signals": ["parcel"]})
    assert r.status_code == 200
    assert r.json()["intent_kind"] == "object_lookup"


def test_v1_datasets_golden(client):
    r = client.get("/v1/datasets/golden")
    assert r.status_code == 200
    assert r.json()["count"] == 7


def test_v1_benchmark_golden(client):
    r = client.post("/v1/benchmark/golden")
    assert r.status_code == 200
    data = r.json()
    assert data["mean_precision"] >= 0.0
    assert len(data["results"]) == 7
    for row in data["results"]:
        assert row["regulatory_exact_match"] is True
