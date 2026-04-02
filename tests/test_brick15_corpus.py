from __future__ import annotations

import json

from eratos.brick15 import (
    BenchmarkCorpus,
    BenchmarkCorpusCase,
    CorpusBenchmarkRunner,
    SystemPrediction,
    dumps_deterministic,
)


def _sample_corpus() -> BenchmarkCorpus:
    return BenchmarkCorpus(
        corpus_id="research_ge_vd_v1",
        version="2026.04",
        metadata={"scope": "research", "territories": ["GE", "VD"]},
        cases=(
            BenchmarkCorpusCase(
                case_id="ge_ius_base",
                parcel_id="P-GE-1",
                metric="IUS",
                facts={"canton": "GE", "zone": "Zone5", "area_m2": 820},
                expected_items=frozenset({"LCI GE Art.59 al.1"}),
                expected_regulatory={"IUS": 0.25, "source": "LCI GE Art.59 al.1"},
            ),
            BenchmarkCorpusCase(
                case_id="vd_height_base",
                parcel_id="P-VD-1",
                metric="H_max_m",
                facts={"canton": "VD", "zone": "ZoneVilla", "h_pga_communal": 7.0},
                expected_items=frozenset({"RLATC VD Art.84"}),
                expected_regulatory={"H_max_m": 7.0, "source": "RLATC VD Art.84"},
            ),
            BenchmarkCorpusCase(
                case_id="vd_ius_bonus",
                parcel_id="P-VD-2",
                metric="IUS",
                facts={"canton": "VD", "zone": "ZoneVilla", "ius_pga_communal": 0.4},
                expected_items=frozenset({"LATC VD Art.79 al.3"}),
                expected_regulatory={"IUS": 0.46, "source": "LATC VD Art.79 al.3"},
            ),
        ),
    )


def _without_latency_noise(report_dict: dict) -> dict:
    clone = dict(report_dict)
    report = dict(clone["report"])
    report.pop("mean_latency_ms", None)
    report.pop("aggregate_score", None)
    report["results"] = [
        {k: v for k, v in row.items() if k not in ("latency_ms", "aggregate_case_score")}
        for row in report["results"]
    ]
    clone["report"] = report
    for bucket in ("by_metric", "by_canton"):
        clone[bucket] = [
            {k: v for k, v in row.items() if k != "aggregate_score"}
            for row in clone[bucket]
        ]
    return clone


def test_corpus_save_load_roundtrip(tmp_path):
    corpus = _sample_corpus()
    path = tmp_path / "corpus.json"
    corpus.save(path)
    loaded = BenchmarkCorpus.load(path)
    assert loaded.to_dict() == corpus.to_dict()


def test_corpus_json_is_deterministic(tmp_path):
    corpus = _sample_corpus()
    path = tmp_path / "corpus.json"
    corpus.save(path)
    first = path.read_text(encoding="utf-8")
    corpus.save(path)
    second = path.read_text(encoding="utf-8")
    assert first == second
    parsed = json.loads(first)
    assert [c["case_id"] for c in parsed["cases"]] == [
        "ge_ius_base",
        "vd_height_base",
        "vd_ius_bonus",
    ]


def test_runner_produces_metric_and_canton_slices():
    corpus = _sample_corpus()
    runner = CorpusBenchmarkRunner()

    def predict(case: BenchmarkCorpusCase) -> SystemPrediction:
        if case.case_id == "vd_ius_bonus":
            return SystemPrediction(
                predicted_items=frozenset({"LATC VD Art.79 al.1"}),
                regulatory_output={"IUS": 0.4, "source": "LATC VD Art.79 al.1"},
            )
        return SystemPrediction(
            predicted_items=case.expected_items,
            regulatory_output=case.expected_regulatory,
        )

    report = runner.run(corpus, predict)
    by_metric = {row.key: row for row in report.by_metric}
    by_canton = {row.key: row for row in report.by_canton}

    assert set(by_metric) == {"H_max_m", "IUS"}
    assert set(by_canton) == {"GE", "VD"}
    assert by_canton["GE"].aggregate_score > by_canton["VD"].aggregate_score
    assert by_metric["IUS"].count == 2
    assert by_metric["H_max_m"].count == 1


def test_runner_output_is_deterministic_for_case_order():
    corpus = _sample_corpus()
    reversed_corpus = BenchmarkCorpus(
        corpus_id=corpus.corpus_id,
        version=corpus.version,
        metadata=corpus.metadata,
        cases=tuple(reversed(corpus.cases)),
    )
    runner = CorpusBenchmarkRunner()

    def predict(case: BenchmarkCorpusCase) -> SystemPrediction:
        return SystemPrediction(
            predicted_items=case.expected_items,
            regulatory_output=case.expected_regulatory,
        )

    r1 = runner.run(corpus, predict).to_dict()
    r2 = runner.run(reversed_corpus, predict).to_dict()
    assert dumps_deterministic(_without_latency_noise(r1)) == dumps_deterministic(
        _without_latency_noise(r2)
    )


def test_case_to_ground_truth_case_preserves_metric_and_parcel():
    case = _sample_corpus().cases[0]
    gt = case.to_ground_truth_case()
    assert gt.metadata["metric"] == "IUS"
    assert gt.metadata["parcel_id"] == "P-GE-1"


def test_seed_corpus_file_loads():
    corpus = BenchmarkCorpus.load("tests/data/benchmark_corpus_ge_vd_v1.json")
    assert corpus.corpus_id == "benchmark_ge_vd_v1"
    assert corpus.version == "2026.04"
    assert len(corpus.cases) == 4
    assert sorted({case.canton for case in corpus.cases}) == ["GE", "VD"]


def test_runner_diagnostics_identify_failures_and_item_frequencies():
    corpus = _sample_corpus()
    runner = CorpusBenchmarkRunner()

    def predict(case: BenchmarkCorpusCase) -> SystemPrediction:
        if case.case_id == "ge_ius_base":
            return SystemPrediction(
                predicted_items=frozenset({"LCI GE Art.59 al.1", "noise_rule"}),
                regulatory_output=case.expected_regulatory,
            )
        if case.case_id == "vd_ius_bonus":
            return SystemPrediction(
                predicted_items=frozenset({"LATC VD Art.79 al.1"}),
                regulatory_output={"IUS": 0.4, "source": "LATC VD Art.79 al.1"},
            )
        return SystemPrediction(
            predicted_items=case.expected_items,
            regulatory_output=case.expected_regulatory,
        )

    diagnostics = runner.diagnose(corpus, predict)
    payload = diagnostics.to_dict()

    assert [row["case_id"] for row in payload["failures"]] == ["ge_ius_base", "vd_ius_bonus"]
    assert payload["missing_expected_items"] == [["LATC VD Art.79 al.3", 1]]
    assert payload["unexpected_predicted_items"] == [["LATC VD Art.79 al.1", 1], ["noise_rule", 1]]

    by_metric = {row["key"]: row for row in payload["by_metric_failure_rate"]}
    by_canton = {row["key"]: row for row in payload["by_canton_failure_rate"]}
    by_taxonomy = {row["key"]: row for row in payload["by_taxonomy"]}
    assert by_metric["IUS"]["failure_rate"] == 1.0
    assert by_metric["H_max_m"]["failure_rate"] == 0.0
    assert by_canton["GE"]["failure_rate"] == 1.0
    assert by_canton["VD"]["failure_rate"] == 0.5
    assert by_taxonomy["incorrect_application"]["count"] == 1
    assert by_taxonomy["context_dependency"]["count"] == 1


def test_runner_diagnostics_are_deterministic():
    corpus = _sample_corpus()
    runner = CorpusBenchmarkRunner()

    def predict(case: BenchmarkCorpusCase) -> SystemPrediction:
        return SystemPrediction(
            predicted_items=frozenset(case.expected_items),
            regulatory_output=case.expected_regulatory,
        )

    d1 = runner.diagnose(corpus, predict).to_dict()
    d2 = runner.diagnose(corpus, predict).to_dict()
    assert dumps_deterministic(d1) == dumps_deterministic(d2)


def test_runner_diagnostics_classify_all_taxonomies():
    corpus = BenchmarkCorpus(
        corpus_id="taxonomy_suite",
        version="2026.04",
        metadata={"scope": "research"},
        cases=(
            BenchmarkCorpusCase(
                case_id="missing_rule_case",
                parcel_id="P1",
                metric="IUS",
                facts={"canton": "GE", "zone": "Zone5"},
                expected_items=frozenset({"LCI GE Art.59 al.1"}),
                expected_regulatory={"IUS": 0.25},
            ),
            BenchmarkCorpusCase(
                case_id="ambiguity_case",
                parcel_id="P2",
                metric="IUS",
                facts={"canton": "GE", "zone": "Zone5"},
                expected_items=frozenset({"RuleA"}),
                expected_regulatory={"IUS": 0.3},
                metadata={"ambiguity_level": "high"},
            ),
            BenchmarkCorpusCase(
                case_id="geometry_case",
                parcel_id="P3",
                metric="setback_m",
                facts={"canton": "GE", "zone": "Zone5"},
                expected_items=frozenset({"GeomRule"}),
                expected_regulatory={"setback_m": 5.0},
                metadata={"geometry_sensitive": True},
            ),
            BenchmarkCorpusCase(
                case_id="context_case",
                parcel_id="P4",
                metric="IUS",
                facts={"canton": "VD", "zone": "ZoneVilla"},
                expected_items=frozenset({"RuleC"}),
                expected_regulatory={"IUS": 0.4},
                metadata={"context_sensitive": True},
            ),
            BenchmarkCorpusCase(
                case_id="data_gap_case",
                parcel_id="P5",
                metric="H_max_m",
                facts={"canton": "VD"},
                expected_items=frozenset({"RuleD"}),
                expected_regulatory={"H_max_m": 7.0},
                metadata={"requires_external_data": True},
            ),
            BenchmarkCorpusCase(
                case_id="incorrect_case",
                parcel_id="P6",
                metric="IUS",
                facts={"canton": "GE", "zone": "Zone5"},
                expected_items=frozenset({"RuleExpected"}),
                expected_regulatory={"IUS": 0.25},
            ),
        ),
    )
    runner = CorpusBenchmarkRunner()

    def predict(case: BenchmarkCorpusCase) -> SystemPrediction:
        if case.case_id == "missing_rule_case":
            return SystemPrediction(frozenset(), {})
        if case.case_id == "ambiguity_case":
            return SystemPrediction(frozenset({"RuleB"}), {"IUS": 0.28})
        if case.case_id == "geometry_case":
            return SystemPrediction(frozenset({"GeomRule"}), {"setback_m": 4.0})
        if case.case_id == "context_case":
            return SystemPrediction(frozenset({"RuleX"}), {"IUS": 0.44})
        if case.case_id == "data_gap_case":
            return SystemPrediction(frozenset({"RuleD"}), {"H_max_m": 6.0})
        return SystemPrediction(frozenset({"RuleUnexpected"}), {"IUS": 0.3})

    diagnostics = runner.diagnose(corpus, predict).to_dict()
    by_case = {row["case_id"]: row for row in diagnostics["failures"]}
    by_taxonomy = {row["key"]: row for row in diagnostics["by_taxonomy"]}

    assert by_case["missing_rule_case"]["taxonomy"] == "missing_rule"
    assert by_case["ambiguity_case"]["taxonomy"] == "legal_ambiguity"
    assert by_case["geometry_case"]["taxonomy"] == "geometric_limit"
    assert by_case["context_case"]["taxonomy"] == "context_dependency"
    assert by_case["data_gap_case"]["taxonomy"] == "data_gap"
    assert by_case["incorrect_case"]["taxonomy"] == "incorrect_application"

    assert by_taxonomy["missing_rule"]["count"] == 1
    assert by_taxonomy["legal_ambiguity"]["count"] == 1
    assert by_taxonomy["geometric_limit"]["count"] == 1
    assert by_taxonomy["context_dependency"]["count"] == 1
    assert by_taxonomy["data_gap"]["count"] == 1
    assert by_taxonomy["incorrect_application"]["count"] == 1
