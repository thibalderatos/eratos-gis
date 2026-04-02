"""Tests Brique 14 — Incremental Recompute Engine."""

from __future__ import annotations

import json

import pytest

from eratos.brick14 import (
    DependencyRef,
    IncrementalRecomputeEngine,
    RecomputeCandidate,
    RecomputePlan,
    dumps_deterministic,
)
from eratos.brick14.recompute import RecomputeCycleError


# ════════════════════════════════════════════════════════════════
# 1 — Changement source → objets impactés
# ════════════════════════════════════════════════════════════════


def test_source_change_impacts_dependent_objects():
    eng = IncrementalRecomputeEngine()
    src = DependencyRef("source", "cadastre_ge_2025")
    eng.set_object("TO-1", [src], priority=10)
    eng.set_object("TO-2", [DependencyRef("source", "other")], priority=10)

    plan = eng.plan([src])
    assert [c.object_id for c in plan.candidates] == ["TO-1"]


def test_multiple_objects_same_source():
    eng = IncrementalRecomputeEngine()
    s = DependencyRef("source", "S1")
    eng.set_object("A", [s])
    eng.set_object("B", [s])
    plan = eng.plan([s])
    assert [c.object_id for c in plan.candidates] == ["A", "B"]


# ════════════════════════════════════════════════════════════════
# 2 — Changement règle → objets impactés
# ════════════════════════════════════════════════════════════════


def test_rule_change_impacts_dependent_objects():
    eng = IncrementalRecomputeEngine()
    r = DependencyRef("rule", "LCR_IUS_art12")
    eng.set_object("parcel-X", [r, DependencyRef("source", "zones")])
    eng.set_object("parcel-Y", [DependencyRef("rule", "other_rule")])

    plan = eng.plan([r])
    assert [c.object_id for c in plan.candidates] == ["parcel-X"]


# ════════════════════════════════════════════════════════════════
# 3 — Jurisprudence & dataset (rematérialisation)
# ════════════════════════════════════════════════════════════════


def test_jurisprudence_and_dataset_triggers():
    eng = IncrementalRecomputeEngine()
    j = DependencyRef("jurisprudence", "TF_4A_123_2024")
    d = DependencyRef("dataset", "indicators_canton_ge")
    eng.set_object("O1", [j])
    eng.set_object("O2", [d])

    p1 = eng.plan([j])
    assert [c.object_id for c in p1.candidates] == ["O1"]

    p2 = eng.plan([d])
    assert [c.object_id for c in p2.candidates] == ["O2"]


# ════════════════════════════════════════════════════════════════
# 4 — Tri par priorité
# ════════════════════════════════════════════════════════════════


def test_plan_sorted_by_priority_then_object_id():
    eng = IncrementalRecomputeEngine()
    r = DependencyRef("rule", "R")
    eng.set_object("zebra", [r], priority=50)
    eng.set_object("alpha", [r], priority=10)
    eng.set_object("beta", [r], priority=10)

    plan = eng.plan([r])
    assert [c.object_id for c in plan.candidates] == ["alpha", "beta", "zebra"]
    assert [c.priority for c in plan.candidates] == [10, 10, 50]


# ════════════════════════════════════════════════════════════════
# 5 — Déduplication (plusieurs dépendances touchées → un candidat)
# ════════════════════════════════════════════════════════════════


def test_deduplicate_single_candidate_multiple_triggers():
    eng = IncrementalRecomputeEngine()
    s1 = DependencyRef("source", "S1")
    s2 = DependencyRef("source", "S2")
    eng.set_object("TO-merge", [s1, s2])

    plan = eng.plan([s2, s1])
    assert len(plan.candidates) == 1
    c = plan.candidates[0]
    assert c.object_id == "TO-merge"
    assert set(c.triggered_by) == {s1, s2}
    assert list(c.triggered_by) == sorted([s1, s2])


# ════════════════════════════════════════════════════════════════
# 6 — Plan déterministe (ordre d'entrée des changements)
# ════════════════════════════════════════════════════════════════


def test_plan_deterministic_regardless_of_change_order():
    eng = IncrementalRecomputeEngine()
    a = DependencyRef("source", "A")
    b = DependencyRef("rule", "B")
    c = DependencyRef("dataset", "C")
    eng.set_object("x", [a, b, c])

    p1 = eng.plan([c, a, b])
    p2 = eng.plan([a, b, c])
    assert p1.candidates == p2.candidates
    triggered = p1.candidates[0].triggered_by
    assert list(triggered) == sorted([a, b, c])


def test_object_dependency_topological_order_and_propagation():
    eng = IncrementalRecomputeEngine()
    s = DependencyRef("source", "cadastre_ge_2025")

    eng.set_object("A", [s], priority=80)
    eng.set_object("B", [DependencyRef("object", "A"), s], priority=10)
    eng.set_object("C", [DependencyRef("object", "B")], priority=1)

    plan = eng.plan([s])
    assert [c.object_id for c in plan.candidates] == ["A", "B", "C"]
    assert plan.candidates[0].triggered_by == (s,)
    assert plan.candidates[1].triggered_by == (
        DependencyRef("object", "A"),
        s,
    )
    assert plan.candidates[2].triggered_by == (DependencyRef("object", "B"),)


def test_topological_object_order_full_graph_is_deterministic():
    eng = IncrementalRecomputeEngine()
    eng.set_object("leaf", [DependencyRef("object", "root")], priority=5)
    eng.set_object("root", [DependencyRef("source", "S")], priority=50)
    eng.set_object("side", [], priority=1)

    assert eng.topological_object_order() == ("side", "root", "leaf")


def test_cycle_detection_in_object_dependency_graph():
    eng = IncrementalRecomputeEngine()
    eng.set_object("A", [DependencyRef("object", "B")])
    eng.set_object("B", [DependencyRef("object", "A")])

    with pytest.raises(RecomputeCycleError, match=r"A -> B -> A"):
        eng.plan([DependencyRef("source", "S")])


def test_empty_plan_when_no_match():
    eng = IncrementalRecomputeEngine()
    eng.set_object("o", [DependencyRef("source", "S")])
    assert eng.plan([DependencyRef("rule", "R")]).candidates == ()


def test_to_dict_json_stable():
    eng = IncrementalRecomputeEngine()
    r = DependencyRef("rule", "R1")
    eng.set_object("obj", [r], priority=5)
    plan = eng.plan([r])
    s1 = dumps_deterministic(plan.to_dict())
    s2 = dumps_deterministic(plan.to_dict())
    assert s1 == s2
    assert json.loads(s1)["candidates"][0]["object_id"] == "obj"


def test_dependency_ref_validation():
    with pytest.raises(ValueError):
        DependencyRef("source", "")
    with pytest.raises(ValueError):
        DependencyRef("unknown_kind", "x")  # type: ignore[arg-type]
    assert DependencyRef("object", "TO-1").to_dict() == {
        "kind": "object",
        "ref_id": "TO-1",
    }


def test_recompute_candidate_immutable_tuple_trigger():
    r = DependencyRef("source", "S")
    cand = RecomputeCandidate("id", 1, (r,))
    assert cand.triggered_by == (r,)


def test_recompute_plan_empty():
    assert RecomputePlan(candidates=()).to_dict() == {"candidates": []}
