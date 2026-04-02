from __future__ import annotations

from eratos.brick10 import (
    ObjectQuery,
    PredictionState,
    RegulatoryState,
    SimulationState,
    TerritorialObjectQueryEngine,
    TerritorialObjectStore,
    create_parcel_object,
)


def _seed(store: TerritorialObjectStore):
    store.save(
        create_parcel_object(
            "GE-1",
            territory="CH_GE",
            context_facts={"canton": "GE", "zone": "Zone5"},
            regulatory=RegulatoryState(zone_code="Zone5"),
            prediction=PredictionState(model_id="m", scores={"ISOS": 0.91}),
            simulation=SimulationState(scenario_id="s1", outcomes={"status": "feasible"}),
            source_refs={"source_run_id": "run-ge"},
        )
    )
    store.save(
        create_parcel_object(
            "GE-2",
            territory="CH_GE",
            context_facts={"canton": "GE", "zone": "Zone4B"},
            regulatory=RegulatoryState(zone_code="Zone4B"),
            simulation=SimulationState(scenario_id="s2", outcomes={"status": "infeasible"}),
            source_refs={"source_run_id": "run-ge"},
        )
    )
    store.save(
        create_parcel_object(
            "VD-1",
            territory="CH_VD",
            context_facts={"canton": "VD", "zone": "ZoneVilla"},
            regulatory=RegulatoryState(zone_code="ZoneVilla"),
            prediction=PredictionState(model_id="m", scores={"risk": 0.3}),
            simulation=SimulationState(scenario_id="s3", outcomes={"status": "feasible"}),
            source_refs={"source_run_id": "run-vd"},
        )
    )


def test_query_by_territory(tmp_path):
    store = TerritorialObjectStore(tmp_path / "objects")
    _seed(store)
    engine = TerritorialObjectQueryEngine(store)
    rows = engine.query(ObjectQuery(territory="CH_GE"))
    assert [obj.object_id for obj in rows] == ["GE-1", "GE-2"]


def test_query_by_zone_and_status(tmp_path):
    store = TerritorialObjectStore(tmp_path / "objects")
    _seed(store)
    engine = TerritorialObjectQueryEngine(store)
    rows = engine.query(ObjectQuery(zone_code="Zone5", simulation_status="feasible"))
    assert [obj.object_id for obj in rows] == ["GE-1"]


def test_query_has_predictions(tmp_path):
    store = TerritorialObjectStore(tmp_path / "objects")
    _seed(store)
    engine = TerritorialObjectQueryEngine(store)
    rows = engine.query(ObjectQuery(has_predictions=True))
    assert [obj.object_id for obj in rows] == ["GE-1", "VD-1"]


def test_query_by_source_run_id(tmp_path):
    store = TerritorialObjectStore(tmp_path / "objects")
    _seed(store)
    engine = TerritorialObjectQueryEngine(store)
    rows = engine.query(ObjectQuery(source_run_id="run-vd"))
    assert [obj.object_id for obj in rows] == ["VD-1"]


def test_summary_is_stable_and_grouped(tmp_path):
    store = TerritorialObjectStore(tmp_path / "objects")
    _seed(store)
    engine = TerritorialObjectQueryEngine(store)
    summary = engine.summarize()
    assert summary.count == 3
    assert summary.by_territory == {"CH_GE": 2, "CH_VD": 1}
    assert summary.by_canton == {"GE": 2, "VD": 1}
