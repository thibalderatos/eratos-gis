"""Lineage / provenance graph — deterministic, stdlib-only."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

NodeType = Literal[
    "source_run",
    "context",
    "reasoning",
    "simulation",
    "report",
    "territorial_object",
]

EdgeType = Literal[
    "generated",
    "derived_from",
    "used_by",
    "materialized_as",
]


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


@dataclass(frozen=True)
class LineageNode:
    """Vertex in the provenance graph."""

    node_id: str
    node_type: NodeType
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadata": _deep_sort_dict(dict(self.metadata)),
            "node_id": self.node_id,
            "node_type": self.node_type,
        }


@dataclass(frozen=True)
class LineageEdge:
    """Directed edge source_id → target_id with provenance semantics."""

    source_id: str
    target_id: str
    edge_type: EdgeType
    metadata: dict[str, Any] = field(default_factory=dict)

    def dedup_key(self) -> tuple[str, str, str]:
        return (self.source_id, self.target_id, self.edge_type)

    def to_dict(self) -> dict[str, Any]:
        return {
            "edge_type": self.edge_type,
            "metadata": _deep_sort_dict(dict(self.metadata)),
            "source_id": self.source_id,
            "target_id": self.target_id,
        }


@dataclass
class ProvenanceGraph:
    """Mutable provenance DAG with stable ordering and edge deduplication."""

    _nodes: dict[str, LineageNode] = field(default_factory=dict)
    _edges: dict[tuple[str, str, str], LineageEdge] = field(default_factory=dict)

    def add_node(self, node: LineageNode) -> None:
        self._nodes[node.node_id] = node

    def add_edge(self, edge: LineageEdge) -> bool:
        """
        Insert edge; identical (source, target, edge_type) is deduplicated.
        Returns True if a new edge was stored.
        """
        key = edge.dedup_key()
        if key in self._edges:
            return False
        self._edges[key] = edge
        return True

    def get_node(self, node_id: str) -> LineageNode | None:
        return self._nodes.get(node_id)

    def nodes_sorted(self) -> list[LineageNode]:
        return [self._nodes[i] for i in sorted(self._nodes.keys())]

    def edges_sorted(self) -> list[LineageEdge]:
        return [
            self._edges[k]
            for k in sorted(self._edges.keys(), key=lambda t: (t[0], t[1], t[2]))
        ]

    def incoming(self, target_id: str) -> list[LineageEdge]:
        inc = [e for e in self._edges.values() if e.target_id == target_id]
        inc.sort(key=lambda e: (e.edge_type, e.source_id, e.target_id))
        return inc

    def edges_from_to(self, source_id: str, target_id: str) -> list[LineageEdge]:
        out = [
            e
            for e in self._edges.values()
            if e.source_id == source_id and e.target_id == target_id
        ]
        out.sort(key=lambda e: (e.edge_type, e.source_id, e.target_id))
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "edges": [e.to_dict() for e in self.edges_sorted()],
            "nodes": [n.to_dict() for n in self.nodes_sorted()],
        }


@dataclass
class ProvenanceTrace:
    """Ordered view from pipeline roots (e.g. source_run) toward a target node."""

    target_id: str
    forward_node_ids: list[str]
    nodes: list[LineageNode]
    edges_on_path: list[LineageEdge]

    def to_dict(self) -> dict[str, Any]:
        return {
            "edges_on_path": [e.to_dict() for e in self.edges_on_path],
            "forward_node_ids": list(self.forward_node_ids),
            "nodes": [n.to_dict() for n in self.nodes],
            "target_id": self.target_id,
        }


class LineageEngine:
    """
    Build and query a provenance graph.

    Edge direction follows data flow: ancestor --edge_type--> descendant.
    Tracing from a target walks *incoming* edges backward, then emits a forward
    path [root … target] via postorder DFS (deterministic).
    """

    def __init__(self, graph: ProvenanceGraph | None = None) -> None:
        self._graph = graph if graph is not None else ProvenanceGraph()

    @property
    def graph(self) -> ProvenanceGraph:
        return self._graph

    def add_node(self, node: LineageNode) -> None:
        self._graph.add_node(node)

    def add_edge(self, edge: LineageEdge) -> bool:
        return self._graph.add_edge(edge)

    def trace_upstream(self, target_id: str) -> ProvenanceTrace:
        """
        From target, collect ancestors in deterministic postorder, then expose
        forward_node_ids from earliest pipeline stage to target.
        """
        if self._graph.get_node(target_id) is None:
            raise KeyError(f"Unknown node_id: {target_id!r}")

        visited: set[str] = set()
        post: list[str] = []

        def dfs(nid: str) -> None:
            if nid in visited:
                return
            visited.add(nid)
            for e in self._graph.incoming(nid):
                dfs(e.source_id)
            post.append(nid)

        dfs(target_id)
        forward_ids = post  # roots → target for a tree-shaped ancestry

        nodes_typed = [self._graph.get_node(i) for i in forward_ids]
        nodes_typed = [n for n in nodes_typed if n is not None]

        path_edges: list[LineageEdge] = []
        for i in range(len(forward_ids) - 1):
            a, b = forward_ids[i], forward_ids[i + 1]
            direct = self._graph.edges_from_to(a, b)
            if direct:
                path_edges.append(direct[0])

        return ProvenanceTrace(
            target_id=target_id,
            forward_node_ids=forward_ids,
            nodes=nodes_typed,
            edges_on_path=path_edges,
        )
