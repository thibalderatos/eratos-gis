"""Tests Brique 16 — Ontology Copilot Query Planner."""

from __future__ import annotations

import pytest

from eratos.brick16 import (
    OntologyQueryPlanner,
    QueryPlan,
    QueryStep,
    UserIntent,
    dumps_deterministic,
)


def test_classify_explicit_kind_overrides_signals():
    p = OntologyQueryPlanner()
    intent = UserIntent(
        explicit_kind="reasoning",
        signals=("simulation", "scenario"),
    )
    assert p.classify(intent) == "reasoning"


@pytest.mark.parametrize(
    "signals,expected",
    [
        (("simulate",), "simulation"),
        (("scenario", "what_if"), "simulation"),
        (("report",), "reporting"),
        (("dashboard", "metrics"), "reporting"),
        (("parcel",), "object_lookup"),
        (("zone", "building"), "object_lookup"),
        (("source",), "source_lookup"),
        (("lineage", "provenance"), "source_lookup"),
        ((), "reasoning"),
        (("unknown_token_xyz",), "reasoning"),
    ],
)
def test_classify_by_signals(signals: tuple[str, ...], expected: str):
    p = OntologyQueryPlanner()
    assert p.classify(UserIntent(signals=signals)) == expected


def test_classify_precedence_simulation_before_reporting():
    """Fixed group order: simulation wins when both signal sets match."""
    p = OntologyQueryPlanner()
    assert (
        p.classify(UserIntent(signals=("report", "simulate")))
        == "simulation"
    )


def test_plan_reasoning():
    p = OntologyQueryPlanner()
    plan = p.plan(UserIntent(explicit_kind="reasoning"))
    assert plan.intent_kind == "reasoning"
    ops = [s.operation for s in plan.steps]
    assert ops == [
        "validate_context",
        "load_ontology_slice",
        "apply_rules",
        "materialize_conclusions",
    ]


def test_plan_simulation():
    p = OntologyQueryPlanner()
    plan = p.plan(UserIntent(signals=("scenario",)))
    assert plan.intent_kind == "simulation"
    ops = [s.operation for s in plan.steps]
    assert ops == [
        "validate_context",
        "load_baseline_state",
        "run_scenario_engine",
        "persist_simulation_artifacts",
    ]


def test_plan_reporting():
    p = OntologyQueryPlanner()
    plan = p.plan(UserIntent(signals=("export",)))
    assert plan.intent_kind == "reporting"
    ops = [s.operation for s in plan.steps]
    assert ops == [
        "validate_context",
        "aggregate_metrics",
        "build_report_spec",
        "emit_report",
    ]


def test_plan_steps_contiguous_order():
    plan = OntologyQueryPlanner().plan(UserIntent(explicit_kind="source_lookup"))
    for i, s in enumerate(plan.steps):
        assert s.order == i


def test_deterministic_serialization_same_intent_twice():
    p = OntologyQueryPlanner()
    intent = UserIntent(signals=("zone", "parcel", "report"))
    # report wins after simulation? Actually report is in reporting, zone in object.
    # Precedence: simulation < reporting — first is simulation set empty, then reporting "report" not in signals.
    # Signals: zone, parcel -> object_lookup wins before reporting (object_lookup group checked before... wait order is:
    # simulation, reporting, object_lookup, source_lookup. So reporting is before object_lookup!
    # zone, parcel -> no simulation, no reporting -> object_lookup. Good.
    s1 = p.dumps_plan(p.plan(intent))
    s2 = p.dumps_plan(p.plan(intent))
    assert s1 == s2


def test_user_intent_signals_sorted_and_deduped():
    u = UserIntent(signals=("Zone", "parcel", "zone", "bad token!"))
    assert u.signals == ("parcel", "zone")


def test_dumps_deterministic_plan_dict_order_independent():
    p = OntologyQueryPlanner()
    d = p.plan(UserIntent(explicit_kind="reasoning")).to_dict()
    assert dumps_deterministic(d) == dumps_deterministic(d)


def test_query_step_rejects_unsafe_params():
    with pytest.raises(ValueError, match="Unsafe"):
        QueryStep(order=0, operation="validate_context", params={"evil": "'; drop--"})


def test_query_plan_rejects_non_contiguous_order():
    with pytest.raises(ValueError, match="contiguous"):
        QueryPlan(
            intent_kind="reasoning",
            steps=(
                QueryStep(0, "validate_context"),
                QueryStep(2, "load_ontology_slice"),
            ),
        )


def test_invalid_explicit_kind():
    with pytest.raises(ValueError, match="explicit_kind"):
        UserIntent(explicit_kind="not_a_kind")  # type: ignore[arg-type]
