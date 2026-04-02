"""Incremental Recompute Engine — decide which objects to rebuild after upstream changes.

Triggers covered (via DependencyRef.kind):
  source          — source data / ingestion revision
  rule            — regulatory rule revision
  jurisprudence   — case law revision
  dataset         — rematerialized analytical dataset

Plans are deterministic: candidates are deduplicated by object_id, sorted by
(priority ascending, then object_id lexicographic). Lower *priority* values are
more urgent (processed first).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable, Literal

DependencyKind = Literal["source", "rule", "jurisprudence", "dataset"]

_VALID_KINDS: frozenset[str] = frozenset(
    ("source", "rule", "jurisprudence", "dataset")
)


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
    c = _canonicalize(data)
    return json.dumps(c, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True, order=True)
class DependencyRef:
    """Stable reference to an upstream artifact an object depends on."""

    kind: DependencyKind
    ref_id: str

    def __post_init__(self) -> None:
        if self.kind not in _VALID_KINDS:
            raise ValueError(f"Invalid dependency kind: {self.kind!r}")
        if not self.ref_id or not isinstance(self.ref_id, str):
            raise ValueError("ref_id must be a non-empty string")

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "ref_id": self.ref_id}


@dataclass(frozen=True)
class RecomputeCandidate:
    """One territorial / pipeline object that should be recomputed."""

    object_id: str
    priority: int
    triggered_by: tuple[DependencyRef, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "object_id": self.object_id,
            "priority": self.priority,
            "triggered_by": [t.to_dict() for t in self.triggered_by],
        }


@dataclass(frozen=True)
class RecomputePlan:
    """Ordered, deduplicated list of recompute work."""

    candidates: tuple[RecomputeCandidate, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidates": [c.to_dict() for c in self.candidates],
        }


class IncrementalRecomputeEngine:
    """
    Index object → dependencies, then expand changed dependencies to impacted
    objects. Same object_id appears at most once per plan; ``triggered_by``
    lists all changed dependencies that hit that object (sorted).
    """

    def __init__(self) -> None:
        self._object_deps: dict[str, frozenset[DependencyRef]] = {}
        self._object_priority: dict[str, int] = {}

    def set_object(
        self,
        object_id: str,
        dependencies: Iterable[DependencyRef],
        *,
        priority: int = 100,
    ) -> None:
        if not object_id:
            raise ValueError("object_id must be non-empty")
        deps = frozenset(dependencies)
        self._object_deps[object_id] = deps
        self._object_priority[object_id] = priority

    def remove_object(self, object_id: str) -> None:
        self._object_deps.pop(object_id, None)
        self._object_priority.pop(object_id, None)

    def clear(self) -> None:
        self._object_deps.clear()
        self._object_priority.clear()

    def plan(self, changed_dependencies: Iterable[DependencyRef]) -> RecomputePlan:
        changed = frozenset(changed_dependencies)
        built: list[RecomputeCandidate] = []

        for object_id in sorted(self._object_deps.keys()):
            deps = self._object_deps[object_id]
            hit = deps & changed
            if not hit:
                continue
            triggered = tuple(sorted(hit))
            pri = self._object_priority.get(object_id, 100)
            built.append(
                RecomputeCandidate(
                    object_id=object_id,
                    priority=pri,
                    triggered_by=triggered,
                )
            )

        built.sort(key=lambda c: (c.priority, c.object_id))
        return RecomputePlan(candidates=tuple(built))
