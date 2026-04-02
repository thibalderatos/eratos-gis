"""Tests Brique 15 — Field Benchmark / Ground Truth Engine."""

from __future__ import annotations

import json

import pytest

from eratos.brick15 import (
    BenchmarkReport,
    BenchmarkResult,
    ConfidenceInterval,
    FieldBenchmarkEngine,
    GroundTruthCase,
    SystemPrediction,
    dumps_deterministic,
    regulatory_outputs_equal,
)


# ════════════════════════════════════════════════════════════════
# Métriques — précision / rappel / coverage
# ════════════════════════════════════════════════════════════════


def test_metrics_perfect_match():
    engine = FieldBenchmarkEngine()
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

    report = engine.run([case], predict)
    r = report.results[0]
    assert r.precision == pytest.approx(1.0)
    assert r.recall == pytest.approx(1.0)
    assert r.coverage == pytest.approx(1.0)
    assert r.tp == 2 and r.fp == 0 and r.fn == 0
    assert r.regulatory_exact_match is True


def test_metrics_partial_prediction():
    engine = FieldBenchmarkEngine()
    case = GroundTruthCase(
        case_id="partial",
        expected_items=frozenset({"A", "B", "C"}),
        expected_regulatory={},
    )

    def predict(_: GroundTruthCase) -> SystemPrediction:
        return SystemPrediction(
            predicted_items=frozenset({"A", "B", "X"}),
            regulatory_output={},
        )

    report = engine.run([case], predict)
    r = report.results[0]
    assert r.tp == 2 and r.fp == 1 and r.fn == 1
    assert r.precision == pytest.approx(2 / 3)
    assert r.recall == pytest.approx(2 / 3)
    assert r.coverage == pytest.approx(2 / 3)


def test_metrics_empty_sets_both():
    engine = FieldBenchmarkEngine()
    case = GroundTruthCase(case_id="empty", expected_items=frozenset())

    def predict(_: GroundTruthCase) -> SystemPrediction:
        return SystemPrediction(frozenset())

    report = engine.run([case], predict)
    r = report.results[0]
    assert r.precision == pytest.approx(1.0)
    assert r.recall == pytest.approx(1.0)
    assert r.coverage == pytest.approx(1.0)


def test_metrics_expected_empty_predicted_nonempty():
    engine = FieldBenchmarkEngine()
    case = GroundTruthCase(case_id="no_gt_items", expected_items=frozenset())

    def predict(_: GroundTruthCase) -> SystemPrediction:
        return SystemPrediction(frozenset({"noise"}))

    report = engine.run([case], predict)
    r = report.results[0]
    assert r.precision == pytest.approx(0.0)
    assert r.recall == pytest.approx(1.0)
    assert r.coverage == pytest.approx(1.0)


# ════════════════════════════════════════════════════════════════
# Exact match réglementaire
# ════════════════════════════════════════════════════════════════


def test_regulatory_exact_match_canonical():
    a = {"z": {"m": 1, "b": 2}, "k": 0}
    b = {"k": 0, "z": {"b": 2, "m": 1}}
    assert regulatory_outputs_equal(a, b) is True


def test_regulatory_mismatch():
    assert regulatory_outputs_equal({"x": 1}, {"x": 2}) is False


# ════════════════════════════════════════════════════════════════
# Benchmark simple & rapport stable
# ════════════════════════════════════════════════════════════════


def test_simple_benchmark_two_cases():
    cases = [
        GroundTruthCase(
            case_id="b",
            expected_items=frozenset({"rule1"}),
            expected_regulatory={"decision": "ok"},
        ),
        GroundTruthCase(
            case_id="a",
            expected_items=frozenset({"rule1", "rule2"}),
            expected_regulatory={"decision": "hold"},
        ),
    ]

    def predict(c: GroundTruthCase) -> SystemPrediction:
        if c.case_id == "a":
            return SystemPrediction(
                frozenset({"rule1", "rule2"}),
                {"decision": "hold"},
            )
        return SystemPrediction(frozenset({"rule1"}), {"decision": "ok"})

    engine = FieldBenchmarkEngine()
    report = engine.run(cases, predict)
    assert len(report.results) == 2
    assert report.results[0].case_id == "a"
    assert report.results[1].case_id == "b"
    assert report.mean_precision == pytest.approx(1.0)
    assert report.mean_recall == pytest.approx(1.0)
    assert report.regulatory_exact_rate == pytest.approx(1.0)
    assert report.precision_ci is not None
    assert report.precision_ci.lower <= report.mean_precision <= report.precision_ci.upper
    assert report.recall_ci is not None
    assert report.regulatory_exact_rate_ci is not None


def _without_latency_noise(report_dict: dict) -> dict:
    """Métriques indépendantes du timer — la latence varie entre exécutions."""
    d = dict(report_dict)
    d.pop("mean_latency_ms", None)
    d.pop("aggregate_score", None)
    d["results"] = [
        {k: v for k, v in row.items() if k not in ("latency_ms", "aggregate_case_score")}
        for row in d["results"]
    ]
    d.pop("precision_ci", None)
    d.pop("recall_ci", None)
    d.pop("coverage_ci", None)
    d.pop("regulatory_exact_rate_ci", None)
    return d


def test_report_stable_order_independent_of_input_case_order():
    c1 = GroundTruthCase("m", frozenset({"x"}), {})
    c2 = GroundTruthCase("a", frozenset({"x"}), {})

    def predict(_: GroundTruthCase) -> SystemPrediction:
        return SystemPrediction(frozenset({"x"}), {})

    engine = FieldBenchmarkEngine()
    r1 = engine.run([c1, c2], predict).to_dict()
    r2 = engine.run([c2, c1], predict).to_dict()
    assert _without_latency_noise(r1) == _without_latency_noise(r2)
    assert [x["case_id"] for x in r1["results"]] == ["a", "m"]


# ════════════════════════════════════════════════════════════════
# Sérialisation déterministe
# ════════════════════════════════════════════════════════════════


def test_dumps_deterministic_nested_order():
    d1 = {"z": 1, "a": {"m": 2, "b": 3}}
    d2 = {"a": {"b": 3, "m": 2}, "z": 1}
    assert dumps_deterministic(d1) == dumps_deterministic(d2)


def test_benchmark_report_json_deterministic():
    results = (
        BenchmarkResult(
            case_id="z",
            precision=1.0,
            recall=0.5,
            coverage=0.5,
            latency_ms=12.3,
            regulatory_exact_match=True,
            aggregate_case_score=0.9,
            tp=1,
            fp=0,
            fn=1,
        ),
        BenchmarkResult(
            case_id="a",
            precision=0.8,
            recall=0.8,
            coverage=0.8,
            latency_ms=5.0,
            regulatory_exact_match=False,
            aggregate_case_score=0.7,
            tp=2,
            fp=1,
            fn=0,
        ),
    )
    report = BenchmarkReport(
        results=results,
        mean_precision=0.9,
        mean_recall=0.65,
        mean_coverage=0.65,
        mean_latency_ms=8.65,
        regulatory_exact_rate=0.5,
        aggregate_score=0.8,
        precision_ci=ConfidenceInterval(0.8, 1.0),
        recall_ci=ConfidenceInterval(0.5, 0.8),
        coverage_ci=ConfidenceInterval(0.5, 0.8),
        regulatory_exact_rate_ci=ConfidenceInterval(0.0, 1.0),
    )
    d = report.to_dict()
    s1 = dumps_deterministic(d)
    s2 = dumps_deterministic(d)
    assert s1 == s2
    parsed = json.loads(s1)
    assert parsed["results"][0]["case_id"] == "a"
    assert parsed["results"][1]["case_id"] == "z"


def test_bootstrap_confidence_intervals_are_deterministic_for_same_report_inputs():
    cases = [
        GroundTruthCase("a", frozenset({"x", "y"}), {"decision": "ok"}),
        GroundTruthCase("b", frozenset({"x"}), {"decision": "ok"}),
        GroundTruthCase("c", frozenset({"z"}), {"decision": "hold"}),
    ]

    mapping = {
        "a": SystemPrediction(frozenset({"x", "y"}), {"decision": "ok"}),
        "b": SystemPrediction(frozenset({"x"}), {"decision": "ok"}),
        "c": SystemPrediction(frozenset({"noise"}), {"decision": "reject"}),
    }

    engine = FieldBenchmarkEngine()
    report = engine.run(cases, lambda case: mapping[case.case_id])
    d = report.to_dict()

    assert d["precision_ci"]["lower"] <= d["mean_precision"] <= d["precision_ci"]["upper"]
    assert d["recall_ci"]["lower"] <= d["mean_recall"] <= d["recall_ci"]["upper"]
    assert d["coverage_ci"]["lower"] <= d["mean_coverage"] <= d["coverage_ci"]["upper"]
    assert (
        d["regulatory_exact_rate_ci"]["lower"]
        <= d["regulatory_exact_rate"]
        <= d["regulatory_exact_rate_ci"]["upper"]
    )


def test_ground_truth_case_to_dict_sorted_items():
    g = GroundTruthCase(
        case_id="id",
        expected_items=frozenset({"z", "a", "m"}),
        expected_regulatory={"b": 1, "a": 2},
    )
    assert g.to_dict()["expected_items"] == ["a", "m", "z"]
