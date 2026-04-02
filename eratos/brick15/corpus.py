"""Versioned benchmark corpora, stratified summaries, and error diagnostics."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Literal, Sequence

from .benchmark import (
    BenchmarkReport,
    FieldBenchmarkEngine,
    GroundTruthCase,
    SystemPrediction,
    _deep_sort_dict,
    dumps_deterministic,
    regulatory_outputs_equal,
)


ErrorTaxonomy = Literal[
    "missing_rule",
    "incorrect_application",
    "legal_ambiguity",
    "geometric_limit",
    "context_dependency",
    "data_gap",
]


def _normalize_case_dict(data: dict[str, Any]) -> dict[str, Any]:
    facts = data.get("facts") or {}
    expected_items = data.get("expected_items") or []
    expected_regulatory = data.get("expected_regulatory") or {}
    metadata = data.get("metadata") or {}
    return {
        "case_id": str(data["case_id"]),
        "parcel_id": str(data.get("parcel_id", "")),
        "metric": str(data["metric"]),
        "facts": _deep_sort_dict(dict(facts)),
        "expected_items": sorted(str(x) for x in expected_items),
        "expected_regulatory": _deep_sort_dict(dict(expected_regulatory)),
        "metadata": _deep_sort_dict(dict(metadata)),
    }


@dataclass(frozen=True)
class BenchmarkCorpusCase:
    case_id: str
    parcel_id: str
    metric: str
    facts: dict[str, Any]
    expected_items: frozenset[str]
    expected_regulatory: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def canton(self) -> str:
        return str(self.facts.get("canton", self.metadata.get("canton", "")))

    def to_ground_truth_case(self) -> GroundTruthCase:
        return GroundTruthCase(
            case_id=self.case_id,
            expected_items=self.expected_items,
            expected_regulatory=self.expected_regulatory,
            metadata={
                "parcel_id": self.parcel_id,
                "metric": self.metric,
                **dict(self.metadata),
            },
        )

    def to_dict(self) -> dict[str, Any]:
        return _normalize_case_dict(
            {
                "case_id": self.case_id,
                "parcel_id": self.parcel_id,
                "metric": self.metric,
                "facts": self.facts,
                "expected_items": sorted(self.expected_items),
                "expected_regulatory": self.expected_regulatory,
                "metadata": self.metadata,
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BenchmarkCorpusCase:
        d = _normalize_case_dict(data)
        return cls(
            case_id=d["case_id"],
            parcel_id=d["parcel_id"],
            metric=d["metric"],
            facts=d["facts"],
            expected_items=frozenset(d["expected_items"]),
            expected_regulatory=d["expected_regulatory"],
            metadata=d["metadata"],
        )


@dataclass(frozen=True)
class BenchmarkCorpus:
    corpus_id: str
    version: str
    cases: tuple[BenchmarkCorpusCase, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cases": [c.to_dict() for c in sorted(self.cases, key=lambda x: x.case_id)],
            "corpus_id": self.corpus_id,
            "metadata": _deep_sort_dict(dict(self.metadata)),
            "version": self.version,
        }

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(dumps_deterministic(self.to_dict()), encoding="utf-8")
        return p

    @classmethod
    def load(cls, path: str | Path) -> BenchmarkCorpus:
        p = Path(path)
        data = __import__("json").loads(p.read_text(encoding="utf-8"))
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BenchmarkCorpus:
        return cls(
            corpus_id=str(data["corpus_id"]),
            version=str(data["version"]),
            cases=tuple(
                sorted(
                    (BenchmarkCorpusCase.from_dict(x) for x in data.get("cases", [])),
                    key=lambda c: c.case_id,
                )
            ),
            metadata=_deep_sort_dict(dict(data.get("metadata") or {})),
        )


@dataclass(frozen=True)
class BenchmarkSliceSummary:
    key: str
    count: int
    mean_precision: float
    mean_recall: float
    regulatory_exact_rate: float
    aggregate_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "aggregate_score": self.aggregate_score,
            "count": self.count,
            "key": self.key,
            "mean_precision": self.mean_precision,
            "mean_recall": self.mean_recall,
            "regulatory_exact_rate": self.regulatory_exact_rate,
        }


@dataclass(frozen=True)
class BenchmarkFailureDetail:
    case_id: str
    parcel_id: str
    metric: str
    canton: str
    expected_only: tuple[str, ...]
    predicted_only: tuple[str, ...]
    regulatory_exact_match: bool
    taxonomy: ErrorTaxonomy
    rationale: str
    expected_regulatory: dict[str, Any] = field(default_factory=dict)
    predicted_regulatory: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "canton": self.canton,
            "case_id": self.case_id,
            "expected_only": list(self.expected_only),
            "expected_regulatory": _deep_sort_dict(dict(self.expected_regulatory)),
            "metric": self.metric,
            "parcel_id": self.parcel_id,
            "predicted_only": list(self.predicted_only),
            "predicted_regulatory": _deep_sort_dict(dict(self.predicted_regulatory)),
            "rationale": self.rationale,
            "regulatory_exact_match": self.regulatory_exact_match,
            "taxonomy": self.taxonomy,
        }


@dataclass(frozen=True)
class FailureBucketSummary:
    key: str
    count: int
    failure_rate: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "failure_rate": self.failure_rate,
            "key": self.key,
        }


@dataclass(frozen=True)
class CorpusBenchmarkDiagnostics:
    corpus_id: str
    version: str
    failures: tuple[BenchmarkFailureDetail, ...]
    by_metric_failure_rate: tuple[FailureBucketSummary, ...]
    by_canton_failure_rate: tuple[FailureBucketSummary, ...]
    by_taxonomy: tuple[FailureBucketSummary, ...]
    missing_expected_items: tuple[tuple[str, int], ...]
    unexpected_predicted_items: tuple[tuple[str, int], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "by_canton_failure_rate": [
                row.to_dict() for row in sorted(self.by_canton_failure_rate, key=lambda x: x.key)
            ],
            "by_metric_failure_rate": [
                row.to_dict() for row in sorted(self.by_metric_failure_rate, key=lambda x: x.key)
            ],
            "by_taxonomy": [row.to_dict() for row in sorted(self.by_taxonomy, key=lambda x: x.key)],
            "corpus_id": self.corpus_id,
            "failures": [row.to_dict() for row in sorted(self.failures, key=lambda x: x.case_id)],
            "missing_expected_items": [[item, count] for item, count in self.missing_expected_items],
            "unexpected_predicted_items": [
                [item, count] for item, count in self.unexpected_predicted_items
            ],
            "version": self.version,
        }


@dataclass(frozen=True)
class CorpusBenchmarkReport:
    corpus_id: str
    version: str
    report: BenchmarkReport
    by_metric: tuple[BenchmarkSliceSummary, ...]
    by_canton: tuple[BenchmarkSliceSummary, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "by_canton": [x.to_dict() for x in self.by_canton],
            "by_metric": [x.to_dict() for x in self.by_metric],
            "corpus_id": self.corpus_id,
            "report": self.report.to_dict(),
            "version": self.version,
        }


class CorpusBenchmarkRunner:
    """Runs a persistent corpus and computes stratified summaries."""

    def __init__(self) -> None:
        self._engine = FieldBenchmarkEngine()

    def run(
        self,
        corpus: BenchmarkCorpus,
        predict_fn: Callable[[BenchmarkCorpusCase], SystemPrediction],
    ) -> CorpusBenchmarkReport:
        ordered_cases = tuple(sorted(corpus.cases, key=lambda c: c.case_id))
        case_map = {c.case_id: c for c in ordered_cases}
        base_report = self._engine.run(
            [c.to_ground_truth_case() for c in ordered_cases],
            lambda gt: predict_fn(case_map[gt.case_id]),
        )
        return CorpusBenchmarkReport(
            corpus_id=corpus.corpus_id,
            version=corpus.version,
            report=base_report,
            by_metric=self._summaries(base_report, ordered_cases, lambda c: c.metric),
            by_canton=self._summaries(base_report, ordered_cases, lambda c: c.canton or "UNKNOWN"),
        )

    def diagnose(
        self,
        corpus: BenchmarkCorpus,
        predict_fn: Callable[[BenchmarkCorpusCase], SystemPrediction],
    ) -> CorpusBenchmarkDiagnostics:
        ordered_cases = tuple(sorted(corpus.cases, key=lambda c: c.case_id))
        failures: list[BenchmarkFailureDetail] = []
        by_metric_counts: dict[str, list[bool]] = {}
        by_canton_counts: dict[str, list[bool]] = {}
        taxonomy_counts: dict[str, int] = {}
        missing_counts: dict[str, int] = {}
        unexpected_counts: dict[str, int] = {}

        for case in ordered_cases:
            prediction = predict_fn(case)
            expected_only = tuple(sorted(case.expected_items - prediction.predicted_items))
            predicted_only = tuple(sorted(prediction.predicted_items - case.expected_items))
            regulatory_exact = regulatory_outputs_equal(
                case.expected_regulatory, prediction.regulatory_output
            )
            failed = bool(expected_only or predicted_only or not regulatory_exact)

            by_metric_counts.setdefault(case.metric, []).append(failed)
            by_canton_counts.setdefault(case.canton or "UNKNOWN", []).append(failed)

            for item in expected_only:
                missing_counts[item] = missing_counts.get(item, 0) + 1
            for item in predicted_only:
                unexpected_counts[item] = unexpected_counts.get(item, 0) + 1

            if failed:
                taxonomy, rationale = self._classify_failure(
                    case=case,
                    prediction=prediction,
                    expected_only=expected_only,
                    predicted_only=predicted_only,
                    regulatory_exact=regulatory_exact,
                )
                taxonomy_counts[taxonomy] = taxonomy_counts.get(taxonomy, 0) + 1
                failures.append(
                    BenchmarkFailureDetail(
                        case_id=case.case_id,
                        parcel_id=case.parcel_id,
                        metric=case.metric,
                        canton=case.canton or "UNKNOWN",
                        expected_only=expected_only,
                        predicted_only=predicted_only,
                        regulatory_exact_match=regulatory_exact,
                        taxonomy=taxonomy,
                        rationale=rationale,
                        expected_regulatory=case.expected_regulatory,
                        predicted_regulatory=prediction.regulatory_output,
                    )
                )

        def summarize_failures(counts: dict[str, list[bool]]) -> tuple[FailureBucketSummary, ...]:
            rows: list[FailureBucketSummary] = []
            for key in sorted(counts.keys()):
                flags = counts[key]
                total = len(flags)
                rate = sum(1 for flag in flags if flag) / total if total else 0.0
                rows.append(FailureBucketSummary(key=key, count=total, failure_rate=rate))
            return tuple(rows)

        def sort_counts(items: dict[str, int]) -> tuple[tuple[str, int], ...]:
            return tuple(sorted(items.items(), key=lambda row: (-row[1], row[0])))

        return CorpusBenchmarkDiagnostics(
            corpus_id=corpus.corpus_id,
            version=corpus.version,
            failures=tuple(sorted(failures, key=lambda row: row.case_id)),
            by_metric_failure_rate=summarize_failures(by_metric_counts),
            by_canton_failure_rate=summarize_failures(by_canton_counts),
            by_taxonomy=tuple(
                FailureBucketSummary(
                    key=key,
                    count=count,
                    failure_rate=count / len(failures) if failures else 0.0,
                )
                for key, count in sorted(taxonomy_counts.items(), key=lambda row: row[0])
            ),
            missing_expected_items=sort_counts(missing_counts),
            unexpected_predicted_items=sort_counts(unexpected_counts),
        )

    @staticmethod
    def _classify_failure(
        case: BenchmarkCorpusCase,
        prediction: SystemPrediction,
        expected_only: tuple[str, ...],
        predicted_only: tuple[str, ...],
        regulatory_exact: bool,
    ) -> tuple[ErrorTaxonomy, str]:
        metadata = {str(k): v for k, v in case.metadata.items()}
        metric = case.metric.lower()

        if metadata.get("ambiguity_level") or metadata.get("interpretable_variants"):
            return "legal_ambiguity", "Case is explicitly marked as legally ambiguous."

        if metadata.get("missing_data_fields") or metadata.get("requires_external_data"):
            return "data_gap", "Prediction depends on external or missing contextual data."

        if metadata.get("context_sensitive") or metadata.get("communal_override"):
            return "context_dependency", "Outcome depends on contextual overrides not fully encoded."

        if (
            metadata.get("geometry_sensitive")
            or metric in {"setback_m", "footprint_m2", "build_envelope_m2"}
            or "geometry" in " ".join(str(x) for x in metadata.keys()).lower()
        ):
            return "geometric_limit", "Failure is associated with geometry-sensitive reasoning."

        if expected_only and not prediction.predicted_items:
            return "missing_rule", "Expected rule was not activated by the engine."

        if expected_only and predicted_only:
            return "incorrect_application", "Engine activated a competing rule instead of the expected one."

        if not regulatory_exact:
            return "incorrect_application", "Engine reached a different regulatory output than expected."

        return "context_dependency", "Failure could not be reduced to a single rule mismatch."

    def _summaries(
        self,
        report: BenchmarkReport,
        cases: Sequence[BenchmarkCorpusCase],
        key_fn: Callable[[BenchmarkCorpusCase], str],
    ) -> tuple[BenchmarkSliceSummary, ...]:
        rows_by_case = {r.case_id: r for r in report.results}
        buckets: dict[str, list[Any]] = {}
        for case in cases:
            buckets.setdefault(key_fn(case), []).append(rows_by_case[case.case_id])

        summaries: list[BenchmarkSliceSummary] = []
        for key in sorted(buckets):
            rows = buckets[key]
            n = len(rows)
            summaries.append(
                BenchmarkSliceSummary(
                    key=key,
                    count=n,
                    mean_precision=sum(r.precision for r in rows) / n,
                    mean_recall=sum(r.recall for r in rows) / n,
                    regulatory_exact_rate=sum(1 for r in rows if r.regulatory_exact_match) / n,
                    aggregate_score=sum(r.aggregate_case_score for r in rows) / n,
                )
            )
        return tuple(summaries)
