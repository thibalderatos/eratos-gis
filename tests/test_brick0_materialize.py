"""Tests Brique 0 — DatasetMaterializer."""

from __future__ import annotations

import json
import hashlib
import pytest
from pathlib import Path

from eratos.brick0.materialize import (
    DatasetManifestEntry,
    DatasetMaterializer,
    MaterializationManifest,
    MaterializedDataset,
)


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

FIXED_TS = "2026-04-02T12:00:00+00:00"

JOB_A = {"job_id": "wfs:sitg-parcelles", "connector_name": "SITG WFS", "features": 120}
JOB_B = {"job_id": "arcgis:asit-zones",  "connector_name": "ASIT ArcGIS", "records": 88}


@pytest.fixture
def mat(tmp_path) -> DatasetMaterializer:
    return DatasetMaterializer(tmp_path)


# ════════════════════════════════════════════════════════════════
# TEST 1 — Materialize + reload
# ════════════════════════════════════════════════════════════════

def test_materialize_and_reload(mat):
    manifest = mat.materialize([JOB_A], run_id="run-001", territory="GE",
                               dataset_type="wfs", materialized_at=FIXED_TS)
    assert len(manifest.entries) == 1
    entry = manifest.entries[0]

    ds = mat.load_dataset(entry.dataset_id, territory="GE", dataset_type="wfs")
    assert ds is not None
    assert ds.content["job_id"] == JOB_A["job_id"]
    assert ds.territory == "GE"
    assert ds.dataset_type == "wfs"
    assert ds.materialized_at == FIXED_TS


def test_reload_preserves_full_content(mat):
    payload = {"job_id": "rest:oereb-ge", "features": [1, 2, 3], "nested": {"k": "v"}}
    manifest = mat.materialize([payload], run_id="r1", territory="GE",
                               dataset_type="rest", materialized_at=FIXED_TS)
    entry = manifest.entries[0]
    ds = mat.load_dataset(entry.dataset_id, "GE", "rest")
    assert ds.content == payload


def test_load_dataset_missing_returns_none(mat):
    result = mat.load_dataset("nonexistent_id", "GE", "wfs")
    assert result is None


# ════════════════════════════════════════════════════════════════
# TEST 2 — Manifest correct
# ════════════════════════════════════════════════════════════════

def test_manifest_run_id(mat):
    manifest = mat.materialize([JOB_A], run_id="run-42", territory="VD",
                               dataset_type="arcgis", materialized_at=FIXED_TS)
    assert manifest.run_id == "run-42"
    assert manifest.manifest_id == "run-42"


def test_manifest_entry_count(mat):
    manifest = mat.materialize([JOB_A, JOB_B], run_id="run-multi",
                               materialized_at=FIXED_TS)
    assert len(manifest.entries) == 2


def test_manifest_to_dict_fields(mat):
    manifest = mat.materialize([JOB_A], run_id="r1", territory="GE",
                               materialized_at=FIXED_TS)
    d = manifest.to_dict()
    for key in ("manifest_id", "run_id", "created_at", "entries", "entry_count"):
        assert key in d
    assert d["entry_count"] == 1
    assert d["created_at"] == FIXED_TS


def test_load_manifest(mat):
    mat.materialize([JOB_A], run_id="r-load", territory="GE",
                    dataset_type="wfs", materialized_at=FIXED_TS)
    loaded = mat.load_manifest("r-load")
    assert loaded is not None
    assert loaded.run_id == "r-load"
    assert len(loaded.entries) == 1
    assert loaded.entries[0].territory == "GE"


def test_load_manifest_missing_returns_none(mat):
    assert mat.load_manifest("no-such-run") is None


# ════════════════════════════════════════════════════════════════
# TEST 3 — List datasets
# ════════════════════════════════════════════════════════════════

def test_list_all_datasets(mat):
    mat.materialize([JOB_A], run_id="r1", territory="GE",
                    dataset_type="wfs", materialized_at=FIXED_TS)
    mat.materialize([JOB_B], run_id="r2", territory="VD",
                    dataset_type="arcgis", materialized_at=FIXED_TS)
    entries = mat.list_datasets()
    assert len(entries) == 2


def test_list_filter_by_territory(mat):
    mat.materialize([JOB_A], run_id="r1", territory="GE", materialized_at=FIXED_TS)
    mat.materialize([JOB_B], run_id="r2", territory="VD", materialized_at=FIXED_TS)
    ge = mat.list_datasets(territory="GE")
    assert len(ge) == 1
    assert ge[0].territory == "GE"


def test_list_filter_by_dataset_type(mat):
    mat.materialize([JOB_A], run_id="r1", territory="GE",
                    dataset_type="wfs", materialized_at=FIXED_TS)
    mat.materialize([JOB_B], run_id="r2", territory="GE",
                    dataset_type="arcgis", materialized_at=FIXED_TS)
    wfs = mat.list_datasets(dataset_type="wfs")
    assert len(wfs) == 1
    assert wfs[0].dataset_type == "wfs"


def test_list_empty_graph_returns_empty(mat):
    assert mat.list_datasets() == []


def test_list_idempotent_no_duplicates(mat):
    """Matérialiser deux fois le même job → 1 seule entrée dans l'index."""
    mat.materialize([JOB_A], run_id="r1", territory="GE",
                    dataset_type="wfs", materialized_at=FIXED_TS)
    mat.materialize([JOB_A], run_id="r1", territory="GE",
                    dataset_type="wfs", materialized_at=FIXED_TS)
    entries = mat.list_datasets()
    assert len(entries) == 1


# ════════════════════════════════════════════════════════════════
# TEST 4 — ID stable
# ════════════════════════════════════════════════════════════════

def test_dataset_id_stable_across_runs(mat):
    m1 = mat.materialize([JOB_A], run_id="r1", territory="GE",
                         dataset_type="wfs", materialized_at=FIXED_TS)
    m2 = mat.materialize([JOB_A], run_id="r2", territory="GE",
                         dataset_type="wfs", materialized_at=FIXED_TS)
    assert m1.entries[0].dataset_id == m2.entries[0].dataset_id


def test_dataset_id_differs_by_territory(mat):
    id_ge = DatasetMaterializer._make_dataset_id("wfs:x", "GE", "wfs")
    id_vd = DatasetMaterializer._make_dataset_id("wfs:x", "VD", "wfs")
    assert id_ge != id_vd


def test_dataset_id_differs_by_type(mat):
    id_wfs = DatasetMaterializer._make_dataset_id("svc:x", "GE", "wfs")
    id_arc = DatasetMaterializer._make_dataset_id("svc:x", "GE", "arcgis")
    assert id_wfs != id_arc


def test_dataset_id_is_sha1_prefix():
    job_id, territory, dataset_type = "wfs:sitg", "GE", "wfs"
    key = f"{job_id}|{territory}|{dataset_type}"
    expected = hashlib.sha1(key.encode()).hexdigest()[:16]
    assert DatasetMaterializer._make_dataset_id(job_id, territory, dataset_type) == expected


# ════════════════════════════════════════════════════════════════
# TEST 5 — Path stable
# ════════════════════════════════════════════════════════════════

def test_file_exists_at_expected_path(mat, tmp_path):
    manifest = mat.materialize([JOB_A], run_id="r1", territory="GE",
                               dataset_type="wfs", materialized_at=FIXED_TS)
    entry = manifest.entries[0]
    path = mat._dataset_path(entry.dataset_id, "GE", "wfs")
    assert path.exists()
    assert path.suffix == ".json"


def test_manifest_file_exists(mat, tmp_path):
    mat.materialize([JOB_A], run_id="r-manifest", materialized_at=FIXED_TS)
    manifest_path = mat.materialize_dir / "manifests" / "r-manifest.json"
    assert manifest_path.exists()


def test_index_file_exists_after_materialize(mat):
    mat.materialize([JOB_A], run_id="r1", materialized_at=FIXED_TS)
    assert (mat.materialize_dir / "dataset_index.json").exists()


def test_path_partitioned_by_territory_and_type(mat, tmp_path):
    manifest = mat.materialize([JOB_A], run_id="r1", territory="VD",
                               dataset_type="arcgis", materialized_at=FIXED_TS)
    entry = manifest.entries[0]
    path = mat._dataset_path(entry.dataset_id, "VD", "arcgis")
    # Le chemin doit contenir territory et dataset_type comme composantes
    parts = path.parts
    assert "VD" in parts
    assert "arcgis" in parts


# ════════════════════════════════════════════════════════════════
# TEST 6 — Contenu JSON déterministe
# ════════════════════════════════════════════════════════════════

def test_json_content_deterministic(tmp_path):
    """Même input → même fichier JSON byte-for-byte."""
    mat1 = DatasetMaterializer(tmp_path / "store1")
    mat2 = DatasetMaterializer(tmp_path / "store2")

    mat1.materialize([JOB_A], run_id="r1", territory="GE",
                     dataset_type="wfs", materialized_at=FIXED_TS)
    mat2.materialize([JOB_A], run_id="r1", territory="GE",
                     dataset_type="wfs", materialized_at=FIXED_TS)

    ds_id = DatasetMaterializer._make_dataset_id(JOB_A["job_id"], "GE", "wfs")
    p1 = mat1._dataset_path(ds_id, "GE", "wfs")
    p2 = mat2._dataset_path(ds_id, "GE", "wfs")
    assert p1.read_text() == p2.read_text()


def test_json_is_valid_and_parseable(mat):
    manifest = mat.materialize([JOB_A], run_id="r1", territory="GE",
                               dataset_type="wfs", materialized_at=FIXED_TS)
    entry = manifest.entries[0]
    path = mat._dataset_path(entry.dataset_id, "GE", "wfs")
    parsed = json.loads(path.read_text())
    assert parsed["dataset_id"] == entry.dataset_id
    assert parsed["content"] == JOB_A


def test_to_dict_round_trip_dataset():
    ds = MaterializedDataset(
        dataset_id="abc123",
        territory="GE",
        dataset_type="wfs",
        source_job_id="wfs:test",
        materialized_at=FIXED_TS,
        content={"x": 1},
    )
    restored = MaterializedDataset.from_dict(ds.to_dict())
    assert restored.dataset_id == ds.dataset_id
    assert restored.content == ds.content


def test_to_dict_round_trip_manifest():
    entry = DatasetManifestEntry(
        dataset_id="abc123",
        territory="GE",
        dataset_type="wfs",
        source_job_id="wfs:test",
        materialized_at=FIXED_TS,
    )
    manifest = MaterializationManifest(
        manifest_id="r1", run_id="r1", created_at=FIXED_TS, entries=[entry]
    )
    restored = MaterializationManifest.from_dict(manifest.to_dict())
    assert restored.run_id == "r1"
    assert len(restored.entries) == 1
    assert restored.entries[0].dataset_id == "abc123"
