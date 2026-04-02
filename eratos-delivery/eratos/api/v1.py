"""Compact HTTP surface for delivery-only bricks (store, lineage, geometry, …)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from eratos.brick0 import IngestionRunStore
from eratos.brick11 import LineageEdge, LineageEngine, LineageNode
from eratos.brick12 import GeometryEngine, SetbackZone
from eratos.brick14 import DependencyRef, IncrementalRecomputeEngine
from eratos.brick15 import FieldBenchmarkEngine, GroundTruthCase, SystemPrediction
from eratos.brick16 import OntologyQueryPlanner, UserIntent
from eratos.brick3.engine import EratosReasoningEngine
from eratos.datasets import GOLDEN_DATASET

router = APIRouter(tags=["delivery-v1"])

_NODE_TYPES: frozenset[str] = frozenset(
    ("source_run", "context", "reasoning", "simulation", "report", "territorial_object")
)
_EDGE_TYPES: frozenset[str] = frozenset(
    ("generated", "derived_from", "used_by", "materialized_as")
)
_INTENT_KINDS: frozenset[str] = frozenset(
    ("reasoning", "simulation", "reporting", "object_lookup", "source_lookup")
)
_DEP_KINDS: frozenset[str] = frozenset(("source", "rule", "jurisprudence", "dataset"))


def get_run_store() -> IngestionRunStore:
    raw = os.environ.get("ERATOS_STORE_DIR")
    if raw:
        return IngestionRunStore(Path(raw))
    d = Path(tempfile.gettempdir()) / "eratos-delivery-runs"
    d.mkdir(parents=True, exist_ok=True)
    return IngestionRunStore(d)


class StoreSaveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    payload: dict[str, Any]
    stored_at: Optional[str] = None


class LineageNodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    node_type: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class LineageEdgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    target_id: str
    edge_type: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class LineageTraceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[LineageNodeIn]
    edges: list[LineageEdgeIn]
    target_id: str


class GeometrySetbackBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    xmin: float
    ymin: float
    xmax: float
    ymax: float
    left: float = 0.0
    right: float = 0.0
    bottom: float = 0.0
    top: float = 0.0
    parcel_id: str = ""


class DepIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    ref_id: str


class RecomputeObjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    object_id: str
    priority: int = 100
    dependencies: list[DepIn] = Field(default_factory=list)


class RecomputePlanBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objects: list[RecomputeObjectIn]
    changed_dependencies: list[DepIn]


class CopilotPlanBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explicit_kind: Optional[str] = None
    signals: list[str] = Field(default_factory=list)


def _node_type(t: str) -> Any:
    if t not in _NODE_TYPES:
        raise HTTPException(status_code=400, detail=f"invalid node_type: {t!r}")
    return t  # type: ignore[return-value]


def _edge_type(t: str) -> Any:
    if t not in _EDGE_TYPES:
        raise HTTPException(status_code=400, detail=f"invalid edge_type: {t!r}")
    return t  # type: ignore[return-value]


def _dep_ref(d: DepIn) -> DependencyRef:
    if d.kind not in _DEP_KINDS:
        raise HTTPException(status_code=400, detail=f"invalid dependency kind: {d.kind!r}")
    return DependencyRef(kind=d.kind, ref_id=d.ref_id)  # type: ignore[arg-type]


@router.post("/store/runs")
def v1_store_save(body: StoreSaveBody, store: IngestionRunStore = Depends(get_run_store)) -> dict[str, Any]:
    run = store.save(body.run_id, body.payload, stored_at=body.stored_at)
    return run.to_dict()


@router.get("/store/runs")
def v1_store_list(store: IngestionRunStore = Depends(get_run_store)) -> dict[str, Any]:
    return {"runs": [e.to_dict() for e in store.list_runs()]}


@router.get("/store/runs/{run_id}")
def v1_store_get(run_id: str, store: IngestionRunStore = Depends(get_run_store)) -> dict[str, Any]:
    run = store.load(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run.to_dict()


@router.post("/lineage/trace")
def v1_lineage_trace(body: LineageTraceBody) -> dict[str, Any]:
    eng = LineageEngine()
    for n in body.nodes:
        eng.add_node(
            LineageNode(
                node_id=n.node_id,
                node_type=_node_type(n.node_type),
                metadata=n.metadata,
            )
        )
    for e in body.edges:
        eng.add_edge(
            LineageEdge(
                source_id=e.source_id,
                target_id=e.target_id,
                edge_type=_edge_type(e.edge_type),
                metadata=e.metadata,
            )
        )
    try:
        trace = eng.trace_upstream(body.target_id)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return trace.to_dict()


@router.post("/geometry/setback")
def v1_geometry_setback(body: GeometrySetbackBody) -> dict[str, Any]:
    try:
        parcel = GeometryEngine.axis_aligned_rectangle(
            body.xmin, body.ymin, body.xmax, body.ymax
        )
        sb = SetbackZone(
            left=body.left,
            right=body.right,
            bottom=body.bottom,
            top=body.top,
        )
        be = GeometryEngine.apply_setback(parcel, sb, parcel_id=body.parcel_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return be.to_dict()


@router.get("/datasets/golden")
def v1_datasets_golden() -> dict[str, Any]:
    return {
        "count": len(GOLDEN_DATASET),
        "cases": [{"id": c["id"], "metric": c["metric"]} for c in GOLDEN_DATASET],
    }


@router.post("/recompute/plan")
def v1_recompute_plan(body: RecomputePlanBody) -> dict[str, Any]:
    eng = IncrementalRecomputeEngine()
    for obj in body.objects:
        deps = [_dep_ref(d) for d in obj.dependencies]
        eng.set_object(obj.object_id, deps, priority=obj.priority)
    changed = [_dep_ref(d) for d in body.changed_dependencies]
    return eng.plan(changed).to_dict()


@router.post("/benchmark/golden")
def v1_benchmark_golden() -> dict[str, Any]:
    parcel_id = "CH976380396516"
    bench = FieldBenchmarkEngine()
    cases: list[GroundTruthCase] = []
    by_id: dict[str, dict[str, Any]] = {}
    for row in GOLDEN_DATASET:
        by_id[row["id"]] = row
        cases.append(
            GroundTruthCase(
                case_id=row["id"],
                expected_items=frozenset(),
                expected_regulatory={"metric": row["metric"], "value": row["expected"]},
            )
        )

    def predict(case: GroundTruthCase) -> SystemPrediction:
        row = by_id[case.case_id]
        engine = EratosReasoningEngine()
        result = engine.query(row["metric"], row["facts"], parcel_id=parcel_id)
        val = result["final_decision"]["value"]
        rules = frozenset(
            s["rule"] for s in result["reasoning_steps"] if s.get("rule")
        )
        return SystemPrediction(
            predicted_items=rules,
            regulatory_output={"metric": row["metric"], "value": val},
        )

    report = bench.run(cases, predict)
    return report.to_dict()


@router.post("/copilot/plan")
def v1_copilot_plan(body: CopilotPlanBody) -> dict[str, Any]:
    explicit: Any = body.explicit_kind
    if explicit is not None and explicit not in _INTENT_KINDS:
        raise HTTPException(status_code=400, detail=f"invalid explicit_kind: {explicit!r}")
    planner = OntologyQueryPlanner()
    intent = UserIntent(
        explicit_kind=explicit,
        signals=tuple(body.signals),
    )
    plan = planner.plan(intent)
    return plan.to_dict()
