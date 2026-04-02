"""Tests Brique 13 — Canonical Dataset Materialization Engine."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eratos.brick13 import (
    CanonicalDataset,
    DatasetManifest,
    DatasetMaterializationEngine,
    DatasetVersion,
    canonical_dataset_payload,
    compute_logical_checksum,
    dumps_deterministic,
)


@pytest.fixture
def engine(tmp_path: Path) -> DatasetMaterializationEngine:
    return DatasetMaterializationEngine(tmp_path / "datasets")


def test_save_load_roundtrip_jsonl(engine: DatasetMaterializationEngine):
    ds = CanonicalDataset(
        dataset_id="cadastre_parcels",
        territory="CH_GE",
        record_type="parcel_row",
        records=[{"id": "a", "z": 1}, {"id": "b", "z": 2}],
    )
    ver = engine.materialize(ds, storage_format="jsonl")
    assert isinstance(ver, DatasetVersion)
    assert ver.version_id == "000001"
    assert ver.data_path.is_file()
    assert ver.manifest_path.is_file()

    loaded = engine.reload("cadastre_parcels", "CH_GE", "parcel_row")
    assert loaded.dataset_id == "cadastre_parcels"
    assert loaded.territory == "CH_GE"
    assert loaded.record_type == "parcel_row"
    assert sorted(loaded.records, key=lambda r: r["id"]) == sorted(ds.records, key=lambda r: r["id"])


def test_save_load_json(engine: DatasetMaterializationEngine):
    ds = CanonicalDataset(
        dataset_id="zones",
        territory="CH_VD",
        record_type="zoning",
        records=[{"code": "A"}],
    )
    engine.materialize(ds, storage_format="json")
    loaded = engine.reload("zones", "CH_VD", "zoning")
    assert loaded.records == [{"code": "A"}]


def test_manifest_content(engine: DatasetMaterializationEngine):
    ds = CanonicalDataset(
        dataset_id="ds1",
        territory="T1",
        record_type="rtype",
        records=[{"k": "v"}],
    )
    ver = engine.materialize(ds, storage_format="jsonl", created_at="2026-04-02T12:00:00+00:00")
    raw = json.loads(ver.manifest_path.read_text(encoding="utf-8"))
    assert raw["dataset_id"] == "ds1"
    assert raw["territory"] == "T1"
    assert raw["record_type"] == "rtype"
    assert raw["dataset_version"] == "000001"
    assert raw["storage_format"] == "jsonl"
    assert raw["row_count"] == 1
    assert raw["data_filename"] == "data.jsonl"
    assert raw["created_at"] == "2026-04-02T12:00:00+00:00"
    assert raw["manifest_schema_version"] == 1
    assert len(raw["logical_checksum"]) == 64

    m = DatasetManifest.from_dict(raw)
    assert m.logical_checksum == raw["logical_checksum"]


def test_versioning_increments(engine: DatasetMaterializationEngine):
    base = CanonicalDataset("multi", "CH_NE", "t", records=[{"n": 1}])
    v1 = engine.materialize(base)
    v2 = engine.materialize(CanonicalDataset("multi", "CH_NE", "t", records=[{"n": 2}]))
    assert v1.version_id == "000001"
    assert v2.version_id == "000002"
    assert engine.reload("multi", "CH_NE", "t", version_id="000001").records == [{"n": 1}]
    assert engine.reload("multi", "CH_NE", "t", version_id="000002").records == [{"n": 2}]
    assert engine.reload("multi", "CH_NE", "t").records == [{"n": 2}]


def test_checksum_stability_key_order(engine: DatasetMaterializationEngine):
    r1 = [{"b": 2, "a": 1}]
    r2 = [{"a": 1, "b": 2}]
    assert compute_logical_checksum(r1, "jsonl") == compute_logical_checksum(r2, "jsonl")
    assert compute_logical_checksum(r1, "json") == compute_logical_checksum(r2, "json")

    c1 = canonical_dataset_payload(r1, "jsonl")
    c2 = canonical_dataset_payload(r2, "jsonl")
    assert c1 == c2


def test_checksum_stability_record_order(engine: DatasetMaterializationEngine):
    a = [{"id": "1"}, {"id": "2"}]
    b = [{"id": "2"}, {"id": "1"}]
    assert compute_logical_checksum(a, "jsonl") == compute_logical_checksum(b, "jsonl")


def test_list_versions(engine: DatasetMaterializationEngine):
    pid = "list_ds"
    engine.materialize(CanonicalDataset(pid, "CH_GE", "x", [{"i": 1}]))
    engine.materialize(CanonicalDataset(pid, "CH_GE", "x", [{"i": 2}]))
    assert engine.list_versions(pid, "CH_GE", "x") == ["000001", "000002"]

    assert engine.list_versions(pid, "CH_GE", "other") == []
    assert engine.list_versions("missing", "CH_GE", "x") == []


def test_partition_paths_distinct_territory_type(engine: DatasetMaterializationEngine):
    engine.materialize(CanonicalDataset("same_id", "CH_GE", "A", [{"k": 1}]))
    engine.materialize(CanonicalDataset("same_id", "CH_VD", "A", [{"k": 2}]))
    engine.materialize(CanonicalDataset("same_id", "CH_GE", "B", [{"k": 3}]))
    assert engine.reload("same_id", "CH_GE", "A").records == [{"k": 1}]
    assert engine.reload("same_id", "CH_VD", "A").records == [{"k": 2}]
    assert engine.reload("same_id", "CH_GE", "B").records == [{"k": 3}]


def test_json_deterministic_dumps():
    obj = {"z": 1, "a": {"y": 2, "x": 3}, "l": [9, {"b": 1, "a": 0}]}
    s1 = dumps_deterministic(obj)
    s2 = dumps_deterministic({"a": {"x": 3, "y": 2}, "l": [9, {"a": 0, "b": 1}], "z": 1})
    assert s1 == s2
    assert s1 == '{"a":{"x":3,"y":2},"l":[9,{"a":0,"b":1}],"z":1}'


def test_manifest_json_deterministic_on_disk(engine: DatasetMaterializationEngine):
    ds = CanonicalDataset("det", "T", "R", [{"x": 1}])
    engine.materialize(ds, storage_format="jsonl", created_at="2026-01-01T00:00:00+00:00")
    text = (engine.partition_path("det", "T", "R") / "v000001" / "manifest.json").read_text(
        encoding="utf-8"
    )
    parsed = json.loads(text)
    assert text.strip() == dumps_deterministic(parsed)


def test_load_manifest_helper(engine: DatasetMaterializationEngine):
    engine.materialize(CanonicalDataset("m", "t", "r", []))
    m = engine.load_manifest("m", "t", "r", "000001")
    assert isinstance(m, DatasetManifest)
    assert m.dataset_version == "000001"


def test_reload_rejects_tampered_file(engine: DatasetMaterializationEngine):
    ver = engine.materialize(CanonicalDataset("tamper", "t", "r", [{"ok": True}]))
    ver.data_path.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        engine.reload("tamper", "t", "r", version_id=ver.version_id)
