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

ProvKind = Literal["entity", "activity", "agent"]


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


def _quote_prov(value: Any) -> str:
    if value is None:
        return '"-"'
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def _prov_kind_for_node_type(node_type: NodeType) -> ProvKind:
    if node_type in {"reasoning", "simulation"}:
        return "activity"
    return "entity"


class ProvenanceCycleError(ValueError):
    """Raised when a provenance graph cannot be treated as a DAG."""

    def __init__(self, cycle_node_ids: list[str]):
        self.cycle_node_ids = cycle_node_ids
        super().__init__(
            f"Provenance graph contains a cycle: {' -> '.join(cycle_node_ids)}"
        )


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

    def outgoing(self, source_id: str) -> list[LineageEdge]:
        out = [e for e in self._edges.values() if e.source_id == source_id]
        out.sort(key=lambda e: (e.edge_type, e.source_id, e.target_id))
        return out

    def successors(self, source_id: str) -> list[str]:
        return [e.target_id for e in self.outgoing(source_id)]

    def would_create_cycle(self, edge: LineageEdge) -> bool:
        if edge.source_id == edge.target_id:
            return True
        return self._path_exists(edge.target_id, edge.source_id)

    def _path_exists(self, start_id: str, target_id: str) -> bool:
        if start_id == target_id:
            return True
        seen: set[str] = set()
        stack = [start_id]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            for nxt in self.successors(current):
                if nxt == target_id:
                    return True
                if nxt not in seen:
                    stack.append(nxt)
        return False

    def topological_node_ids(self) -> list[str]:
        indegree: dict[str, int] = {node_id: 0 for node_id in self._nodes}
        for edge in self._edges.values():
            if edge.target_id in indegree:
                indegree[edge.target_id] += 1

        ready = sorted(node_id for node_id, deg in indegree.items() if deg == 0)
        order: list[str] = []

        while ready:
            node_id = ready.pop(0)
            order.append(node_id)
            for succ in self.successors(node_id):
                indegree[succ] -= 1
                if indegree[succ] == 0:
                    ready.append(succ)
                    ready.sort()

        if len(order) != len(self._nodes):
            cyclic = sorted(node_id for node_id, deg in indegree.items() if deg > 0)
            raise ProvenanceCycleError(cyclic)
        return order

    def assert_acyclic(self) -> None:
        self.topological_node_ids()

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

    def validate_acyclic(self) -> list[str]:
        return self._graph.topological_node_ids()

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

    def to_prov_dm(self) -> dict[str, Any]:
        """
        Deterministic PROV-DM flavored export.

        This is a territorial specialization over the current node/edge model:
        - source_run, context, report, territorial_object => Entity
        - reasoning, simulation => Activity
        - agents are extracted from ``metadata.agent_id`` / ``metadata.agent_name``
        """
        entities: list[dict[str, Any]] = []
        activities: list[dict[str, Any]] = []
        agents: dict[str, dict[str, Any]] = {}
        relations: list[dict[str, Any]] = []

        for node in self._graph.nodes_sorted():
            kind = _prov_kind_for_node_type(node.node_type)
            payload = {
                "id": node.node_id,
                "node_type": node.node_type,
                "attributes": _deep_sort_dict(dict(node.metadata)),
            }
            if kind == "activity":
                activities.append(payload)
            else:
                entities.append(payload)

            agent_id = node.metadata.get("agent_id")
            agent_name = node.metadata.get("agent_name")
            if isinstance(agent_id, str) and agent_id:
                agents[agent_id] = {
                    "id": agent_id,
                    "label": str(agent_name or agent_id),
                }

        for edge in self._graph.edges_sorted():
            source = self._graph.get_node(edge.source_id)
            target = self._graph.get_node(edge.target_id)
            if source is None or target is None:
                continue

            s_kind = _prov_kind_for_node_type(source.node_type)
            t_kind = _prov_kind_for_node_type(target.node_type)
            metadata = _deep_sort_dict(dict(edge.metadata))

            if edge.edge_type == "used_by" and s_kind == "entity" and t_kind == "activity":
                relations.append(
                    {
                        "relation": "used",
                        "activity": target.node_id,
                        "entity": source.node_id,
                        "attributes": metadata,
                    }
                )
            elif edge.edge_type == "generated" and s_kind == "activity" and t_kind == "entity":
                relations.append(
                    {
                        "relation": "wasGeneratedBy",
                        "entity": target.node_id,
                        "activity": source.node_id,
                        "attributes": metadata,
                    }
                )
            else:
                relations.append(
                    {
                        "relation": "wasDerivedFrom",
                        "generatedEntity": target.node_id,
                        "usedEntity": source.node_id,
                        "attributes": {
                            **metadata,
                            "eratos_edge_type": edge.edge_type,
                        },
                    }
                )

            if isinstance(target.metadata.get("agent_id"), str) and target.metadata.get("agent_id"):
                relations.append(
                    {
                        "relation": "wasAttributedTo",
                        "entity": target.node_id,
                        "agent": str(target.metadata["agent_id"]),
                        "attributes": {},
                    }
                )

        return {
            "entities": entities,
            "activities": activities,
            "agents": [agents[k] for k in sorted(agents.keys())],
            "relations": relations,
        }

    def to_prov_n(self) -> str:
        prov = self.to_prov_dm()
        lines: list[str] = []

        for entity in prov["entities"]:
            attrs = [f'prov:type={_quote_prov(entity["node_type"])}']
            lines.append(f"entity({_quote_prov(entity['id'])},[{','.join(attrs)}])")

        for activity in prov["activities"]:
            lines.append(f"activity({_quote_prov(activity['id'])},-, -)")

        for agent in prov["agents"]:
            lines.append(f"agent({_quote_prov(agent['id'])},[prov:label={_quote_prov(agent['label'])}])")

        for rel in prov["relations"]:
            if rel["relation"] == "used":
                lines.append(
                    f"used({_quote_prov(rel['activity'])},{_quote_prov(rel['entity'])})"
                )
            elif rel["relation"] == "wasGeneratedBy":
                lines.append(
                    f"wasGeneratedBy({_quote_prov(rel['entity'])},{_quote_prov(rel['activity'])})"
                )
            elif rel["relation"] == "wasAttributedTo":
                lines.append(
                    f"wasAttributedTo({_quote_prov(rel['entity'])},{_quote_prov(rel['agent'])})"
                )
            else:
                lines.append(
                    f"wasDerivedFrom({_quote_prov(rel['generatedEntity'])},{_quote_prov(rel['usedEntity'])})"
                )

        return "\n".join(lines)
