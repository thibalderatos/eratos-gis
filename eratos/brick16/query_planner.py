"""Ontology Copilot — translate user intent into a safe, deterministic query plan."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Final, Literal

IntentKind = Literal[
    "reasoning",
    "simulation",
    "reporting",
    "object_lookup",
    "source_lookup",
]

_ALLOWED_INTENT: Final[frozenset[str]] = frozenset(
    ("reasoning", "simulation", "reporting", "object_lookup", "source_lookup")
)

# Closed vocabulary for step operations (no dynamic / user-controlled values).
OperationName = Literal[
    "validate_context",
    "load_ontology_slice",
    "apply_rules",
    "materialize_conclusions",
    "load_baseline_state",
    "run_scenario_engine",
    "persist_simulation_artifacts",
    "aggregate_metrics",
    "build_report_spec",
    "emit_report",
    "resolve_territory_scope",
    "query_territorial_objects",
    "attach_context_facts",
    "resolve_source_catalog",
    "query_source_runs",
    "attach_lineage_refs",
]

_TOKEN_RE = re.compile(r"^[a-z0-9_]+$")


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
    """Stable JSON: sorted keys, compact separators, UTF-8 text."""
    c = _canonicalize(data)
    return json.dumps(c, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _normalize_signal(raw: str) -> str | None:
    s = raw.strip().lower().replace("-", "_")
    if not s or not _TOKEN_RE.match(s):
        return None
    return s


# Classification: first matching group wins (fixed order → deterministic).
_SIMULATION_SIGNALS: Final[frozenset[str]] = frozenset(
    {
        "simulate",
        "simulation",
        "scenario",
        "what_if",
        "projection",
        "forecast",
    }
)
_REPORTING_SIGNALS: Final[frozenset[str]] = frozenset(
    {
        "report",
        "reporting",
        "summary",
        "export",
        "dashboard",
        "metrics",
        "kpi",
    }
)
_OBJECT_LOOKUP_SIGNALS: Final[frozenset[str]] = frozenset(
    {
        "parcel",
        "zone",
        "building",
        "object",
        "territorial_object",
        "lookup_object",
        "find_object",
    }
)
_SOURCE_LOOKUP_SIGNALS: Final[frozenset[str]] = frozenset(
    {
        "source",
        "dataset",
        "connector",
        "lineage",
        "provenance",
        "source_run",
        "catalog",
    }
)


@dataclass(frozen=True)
class UserIntent:
    """
    Structured intent input. Only normalized ``signals`` and optional
    ``explicit_kind`` influence planning; no raw user phrase is stored or emitted
    on the plan.
    """

    explicit_kind: IntentKind | None = None
    signals: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.explicit_kind is not None and self.explicit_kind not in _ALLOWED_INTENT:
            raise ValueError(f"Invalid explicit_kind: {self.explicit_kind!r}")
        seen: set[str] = set()
        norm: list[str] = []
        for raw in self.signals:
            t = _normalize_signal(raw)
            if t is None or t in seen:
                continue
            seen.add(t)
            norm.append(t)
        norm.sort()
        object.__setattr__(self, "signals", tuple(norm))


@dataclass(frozen=True)
class QueryStep:
    """Single plan step: closed ``operation`` and JSON-safe ``params``."""

    order: int
    operation: OperationName
    params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        p = dict(self.params)
        _validate_safe_params(p)
        object.__setattr__(self, "params", _deep_sort_dict(p))

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "order": self.order,
            "params": _deep_sort_dict(dict(self.params)),
        }


_PARAM_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_PARAM_STR_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _validate_safe_params(params: dict[str, Any]) -> None:
    """Allow only bool, int, and short safe strings; keys are snake_case identifiers."""
    for k, v in params.items():
        if not isinstance(k, str) or not _PARAM_KEY_RE.match(k):
            raise ValueError(f"Unsafe or invalid param key: {k!r}")
        if isinstance(v, bool) or isinstance(v, int) and not isinstance(v, bool):
            continue
        if isinstance(v, str) and _PARAM_STR_RE.match(v):
            continue
        raise ValueError(f"Unsafe param value for {k!r}: {type(v).__name__}")


@dataclass(frozen=True)
class QueryPlan:
    """Ordered, deterministic query plan for Eratos ontology copilot backends."""

    intent_kind: IntentKind
    steps: tuple[QueryStep, ...]
    plan_version: str = "1"

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.steps, key=lambda s: s.order))
        for i, s in enumerate(ordered):
            if s.order != i:
                raise ValueError("QueryStep.order must be contiguous from 0")
        object.__setattr__(self, "steps", ordered)

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent_kind": self.intent_kind,
            "plan_version": self.plan_version,
            "steps": [s.to_dict() for s in self.steps],
        }


class OntologyQueryPlanner:
    """
    Classifies ``UserIntent`` and emits a fixed query pipeline per ``IntentKind``.
    Classification is deterministic; plans contain no free-form user text.
    """

    PLAN_VERSION: Final[str] = "1"

    def classify(self, intent: UserIntent) -> IntentKind:
        if intent.explicit_kind is not None:
            return intent.explicit_kind
        sigs = set(intent.signals)
        if sigs & _SIMULATION_SIGNALS:
            return "simulation"
        if sigs & _REPORTING_SIGNALS:
            return "reporting"
        if sigs & _OBJECT_LOOKUP_SIGNALS:
            return "object_lookup"
        if sigs & _SOURCE_LOOKUP_SIGNALS:
            return "source_lookup"
        return "reasoning"

    def plan(self, intent: UserIntent) -> QueryPlan:
        kind = self.classify(intent)
        builders: dict[IntentKind, tuple[OperationName, ...]] = {
            "reasoning": (
                "validate_context",
                "load_ontology_slice",
                "apply_rules",
                "materialize_conclusions",
            ),
            "simulation": (
                "validate_context",
                "load_baseline_state",
                "run_scenario_engine",
                "persist_simulation_artifacts",
            ),
            "reporting": (
                "validate_context",
                "aggregate_metrics",
                "build_report_spec",
                "emit_report",
            ),
            "object_lookup": (
                "validate_context",
                "resolve_territory_scope",
                "query_territorial_objects",
                "attach_context_facts",
            ),
            "source_lookup": (
                "validate_context",
                "resolve_source_catalog",
                "query_source_runs",
                "attach_lineage_refs",
            ),
        }
        ops = builders[kind]
        steps = tuple(
            QueryStep(order=i, operation=op, params={}) for i, op in enumerate(ops)
        )
        return QueryPlan(intent_kind=kind, steps=steps, plan_version=self.PLAN_VERSION)

    def dumps_plan(self, plan: QueryPlan) -> str:
        return dumps_deterministic(plan.to_dict())
