"""Tests Brique 11 — Lineage / Provenance Graph Engine."""

from __future__ import annotations

import json

import pytest

from eratos.brick11 import (
    LineageEdge,
    LineageEngine,
    LineageNode,
    ProvenanceCycleError,
    ProvenanceGraph,
    ProvenanceTrace,
    dumps_deterministic,
)


# ════════════════════════════════════════════════════════════════
# 1 — Création de nœuds / arêtes
# ════════════════════════════════════════════════════════════════


def test_add_nodes_and_edges():
    g = ProvenanceGraph()
    n1 = LineageNode("sr1", "source_run", {"run": "r1"})
    n2 = LineageNode("ctx1", "context")
    g.add_node(n1)
    g.add_node(n2)
    e = LineageEdge("sr1", "ctx1", "generated")
    assert g.add_edge(e) is True
    assert g.get_node("sr1") == n1
    assert len(g.edges_sorted()) == 1


# ════════════════════════════════════════════════════════════════
# 2 — Déduplication des arêtes
# ════════════════════════════════════════════════════════════════


def test_edge_deduplication_same_key():
    g = ProvenanceGraph()
    g.add_node(LineageNode("a", "source_run"))
    g.add_node(LineageNode("b", "context"))
    e1 = LineageEdge("a", "b", "generated", {"v": 1})
    e2 = LineageEdge("a", "b", "generated", {"v": 2})
    assert g.add_edge(e1) is True
    assert g.add_edge(e2) is False
    assert len(g.edges_sorted()) == 1
    stored = g.edges_sorted()[0]
    assert stored.metadata.get("v") == 1


def test_distinct_edge_types_not_deduplicated():
    g = ProvenanceGraph()
    g.add_node(LineageNode("a", "source_run"))
    g.add_node(LineageNode("b", "context"))
    assert g.add_edge(LineageEdge("a", "b", "generated")) is True
    assert g.add_edge(LineageEdge("a", "b", "derived_from")) is True
    assert len(g.edges_sorted()) == 2


# ════════════════════════════════════════════════════════════════
# 3 — Sérialisation déterministe
# ════════════════════════════════════════════════════════════════


def test_graph_to_dict_deterministic_order():
    g = ProvenanceGraph()
    for nid, nty in [("z", "report"), ("a", "context"), ("m", "reasoning")]:
        g.add_node(LineageNode(nid, nty, {"k": nid}))
    g.add_edge(LineageEdge("a", "m", "used_by"))
    g.add_edge(LineageEdge("m", "z", "materialized_as"))
    d1 = g.to_dict()
    d2 = g.to_dict()
    assert d1 == d2
    assert [n["node_id"] for n in d1["nodes"]] == ["a", "m", "z"]


def test_dumps_deterministic_metadata_sort():
    s1 = dumps_deterministic({"z": 1, "a": {"m": 2, "b": 3}})
    s2 = dumps_deterministic({"a": {"b": 3, "m": 2}, "z": 1})
    assert s1 == s2


# ════════════════════════════════════════════════════════════════
# 4 — Trace simple source_run → context → reasoning → territorial_object
# ════════════════════════════════════════════════════════════════


def test_trace_simple_pipeline():
    eng = LineageEngine()
    sr = LineageNode("SR", "source_run")
    ctx = LineageNode("CTX", "context")
    rea = LineageNode("REA", "reasoning")
    to = LineageNode("TO", "territorial_object")
    for n in (sr, ctx, rea, to):
        eng.add_node(n)
    eng.add_edge(LineageEdge("SR", "CTX", "generated"))
    eng.add_edge(LineageEdge("CTX", "REA", "used_by"))
    eng.add_edge(LineageEdge("REA", "TO", "materialized_as"))

    trace = eng.trace_upstream("TO")
    assert trace.forward_node_ids == ["SR", "CTX", "REA", "TO"]
    assert [n.node_type for n in trace.nodes] == [
        "source_run",
        "context",
        "reasoning",
        "territorial_object",
    ]
    assert len(trace.edges_on_path) == 3
    types = [e.edge_type for e in trace.edges_on_path]
    assert types == ["generated", "used_by", "materialized_as"]


# ════════════════════════════════════════════════════════════════
# 5 — Trace complète avec simulation / report
# ════════════════════════════════════════════════════════════════


def test_trace_full_with_simulation_and_report():
    eng = LineageEngine()
    ids = ["SR", "CTX", "REA", "SIM", "REP", "TO"]
    types = [
        "source_run",
        "context",
        "reasoning",
        "simulation",
        "report",
        "territorial_object",
    ]
    for nid, nty in zip(ids, types):
        eng.add_node(LineageNode(nid, nty))
    eng.add_edge(LineageEdge("SR", "CTX", "generated"))
    eng.add_edge(LineageEdge("CTX", "REA", "derived_from"))
    eng.add_edge(LineageEdge("REA", "SIM", "generated"))
    eng.add_edge(LineageEdge("SIM", "REP", "materialized_as"))
    eng.add_edge(LineageEdge("REP", "TO", "materialized_as"))

    trace = eng.trace_upstream("TO")
    assert trace.forward_node_ids == ids
    assert len(trace.edges_on_path) == 5


# ════════════════════════════════════════════════════════════════
# 6 — Tri stable (incoming / export)
# ════════════════════════════════════════════════════════════════


def test_incoming_edges_stable_sort():
    g = ProvenanceGraph()
    for x in ["T", "A", "B"]:
        g.add_node(LineageNode(x, "context"))
    g.add_node(LineageNode("M", "reasoning"))
    # Multiple parents → M; lexicographic tie-break on edge_type then source
    g.add_edge(LineageEdge("B", "M", "used_by"))
    g.add_edge(LineageEdge("A", "M", "derived_from"))
    g.add_edge(LineageEdge("T", "M", "used_by"))
    inc = g.incoming("M")
    keys = [(e.edge_type, e.source_id) for e in inc]
    assert keys == sorted(keys)


def test_trace_deterministic_with_two_parents():
    """Same target, two sources: DFS postorder follows sorted incoming edges."""
    eng = LineageEngine()
    for nid in ["SR1", "SR2", "CTX", "TO"]:
        eng.add_node(
            LineageNode(
                nid,
                "source_run" if nid.startswith("SR") else ("context" if nid == "CTX" else "territorial_object"),
            )
        )
    eng.add_edge(LineageEdge("SR1", "CTX", "generated"))
    eng.add_edge(LineageEdge("SR2", "CTX", "generated"))
    eng.add_edge(LineageEdge("CTX", "TO", "materialized_as"))
    trace = eng.trace_upstream("TO")
    # Postorder from TO: visit CTX (after SR1, SR2 sorted), then TO
    # dfs(TO): dfs(CTX): dfs(SR1): append SR1; dfs(SR2): append SR2; append CTX; append TO
    assert trace.forward_node_ids == ["SR1", "SR2", "CTX", "TO"]


# ════════════════════════════════════════════════════════════════
# 7 — Export dict JSON-valide
# ════════════════════════════════════════════════════════════════


def test_export_dict_json_roundtrip():
    g = ProvenanceGraph()
    g.add_node(LineageNode("n1", "report", {"fmt": "pdf"}))
    g.add_edge(LineageEdge("n1", "n1", "derived_from"))  # self-loop unusual but valid struct
    d = g.to_dict()
    s = dumps_deterministic(d)
    back = json.loads(s)
    assert back["nodes"][0]["node_id"] == "n1"
    json.dumps(back)


def test_provenance_trace_to_dict():
    eng = LineageEngine()
    eng.add_node(LineageNode("S", "source_run"))
    eng.add_node(LineageNode("T", "territorial_object"))
    eng.add_edge(LineageEdge("S", "T", "generated"))
    tr = eng.trace_upstream("T")
    d = tr.to_dict()
    assert d["target_id"] == "T"
    assert d["forward_node_ids"] == ["S", "T"]


# ════════════════════════════════════════════════════════════════
# 8 — Métadonnées sur nœuds et arêtes
# ════════════════════════════════════════════════════════════════


def test_node_and_edge_metadata_in_export():
    g = ProvenanceGraph()
    g.add_node(LineageNode("x", "context", {"locale": "fr", "z": 1}))
    g.add_edge(
        LineageEdge(
            "x",
            "y",
            "generated",
            {"confidence": 0.9, "layer": "L1"},
        )
    )
    g.add_node(LineageNode("y", "reasoning"))
    d = g.to_dict()
    node_x = next(n for n in d["nodes"] if n["node_id"] == "x")
    assert node_x["metadata"]["locale"] == "fr"
    edge = d["edges"][0]
    assert edge["metadata"]["confidence"] == 0.9


def test_trace_upstream_unknown_node_raises():
    eng = LineageEngine()
    eng.add_node(LineageNode("only", "source_run"))
    with pytest.raises(KeyError):
        eng.trace_upstream("missing")


def test_provenance_trace_is_dataclass_like():
    tr = ProvenanceTrace(
        target_id="t",
        forward_node_ids=["a", "t"],
        nodes=[],
        edges_on_path=[],
    )
    assert isinstance(tr, ProvenanceTrace)


# ════════════════════════════════════════════════════════════════
# 9 — DAG validation / topological order
# ════════════════════════════════════════════════════════════════


def test_topological_order_is_stable_for_dag():
    g = ProvenanceGraph()
    for nid, nty in [
        ("SR", "source_run"),
        ("CTX", "context"),
        ("REA", "reasoning"),
        ("SIM", "simulation"),
    ]:
        g.add_node(LineageNode(nid, nty))
    g.add_edge(LineageEdge("SR", "CTX", "generated"))
    g.add_edge(LineageEdge("CTX", "REA", "used_by"))
    g.add_edge(LineageEdge("REA", "SIM", "generated"))
    assert g.topological_node_ids() == ["SR", "CTX", "REA", "SIM"]


def test_would_create_cycle_detects_back_edge():
    g = ProvenanceGraph()
    for nid in ["A", "B", "C"]:
        g.add_node(LineageNode(nid, "context"))
    g.add_edge(LineageEdge("A", "B", "generated"))
    g.add_edge(LineageEdge("B", "C", "generated"))
    assert g.would_create_cycle(LineageEdge("C", "A", "generated")) is True
    assert g.would_create_cycle(LineageEdge("A", "C", "generated")) is False


def test_topological_order_raises_on_cycle():
    g = ProvenanceGraph()
    for nid in ["A", "B"]:
        g.add_node(LineageNode(nid, "context"))
    g.add_edge(LineageEdge("A", "B", "generated"))
    g.add_edge(LineageEdge("B", "A", "generated"))
    with pytest.raises(ProvenanceCycleError):
        g.topological_node_ids()


# ════════════════════════════════════════════════════════════════
# 10 — PROV-DM / PROV-N export
# ════════════════════════════════════════════════════════════════


def test_prov_dm_export_maps_entities_activities_and_relations():
    eng = LineageEngine()
    eng.add_node(LineageNode("SR", "source_run", {"agent_id": "swisstopo"}))
    eng.add_node(LineageNode("CTX", "context"))
    eng.add_node(LineageNode("REA", "reasoning"))
    eng.add_node(LineageNode("TO", "territorial_object"))
    eng.add_edge(LineageEdge("SR", "CTX", "derived_from"))
    eng.add_edge(LineageEdge("CTX", "REA", "used_by"))
    eng.add_edge(LineageEdge("REA", "TO", "generated"))

    prov = eng.to_prov_dm()
    entity_ids = [row["id"] for row in prov["entities"]]
    activity_ids = [row["id"] for row in prov["activities"]]
    relation_types = [row["relation"] for row in prov["relations"]]

    assert entity_ids == ["CTX", "SR", "TO"]
    assert activity_ids == ["REA"]
    assert prov["agents"] == [{"id": "swisstopo", "label": "swisstopo"}]
    assert "used" in relation_types
    assert "wasGeneratedBy" in relation_types
    assert "wasDerivedFrom" in relation_types


def test_prov_n_export_is_deterministic_and_contains_core_statements():
    eng = LineageEngine()
    eng.add_node(LineageNode("CTX", "context"))
    eng.add_node(LineageNode("REA", "reasoning"))
    eng.add_node(LineageNode("TO", "territorial_object"))
    eng.add_edge(LineageEdge("CTX", "REA", "used_by"))
    eng.add_edge(LineageEdge("REA", "TO", "generated"))

    s1 = eng.to_prov_n()
    s2 = eng.to_prov_n()
    assert s1 == s2
    assert 'entity("CTX"' in s1
    assert 'activity("REA"' in s1
    assert 'used("REA","CTX")' in s1
    assert 'wasGeneratedBy("TO","REA")' in s1
