"""Tests Brique 10 — Canonical Territorial Object Store."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eratos.brick10 import (
    ParcelObject,
    PredictionState,
    RegulatoryState,
    SimulationState,
    TerritorialObject,
    TerritorialObjectStore,
    create_parcel_object,
    dumps_deterministic,
)


# ════════════════════════════════════════════════════════════════
# 1 — Création d'un ParcelObject
# ════════════════════════════════════════════════════════════════


def test_create_parcel_object_minimal():
    obj = create_parcel_object("P-001", territory="CH_GE")
    assert isinstance(obj, ParcelObject)
    assert obj.object_id == "P-001"
    assert obj.territory == "CH_GE"
    assert obj.object_type == "parcel"
    assert obj.parcel_id == "P-001"
    assert obj.context_facts == {}
    assert obj.regulatory is None


def test_create_parcel_object_context_facts():
    obj = create_parcel_object(
        "P-002",
        territory="CH_VD",
        parcel_id="EXT-2",
        context_facts={"elevation_m": 480, "zone_hint": "A"},
    )
    assert obj.parcel_id == "EXT-2"
    assert obj.context_facts["elevation_m"] == 480


# ════════════════════════════════════════════════════════════════
# 2 — save / load
# ════════════════════════════════════════════════════════════════


@pytest.fixture
def store(tmp_path: Path) -> TerritorialObjectStore:
    return TerritorialObjectStore(tmp_path / "cto_store")


def test_save_load_roundtrip(store):
    obj = create_parcel_object(
        "P-SAVE",
        territory="CH_GE",
        context_facts={"k": "v"},
    )
    path = store.save(obj)
    assert path.is_file()
    loaded = store.load("P-SAVE")
    assert loaded is not None
    assert isinstance(loaded, ParcelObject)
    assert loaded.object_id == "P-SAVE"
    assert loaded.territory == "CH_GE"
    assert loaded.context_facts == {"k": "v"}


def test_load_unknown_returns_none(store):
    assert store.load("nope") is None


# ════════════════════════════════════════════════════════════════
# 3 — index listing
# ════════════════════════════════════════════════════════════════


def test_list_objects_empty(store):
    assert store.list_objects() == []


def test_list_objects_stable_order(store):
    store.save(create_parcel_object("z-id", territory="CH_ZH"))
    store.save(create_parcel_object("a-id", territory="CH_GE"))
    store.save(create_parcel_object("m-id", territory="CH_BE"))
    rows = store.list_objects()
    ids = [r["object_id"] for r in rows]
    assert ids == ["a-id", "m-id", "z-id"]
    assert all("territory" in r and "path" in r for r in rows)


def test_list_objects_filter_territory(store):
    store.save(create_parcel_object("g1", territory="CH_GE"))
    store.save(create_parcel_object("v1", territory="CH_VD"))
    ge_only = store.list_objects(territory="CH_GE")
    assert [r["object_id"] for r in ge_only] == ["g1"]


# ════════════════════════════════════════════════════════════════
# 4 — Stabilité déterministe du JSON
# ════════════════════════════════════════════════════════════════


def test_json_determinism_same_bytes_twice(store, tmp_path):
    obj = create_parcel_object(
        "DET",
        territory="CH_GE",
        context_facts={"z": 1, "a": 2},
        regulatory=RegulatoryState(constraints={"b": 0, "a": 1}),
    )
    store.save(obj)
    p = tmp_path / "cto_store" / "objects" / "CH_GE" / "DET.json"
    first = p.read_bytes()
    store.save(obj)
    second = p.read_bytes()
    assert first == second


def test_dumps_deterministic_nested_dict_order():
    d = {"m": {"z": 1, "a": 2}, "b": 0}
    s1 = dumps_deterministic(d)
    s2 = dumps_deterministic({"b": 0, "m": {"a": 2, "z": 1}})
    assert s1 == s2


# ════════════════════════════════════════════════════════════════
# 5 — Réglementaire + prédictif + simulation
# ════════════════════════════════════════════════════════════════


def test_full_states_roundtrip(store):
    obj = create_parcel_object(
        "P-FULL",
        territory="CH_GE",
        regulatory=RegulatoryState(
            zone_code="Z5",
            labels={"usage": "habitation"},
            active_rules=["R1", "R2"],
            constraints={"H_max_m": 12.0},
        ),
        prediction=PredictionState(
            model_id="linkpred_v1",
            scores={"risk": 0.42, "affinity": 0.9},
            graph_ref="graph://nodes/P-FULL",
            extras={"layer": "l2"},
        ),
        simulation=SimulationState(
            scenario_id="scen_A",
            parameters={"floors": 3},
            outcomes={"feasible": True, "score": 0.88},
        ),
    )
    store.save(obj)
    loaded = store.load("P-FULL")
    assert loaded is not None
    assert loaded.regulatory is not None
    assert loaded.regulatory.zone_code == "Z5"
    assert loaded.regulatory.active_rules == ["R1", "R2"]
    assert loaded.prediction is not None
    assert loaded.prediction.scores["risk"] == pytest.approx(0.42)
    assert loaded.simulation is not None
    assert loaded.simulation.outcomes["feasible"] is True


def test_states_from_plain_dicts():
    obj = create_parcel_object(
        "P-DICT",
        territory="CH_ZH",
        regulatory={"zone_code": "WZ", "active_rules": ["x"], "labels": {}, "constraints": {}},
        prediction={"model_id": "m", "scores": {"s": 1.0}, "graph_ref": "", "extras": {}},
        simulation={"scenario_id": "s", "parameters": {}, "outcomes": {"ok": 1}},
    )
    assert obj.regulatory is not None and obj.regulatory.zone_code == "WZ"
    assert obj.prediction is not None and obj.prediction.scores["s"] == 1.0


# ════════════════════════════════════════════════════════════════
# 6 — Timestamps / versions (temporal)
# ════════════════════════════════════════════════════════════════


def test_temporal_metadata_preserved(store):
    obj = create_parcel_object(
        "P-TIME",
        territory="CH_GE",
        temporal={
            "created_at": "2026-04-02T10:00:00+00:00",
            "updated_at": "2026-04-02T12:00:00+00:00",
            "valid_from": "2026-01-01",
            "object_version": 3,
        },
    )
    store.save(obj)
    loaded = store.load("P-TIME")
    assert loaded is not None
    assert loaded.temporal["object_version"] == 3
    assert "created_at" in loaded.temporal


# ════════════════════════════════════════════════════════════════
# 7 — Audit trail
# ════════════════════════════════════════════════════════════════


def test_audit_trail_present(store):
    trail = [
        {
            "ts": "2026-04-02T08:00:00Z",
            "action": "ingest",
            "actor": "runner",
            "detail": {"source": "mock"},
        },
        {
            "ts": "2026-04-02T09:00:00Z",
            "action": "compile",
            "actor": "brick2",
            "detail": {"rules": 2},
        },
    ]
    obj = create_parcel_object("P-AUD", territory="CH_GE", audit_trail=trail)
    store.save(obj)
    loaded = store.load("P-AUD")
    assert loaded is not None
    assert len(loaded.audit_trail) == 2
    assert loaded.audit_trail[0]["action"] == "ingest"
    assert loaded.audit_trail[1]["detail"]["rules"] == 2


# ════════════════════════════════════════════════════════════════
# 8 — Plusieurs objets relus correctement
# ════════════════════════════════════════════════════════════════


def test_multiple_objects_reload(store):
    objs = [
        create_parcel_object(f"P-{i}", territory="CH_T{i % 2}", context_facts={"i": i})
        for i in range(5)
    ]
    for o in objs:
        store.save(o)
    for i in range(5):
        loaded = store.load(f"P-{i}")
        assert loaded is not None
        assert loaded.context_facts["i"] == i
    assert len(store.list_objects()) == 5


def test_to_dict_on_territorial_object():
    obj = create_parcel_object("T1", territory="CH_GE", canton_id="GE")
    d = obj.to_dict()
    assert isinstance(d, dict)
    assert d["object_id"] == "T1"
    assert "geometry_refs" in d
    json.dumps(d)  # serializable


def test_refs_and_lineage_roundtrip(store):
    obj = create_parcel_object(
        "P-REF",
        territory="CH_GE",
        geometry_refs={"wkt_ref": "geom://1"},
        graph_refs={"node": "n42"},
        source_refs={"doc": "src://x"},
        lineage={"parent_object_id": "P-PARENT", "run_id": "r1"},
    )
    store.save(obj)
    loaded = store.load("P-REF")
    assert loaded is not None
    assert loaded.geometry_refs["wkt_ref"] == "geom://1"
    assert loaded.lineage["parent_object_id"] == "P-PARENT"


def test_index_json_on_disk(store, tmp_path):
    store.save(create_parcel_object("ix", territory="CH_GE"))
    idx_path = tmp_path / "cto_store" / "index.json"
    assert idx_path.is_file()
    data = json.loads(idx_path.read_text(encoding="utf-8"))
    assert "objects" in data
    assert "ix" in data["objects"]
