"""Tests — field benchmark (delivery)."""

from __future__ import annotations

import pytest

from eratos.brick15 import (
    FieldBenchmarkEngine,
    GroundTruthCase,
    SystemPrediction,
    regulatory_outputs_equal,
)


def test_perfect_match():
    eng = FieldBenchmarkEngine()
    case = GroundTruthCase(
        case_id="c1",
        expected_items=frozenset({"A", "B"}),
        expected_regulatory={"H_max_m": 10.0, "zone": "Z5"},
    )

    def predict(_: GroundTruthCase) -> SystemPrediction:
        return SystemPrediction(
            predicted_items=frozenset({"A", "B"}),
            regulatory_output={"zone": "Z5", "H_max_m": 10.0},
        )

    r = eng.run([case], predict).results[0]
    assert r.precision == pytest.approx(1.0)
    assert r.regulatory_exact_match is True


def test_regulatory_outputs_equal():
    assert regulatory_outputs_equal({"a": 1, "b": {"x": 2}}, {"b": {"x": 2}, "a": 1})
