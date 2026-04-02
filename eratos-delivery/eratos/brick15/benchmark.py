"""
ERATOS — Brique 15: Field Benchmark / Ground Truth Engine

Mesure le système sur des cas terrain annotés : précision / rappel sur des
ensembles d’items (règles, zones, tags), latence, correspondance exacte des
sorties réglementaires structurées, et score agrégé.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

# ── Canonicalisation (ordre stable pour comparaison et JSON) ─────────────


def _deep_sort_dict(d: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in sorted(d.keys()):
        v = d[k]
        if isinstance(v, dict):
            out[str(k)] = _deep_sort_dict(v)
        elif isinstance(v, list):
            out[str(k)] = [_canonicalize(x) for x in v]
        else:
            out[str(k)] = v
    return out


def _canonicalize(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, dict):
        return _deep_sort_dict(obj)
    if isinstance(obj, list):
        return [_canonicalize(x) for x in obj]
    raise TypeError(f"Unsupported type for canonical JSON: {type(obj)!r}")


def dumps_deterministic(data: Any) -> str:
    """Sérialisation JSON déterministe (clés triées, pas d’espace superflu)."""
    c = _canonicalize(data)
    return json.dumps(c, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def regulatory_outputs_equal(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    """Égalité sémantique des sorties réglementaires après normalisation."""
    return _canonicalize(expected) == _canonicalize(actual)


def _precision_recall_coverage(
    expected: frozenset[str], predicted: frozenset[str]
) -> tuple[float, float, float, int, int, int]:
    """
    Précision, rappel et « coverage » (identique au rappel sur les items attendus).

    Cas limites :
    - attendu et prédit vides : précision = rappel = coverage = 1.0
    - attendu vide, prédit non vide : précision = 0, rappel = coverage = 1.0
    """
    if not expected and not predicted:
        return 1.0, 1.0, 1.0, 0, 0, 0
    if not expected:
        tp = 0
        fp = len(predicted)
        fn = 0
        return (0.0 if fp > 0 else 1.0), 1.0, 1.0, tp, fp, fn

    tp = len(expected & predicted)
    fp = len(predicted - expected)
    fn = len(expected - predicted)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    coverage = recall
    return precision, recall, coverage, tp, fp, fn


def _case_aggregate_score(
    precision: float, recall: float, regulatory_exact: bool, latency_ms: float
) -> float:
    """
    Score agrégé par cas : moyenne pondérée de précision, rappel, match réglementaire,
    et composante latence (1.0 si latence nulle, décroît vers 0).
    """
    exact_f = 1.0 if regulatory_exact else 0.0
    # Composante latence bornée : cible ~500 ms → ~0.5 à 500 ms
    latency_component = 1.0 / (1.0 + latency_ms / 500.0)
    return (
        0.30 * precision
        + 0.30 * recall
        + 0.25 * exact_f
        + 0.15 * latency_component
    )


# ── Modèles de données ───────────────────────────────────────────────────


@dataclass(frozen=True)
class GroundTruthCase:
    """Cas terrain : vérité sur les items et sur la sortie réglementaire attendue."""

    case_id: str
    expected_items: frozenset[str]
    expected_regulatory: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "expected_items": sorted(self.expected_items),
            "expected_regulatory": _deep_sort_dict(dict(self.expected_regulatory)),
            "metadata": _deep_sort_dict(dict(self.metadata)),
        }


@dataclass(frozen=True)
class SystemPrediction:
    """Réponse du système évalué pour un cas."""

    predicted_items: frozenset[str]
    regulatory_output: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BenchmarkResult:
    """Métriques pour un cas après exécution."""

    case_id: str
    precision: float
    recall: float
    coverage: float
    latency_ms: float
    regulatory_exact_match: bool
    aggregate_case_score: float
    tp: int
    fp: int
    fn: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "aggregate_case_score": self.aggregate_case_score,
            "case_id": self.case_id,
            "coverage": self.coverage,
            "fn": self.fn,
            "fp": self.fp,
            "latency_ms": self.latency_ms,
            "precision": self.precision,
            "recall": self.recall,
            "regulatory_exact_match": self.regulatory_exact_match,
            "tp": self.tp,
        }


@dataclass(frozen=True)
class BenchmarkReport:
    """Rapport global : une ligne par cas + agrégats."""

    results: tuple[BenchmarkResult, ...]
    mean_precision: float
    mean_recall: float
    mean_coverage: float
    mean_latency_ms: float
    regulatory_exact_rate: float
    aggregate_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "aggregate_score": self.aggregate_score,
            "mean_coverage": self.mean_coverage,
            "mean_latency_ms": self.mean_latency_ms,
            "mean_precision": self.mean_precision,
            "mean_recall": self.mean_recall,
            "regulatory_exact_rate": self.regulatory_exact_rate,
            "results": [r.to_dict() for r in sorted(self.results, key=lambda x: x.case_id)],
        }


class FieldBenchmarkEngine:
    """
    Exécute une suite de cas, appelle le prédicteur, calcule les métriques.
    """

    def run(
        self,
        cases: Sequence[GroundTruthCase],
        predict_fn: Callable[[GroundTruthCase], SystemPrediction],
    ) -> BenchmarkReport:
        ordered = sorted(cases, key=lambda c: c.case_id)
        results: list[BenchmarkResult] = []

        for case in ordered:
            t0 = time.perf_counter()
            pred = predict_fn(case)
            latency_ms = (time.perf_counter() - t0) * 1000.0

            prec, rec, cov, tp, fp, fn = _precision_recall_coverage(
                case.expected_items, pred.predicted_items
            )
            exact = regulatory_outputs_equal(
                case.expected_regulatory, pred.regulatory_output
            )
            agg = _case_aggregate_score(prec, rec, exact, latency_ms)

            results.append(
                BenchmarkResult(
                    case_id=case.case_id,
                    precision=prec,
                    recall=rec,
                    coverage=cov,
                    latency_ms=latency_ms,
                    regulatory_exact_match=exact,
                    aggregate_case_score=agg,
                    tp=tp,
                    fp=fp,
                    fn=fn,
                )
            )

        n = len(results)
        if n == 0:
            return BenchmarkReport(
                results=(),
                mean_precision=0.0,
                mean_recall=0.0,
                mean_coverage=0.0,
                mean_latency_ms=0.0,
                regulatory_exact_rate=0.0,
                aggregate_score=0.0,
            )

        mean_p = sum(r.precision for r in results) / n
        mean_r = sum(r.recall for r in results) / n
        mean_c = sum(r.coverage for r in results) / n
        mean_lat = sum(r.latency_ms for r in results) / n
        exact_rate = sum(1 for r in results if r.regulatory_exact_match) / n
        agg_global = sum(r.aggregate_case_score for r in results) / n

        return BenchmarkReport(
            results=tuple(sorted(results, key=lambda x: x.case_id)),
            mean_precision=mean_p,
            mean_recall=mean_r,
            mean_coverage=mean_c,
            mean_latency_ms=mean_lat,
            regulatory_exact_rate=exact_rate,
            aggregate_score=agg_global,
        )
