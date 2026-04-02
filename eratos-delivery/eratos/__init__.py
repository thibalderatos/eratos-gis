"""Eratos delivery: compact surface for stable territorial reasoning bricks."""

from eratos.brick0 import IngestionRunStore, RunIndexEntry, StoredIngestionRun
from eratos.brick11 import (
    LineageEdge,
    LineageEngine,
    LineageNode,
    ProvenanceGraph,
    ProvenanceTrace,
)
from eratos.brick12 import (
    BBox2D,
    BuildEnvelope2D,
    GeometryEngine,
    Point2D,
    Polygon2D,
    SetbackZone,
)
from eratos.brick14 import (
    DependencyRef,
    IncrementalRecomputeEngine,
    RecomputeCandidate,
    RecomputePlan,
)
from eratos.brick15 import (
    BenchmarkReport,
    FieldBenchmarkEngine,
    GroundTruthCase,
    SystemPrediction,
)
from eratos.brick16 import OntologyQueryPlanner, QueryPlan, UserIntent
from eratos.brick3.engine import EratosReasoningEngine
from eratos.datasets import GOLDEN_DATASET

__all__ = [
    "BBox2D",
    "BenchmarkReport",
    "BuildEnvelope2D",
    "DependencyRef",
    "EratosReasoningEngine",
    "FieldBenchmarkEngine",
    "GeometryEngine",
    "GOLDEN_DATASET",
    "GroundTruthCase",
    "IncrementalRecomputeEngine",
    "IngestionRunStore",
    "LineageEdge",
    "LineageEngine",
    "LineageNode",
    "OntologyQueryPlanner",
    "Point2D",
    "Polygon2D",
    "ProvenanceGraph",
    "ProvenanceTrace",
    "QueryPlan",
    "RecomputeCandidate",
    "RecomputePlan",
    "RunIndexEntry",
    "SetbackZone",
    "StoredIngestionRun",
    "SystemPrediction",
    "UserIntent",
]
