"""Tests — incremental recompute (delivery)."""

from __future__ import annotations

from eratos.brick14 import DependencyRef, IncrementalRecomputeEngine


def test_source_change_impacts_dependents():
    eng = IncrementalRecomputeEngine()
    src = DependencyRef("source", "cadastre_ge_2025")
    eng.set_object("TO-1", [src], priority=10)
    eng.set_object("TO-2", [DependencyRef("source", "other")], priority=10)
    plan = eng.plan([src])
    assert [c.object_id for c in plan.candidates] == ["TO-1"]


def test_priority_order():
    eng = IncrementalRecomputeEngine()
    s = DependencyRef("source", "S1")
    eng.set_object("slow", [s], priority=50)
    eng.set_object("fast", [s], priority=5)
    plan = eng.plan([s])
    assert [c.object_id for c in plan.candidates] == ["fast", "slow"]
