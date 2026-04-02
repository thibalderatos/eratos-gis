"""Canonical territorial object store — persistent JSON, deterministic layout."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any, Mapping

# ── helpers: coercion from plain dicts ─────────────────────────────


def _deep_sort_dict(d: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in sorted(d.keys()):
        v = d[k]
        if isinstance(v, dict):
            out[str(k)] = _deep_sort_dict(v)
        elif isinstance(v, list):
            out[str(k)] = [_canonicalize_json(x) for x in v]
        else:
            out[str(k)] = v
    return out


def _canonicalize_json(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, dict):
        return _deep_sort_dict(obj)
    if isinstance(obj, list):
        return [_canonicalize_json(x) for x in obj]
    if is_dataclass(obj) and not isinstance(obj, type):
        return object_to_dict(obj)
    raise TypeError(f"JSON-incompatible type: {type(obj)!r}")


def object_to_dict(obj: Any) -> dict[str, Any]:
    """Serialize a brick10 model to a plain dict with sorted keys at every object level."""
    if not is_dataclass(obj):
        raise TypeError("object_to_dict expects a dataclass instance")
    raw = asdict(obj)
    return _canonicalize_json(raw)


def _slug_segment(s: str) -> str:
    if not s:
        return "_"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)


def dumps_deterministic(data: Any) -> str:
    """Stable JSON: sorted keys, compact separators, no trailing space."""
    canonical = _canonicalize_json(data)
    return json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


# ── state & object models ────────────────────────────────────────────


@dataclass
class RegulatoryState:
    """Computed regulatory view for a territorial object (extensible dict payloads)."""

    zone_code: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    active_rules: list[str] = field(default_factory=list)
    constraints: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, m: Mapping[str, Any] | None) -> RegulatoryState | None:
        if m is None:
            return None
        if isinstance(m, RegulatoryState):
            return m
        return cls(
            zone_code=str(m.get("zone_code", "")),
            labels={str(k): str(v) for k, v in dict(m.get("labels", {})).items()},
            active_rules=[str(x) for x in m.get("active_rules", [])],
            constraints=dict(m.get("constraints", {})),
        )


@dataclass
class PredictionState:
    """Predictive / graph-ML style scores (refs only; no heavy deps)."""

    model_id: str = ""
    scores: dict[str, float] = field(default_factory=dict)
    graph_ref: str = ""
    extras: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, m: Mapping[str, Any] | None) -> PredictionState | None:
        if m is None:
            return None
        if isinstance(m, PredictionState):
            return m
        scores_raw = dict(m.get("scores", {}))
        scores = {str(k): float(v) for k, v in scores_raw.items()}
        return cls(
            model_id=str(m.get("model_id", "")),
            scores=scores,
            graph_ref=str(m.get("graph_ref", "")),
            extras=dict(m.get("extras", {})),
        )


@dataclass
class SimulationState:
    """What-if / solver outcome snapshot."""

    scenario_id: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)
    outcomes: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, m: Mapping[str, Any] | None) -> SimulationState | None:
        if m is None:
            return None
        if isinstance(m, SimulationState):
            return m
        return cls(
            scenario_id=str(m.get("scenario_id", "")),
            parameters=dict(m.get("parameters", {})),
            outcomes=dict(m.get("outcomes", {})),
        )


@dataclass
class TerritorialObject:
    """
    Canonical computable territorial object.
    Hooks: geometry_refs, graph_refs, source_refs, lineage — filled later by upper layers.
    """

    object_id: str
    territory: str
    object_type: str
    context_facts: dict[str, Any] = field(default_factory=dict)
    regulatory: RegulatoryState | None = None
    prediction: PredictionState | None = None
    simulation: SimulationState | None = None
    temporal: dict[str, Any] = field(default_factory=dict)
    audit_trail: list[dict[str, Any]] = field(default_factory=list)
    geometry_refs: dict[str, Any] = field(default_factory=dict)
    graph_refs: dict[str, Any] = field(default_factory=dict)
    source_refs: dict[str, Any] = field(default_factory=dict)
    lineage: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return object_to_dict(self)


@dataclass
class ParcelObject(TerritorialObject):
    """Parcel-shaped territorial object with explicit identity fields."""

    parcel_id: str = ""
    canton_id: str = ""
    commune_id: str = ""
    egrid: str = ""

    def __post_init__(self) -> None:
        if not self.object_type:
            object.__setattr__(self, "object_type", "parcel")


def create_parcel_object(
    object_id: str,
    territory: str,
    *,
    parcel_id: str | None = None,
    canton_id: str = "",
    commune_id: str = "",
    egrid: str = "",
    context_facts: Mapping[str, Any] | None = None,
    regulatory: RegulatoryState | Mapping[str, Any] | None = None,
    prediction: PredictionState | Mapping[str, Any] | None = None,
    simulation: SimulationState | Mapping[str, Any] | None = None,
    temporal: Mapping[str, Any] | None = None,
    audit_trail: list[Mapping[str, Any]] | None = None,
    geometry_refs: Mapping[str, Any] | None = None,
    graph_refs: Mapping[str, Any] | None = None,
    source_refs: Mapping[str, Any] | None = None,
    lineage: Mapping[str, Any] | None = None,
) -> ParcelObject:
    """
    Build a canonical ParcelObject from simple scalars and dict-like inputs.
    Does not perform I/O.
    """
    pid = parcel_id if parcel_id is not None else object_id
    reg = RegulatoryState.from_mapping(regulatory)
    pred = PredictionState.from_mapping(prediction)
    sim = SimulationState.from_mapping(simulation)
    return ParcelObject(
        object_id=object_id,
        territory=territory,
        object_type="parcel",
        parcel_id=pid,
        canton_id=canton_id,
        commune_id=commune_id,
        egrid=egrid,
        context_facts=dict(context_facts or {}),
        regulatory=reg,
        prediction=pred,
        simulation=sim,
        temporal=dict(temporal or {}),
        audit_trail=[dict(e) for e in (audit_trail or [])],
        geometry_refs=dict(geometry_refs or {}),
        graph_refs=dict(graph_refs or {}),
        source_refs=dict(source_refs or {}),
        lineage=dict(lineage or {}),
    )


def _dict_to_parcel(data: dict[str, Any]) -> ParcelObject:
    reg = RegulatoryState.from_mapping(data.get("regulatory"))
    pred = PredictionState.from_mapping(data.get("prediction"))
    sim = SimulationState.from_mapping(data.get("simulation"))
    return ParcelObject(
        object_id=str(data["object_id"]),
        territory=str(data["territory"]),
        object_type=str(data.get("object_type", "parcel")),
        context_facts=dict(data.get("context_facts", {})),
        regulatory=reg,
        prediction=pred,
        simulation=sim,
        temporal=dict(data.get("temporal", {})),
        audit_trail=[dict(x) for x in data.get("audit_trail", [])],
        geometry_refs=dict(data.get("geometry_refs", {})),
        graph_refs=dict(data.get("graph_refs", {})),
        source_refs=dict(data.get("source_refs", {})),
        lineage=dict(data.get("lineage", {})),
        parcel_id=str(data.get("parcel_id", "")),
        canton_id=str(data.get("canton_id", "")),
        commune_id=str(data.get("commune_id", "")),
        egrid=str(data.get("egrid", "")),
    )


# ── store ────────────────────────────────────────────────────────────


INDEX_VERSION = 1
OBJECT_SCHEMA_VERSION = 1


class TerritorialObjectStore:
    """
    Persists territorial objects under:
      <store_dir>/objects/<territory_slug>/<object_id_slug>.json
      <store_dir>/index.json
    """

    def __init__(self, store_dir: str | Path) -> None:
        self._root = Path(store_dir)
        self._objects_root = self._root / "objects"
        self._index_path = self._root / "index.json"

    @property
    def root(self) -> Path:
        return self._root

    def _object_rel_path(self, territory: str, object_id: str) -> str:
        t = _slug_segment(territory)
        oid = _slug_segment(object_id)
        return f"objects/{t}/{oid}.json"

    def _read_index(self) -> dict[str, Any]:
        if not self._index_path.is_file():
            return {"index_version": INDEX_VERSION, "objects": {}}
        raw = json.loads(self._index_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {"index_version": INDEX_VERSION, "objects": {}}
        objs = raw.get("objects")
        if not isinstance(objs, dict):
            objs = {}
        return {"index_version": int(raw.get("index_version", INDEX_VERSION)), "objects": dict(objs)}

    def _write_index(self, idx: dict[str, Any]) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        payload = {
            "index_version": INDEX_VERSION,
            "objects": _deep_sort_dict(idx["objects"]),
        }
        self._index_path.write_text(dumps_deterministic(payload) + "\n", encoding="utf-8")

    def save(self, obj: TerritorialObject) -> Path:
        """Write JSON and update index. Returns absolute path written."""
        if not isinstance(obj, TerritorialObject):
            raise TypeError("save() expects a TerritorialObject or ParcelObject")
        body = obj.to_dict()
        body["_schema_version"] = OBJECT_SCHEMA_VERSION
        rel = self._object_rel_path(obj.territory, obj.object_id)
        abs_path = self._root / Path(rel)
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        text = dumps_deterministic(body) + "\n"
        abs_path.write_text(text, encoding="utf-8")

        idx = self._read_index()
        objects_map: dict[str, Any] = dict(idx["objects"])
        objects_map[obj.object_id] = {
            "territory": obj.territory,
            "path": rel,
        }
        idx["objects"] = objects_map
        self._write_index(idx)
        return abs_path

    def load(self, object_id: str) -> TerritorialObject | None:
        idx = self._read_index()
        meta = idx["objects"].get(object_id)
        if not meta:
            return None
        path = meta.get("path")
        if not path:
            return None
        abs_path = self._root / path
        if not abs_path.is_file():
            return None
        data = json.loads(abs_path.read_text(encoding="utf-8"))
        data.pop("_schema_version", None)
        # Only parcel type in v1 loader; generic TerritorialObject could be added later
        otype = str(data.get("object_type", "parcel"))
        if otype == "parcel":
            return _dict_to_parcel(data)
        return _dict_to_generic_territorial(data)

    def list_objects(self, *, territory: str | None = None) -> list[dict[str, Any]]:
        """Stable-sorted listing from index (optionally filter by territory)."""
        idx = self._read_index()
        rows: list[dict[str, Any]] = []
        for oid in sorted(idx["objects"].keys()):
            meta = idx["objects"][oid]
            terr = str(meta.get("territory", ""))
            if territory is not None and terr != territory:
                continue
            rows.append(
                {
                    "object_id": oid,
                    "territory": terr,
                    "path": str(meta.get("path", "")),
                }
            )
        return rows


def _dict_to_generic_territorial(data: dict[str, Any]) -> TerritorialObject:
    reg = RegulatoryState.from_mapping(data.get("regulatory"))
    pred = PredictionState.from_mapping(data.get("prediction"))
    sim = SimulationState.from_mapping(data.get("simulation"))
    return TerritorialObject(
        object_id=str(data["object_id"]),
        territory=str(data["territory"]),
        object_type=str(data["object_type"]),
        context_facts=dict(data.get("context_facts", {})),
        regulatory=reg,
        prediction=pred,
        simulation=sim,
        temporal=dict(data.get("temporal", {})),
        audit_trail=[dict(x) for x in data.get("audit_trail", [])],
        geometry_refs=dict(data.get("geometry_refs", {})),
        graph_refs=dict(data.get("graph_refs", {})),
        source_refs=dict(data.get("source_refs", {})),
        lineage=dict(data.get("lineage", {})),
    )
