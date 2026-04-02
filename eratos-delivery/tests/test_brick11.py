"""Tests — lineage / provenance (delivery)."""

from __future__ import annotations

from eratos.brick11 import (
    LineageEdge,
    LineageEngine,
    LineageNode,
    ProvenanceGraph,
    dumps_deterministic,
)


def test_graph_dedup_edge():
    g = ProvenanceGraph()
    g.add_node(LineageNode("a", "source_run"))
    g.add_node(LineageNode("b", "context"))
    assert g.add_edge(LineageEdge("a", "b", "generated", {"v": 1})) is True
    assert g.add_edge(LineageEdge("a", "b", "generated", {"v": 2})) is False


def test_trace_simple_pipeline():
    eng = LineageEngine()
    for n in (
        LineageNode("SR", "source_run"),
        LineageNode("CTX", "context"),
        LineageNode("REA", "reasoning"),
    ):
        eng.add_node(n)
    eng.add_edge(LineageEdge("SR", "CTX", "generated"))
    eng.add_edge(LineageEdge("CTX", "REA", "used_by"))
    tr = eng.trace_upstream("REA")
    assert tr.forward_node_ids == ["SR", "CTX", "REA"]


def test_dumps_deterministic_sort():
    s1 = dumps_deterministic({"z": 1, "a": {"m": 2, "b": 3}})
    s2 = dumps_deterministic({"a": {"b": 3, "m": 2}, "z": 1})
    assert s1 == s2
