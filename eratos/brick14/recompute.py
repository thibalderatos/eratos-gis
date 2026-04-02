"""Incremental Recompute Engine — decide which objects to rebuild after upstream changes.

Triggers covered (via DependencyRef.kind):
  source          — source data / ingestion revision
  rule            — regulatory rule revision
  jurisprudence   — case law revision
  dataset         — rematerialized analytical dataset
  object          — upstream territorial object revision

Plans are deterministic: candidates are deduplicated by object_id, sorted by
(topological dependency order first, then priority ascending, then object_id
lexicographic). Lower *priority* values are more urgent (processed first) when
there is no dependency relation between candidates.
"""

from __future__ import annotations

import heapq
import json
from collections import deque
from dataclasses import dataclass
from typing import Any, Iterable, Literal

DependencyKind = Literal["source", "rule", "jurisprudence", "dataset", "object"]

_VALID_KINDS: frozenset[str] = frozenset(
    ("source", "rule", "jurisprudence", "dataset", "object")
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


class RecomputeCycleError(ValueError):
    """Raised when the inter-object dependency graph contains a cycle."""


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

    def _known_object_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._object_deps.keys()))

    def _object_graph(self) -> dict[str, frozenset[str]]:
        known = set(self._object_deps.keys())
        graph: dict[str, frozenset[str]] = {}
        for object_id in sorted(known):
            deps = self._object_deps.get(object_id, frozenset())
            graph[object_id] = frozenset(
                sorted(
                    dep.ref_id
                    for dep in deps
                    if dep.kind == "object" and dep.ref_id in known
                )
            )
        return graph

    def _dependency_graph(self) -> dict[str, frozenset[str]]:
        """Return prereq -> dependent edges for the registered object graph."""

        graph = self._object_graph()
        reverse: dict[str, set[str]] = {object_id: set() for object_id in graph}
        for src, targets in graph.items():
            for dst in targets:
                reverse.setdefault(dst, set()).add(src)
        return {k: frozenset(sorted(v)) for k, v in reverse.items()}

    def _format_cycle(self, parent: dict[str, str], start: str, end: str) -> str:
        path = [end]
        cur = start
        while True:
            path.append(cur)
            if cur == end:
                break
            cur = parent[cur]
        path.reverse()
        return " -> ".join(path)

    def validate_acyclic(self) -> None:
        """Raise if the registered object dependency graph contains a cycle."""

        graph = self._object_graph()
        color: dict[str, int] = {node: 0 for node in graph}  # 0=white,1=gray,2=black
        parent: dict[str, str] = {}

        def dfs(node: str) -> None:
            color[node] = 1
            for nxt in graph.get(node, frozenset()):
                if color.get(nxt, 0) == 0:
                    parent[nxt] = node
                    dfs(nxt)
                elif color[nxt] == 1:
                    raise RecomputeCycleError(
                        f"Cycle detected in object dependency graph: "
                        f"{self._format_cycle(parent, node, nxt)}"
                    )
            color[node] = 2

        for node in sorted(graph):
            if color[node] == 0:
                dfs(node)

    def topological_object_order(self) -> tuple[str, ...]:
        """Return a deterministic topological order for all registered objects."""

        self.validate_acyclic()
        graph = self._dependency_graph()
        indegree: dict[str, int] = {node: 0 for node in graph}
        for src, targets in graph.items():
            for dst in targets:
                indegree[dst] += 1

        heap: list[tuple[int, str]] = []
        for node in sorted(graph):
            if indegree[node] == 0:
                heapq.heappush(heap, (self._object_priority.get(node, 100), node))

        order: list[str] = []
        while heap:
            priority, node = heapq.heappop(heap)
            _ = priority
            order.append(node)
            for dst in sorted(graph.get(node, frozenset())):
                indegree[dst] -= 1
                if indegree[dst] == 0:
                    heapq.heappush(heap, (self._object_priority.get(dst, 100), dst))

        if len(order) != len(graph):
            raise RecomputeCycleError("Cycle detected in object dependency graph")
        return tuple(order)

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
        self.validate_acyclic()
        changed = frozenset(changed_dependencies)
        graph = self._dependency_graph()

        direct_hits: set[str] = set()
        for object_id, deps in self._object_deps.items():
            if deps & changed:
                direct_hits.add(object_id)

        impacted: set[str] = set(direct_hits)
        queue: deque[str] = deque(sorted(direct_hits))
        while queue:
            node = queue.popleft()
            for downstream in graph.get(node, frozenset()):
                if downstream not in impacted:
                    impacted.add(downstream)
                    queue.append(downstream)

        if not impacted:
            return RecomputePlan(candidates=())

        indegree: dict[str, int] = {node: 0 for node in impacted}
        induced_successors: dict[str, frozenset[str]] = {}
        for node in sorted(impacted):
            succ = frozenset(sorted(dst for dst in graph.get(node, frozenset()) if dst in impacted))
            induced_successors[node] = succ
            for dst in succ:
                indegree[dst] += 1

        heap: list[tuple[int, str]] = []
        for node in sorted(impacted):
            if indegree[node] == 0:
                heapq.heappush(heap, (self._object_priority.get(node, 100), node))

        topo_order: list[str] = []
        while heap:
            priority, node = heapq.heappop(heap)
            _ = priority
            topo_order.append(node)
            for dst in induced_successors.get(node, frozenset()):
                indegree[dst] -= 1
                if indegree[dst] == 0:
                    heapq.heappush(heap, (self._object_priority.get(dst, 100), dst))

        if len(topo_order) != len(impacted):
            raise RecomputeCycleError(
                "Cycle detected in impacted object dependency subgraph"
            )

        direct_hits_by_object: dict[str, frozenset[DependencyRef]] = {
            object_id: frozenset(self._object_deps[object_id] & changed)
            for object_id in impacted
        }
        object_parents: dict[str, frozenset[str]] = {
            node: frozenset(
                sorted(
                    dep.ref_id
                    for dep in self._object_deps.get(node, frozenset())
                    if dep.kind == "object" and dep.ref_id in impacted
                )
            )
            for node in impacted
        }

        built: list[RecomputeCandidate] = []
        for object_id in topo_order:
            triggered: set[DependencyRef] = set(direct_hits_by_object.get(object_id, frozenset()))
            triggered.update(
                DependencyRef("object", parent_id)
                for parent_id in object_parents.get(object_id, frozenset())
            )
            built.append(
                RecomputeCandidate(
                    object_id=object_id,
                    priority=self._object_priority.get(object_id, 100),
                    triggered_by=tuple(sorted(triggered)),
                )
            )

        return RecomputePlan(candidates=tuple(built))
