"""Tests — ontology copilot query planner (delivery)."""

from __future__ import annotations

import pytest

from eratos.brick16 import OntologyQueryPlanner, UserIntent


@pytest.mark.parametrize(
    "signals,expected",
    [
        (("simulate",), "simulation"),
        (("report",), "reporting"),
        (("parcel",), "object_lookup"),
        (("source", "lineage"), "source_lookup"),
        ((), "reasoning"),
    ],
)
def test_classify(signals, expected):
    p = OntologyQueryPlanner()
    assert p.classify(UserIntent(signals=signals)) == expected


def test_plan_reasoning_ops():
    p = OntologyQueryPlanner()
    plan = p.plan(UserIntent(explicit_kind="reasoning"))
    assert [s.operation for s in plan.steps] == [
        "validate_context",
        "load_ontology_slice",
        "apply_rules",
        "materialize_conclusions",
    ]
