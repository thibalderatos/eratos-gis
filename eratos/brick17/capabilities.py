from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


INTENT_NAMES: tuple[str, ...] = (
    "parcel_lookup",
    "parcel_geometry",
    "zoning_lookup",
    "restriction_lookup",
    "legal_lookup",
    "risk_lookup",
)


def dumps_deterministic(payload: Mapping[str, Any]) -> str:
    """JSON canonique pour comparaisons stables (stdlib uniquement)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _canonical_service_url(endpoint: str) -> str:
    parsed = urlparse(endpoint.strip())
    scheme = (parsed.scheme or "http").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or ""
    query_pairs = sorted(parse_qsl(parsed.query, keep_blank_values=True))
    query = urlencode(query_pairs) if query_pairs else ""
    return urlunparse((scheme, netloc, path, "", query, ""))


def _norm_text(*parts: str) -> str:
    return " ".join(p.lower() for p in parts if p)


_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def _tokens(text: str) -> frozenset[str]:
    return frozenset(m.group(0).lower() for m in _TOKEN_RE.finditer(text))


@dataclass(frozen=True)
class TerritorialQueryIntent:
    """Intention métier pour le planificateur territorial."""

    name: str

    def __post_init__(self) -> None:
        if self.name not in INTENT_NAMES:
            raise ValueError(f"intent inconnu: {self.name!r}; attendu un de {INTENT_NAMES}")

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name}


@dataclass
class CapabilityLayer:
    """Couche / feature type issue des métadonnées moissonnées."""

    name: str
    title: str = ""
    description: str = ""
    geometry_type: str = ""
    fields: list[str] = field(default_factory=list)
    formats: list[str] = field(default_factory=list)
    territorial_roles: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "fields": list(self.fields),
            "formats": sorted(self.formats),
            "geometry_type": self.geometry_type,
            "name": self.name,
            "territorial_roles": sorted(self.territorial_roles),
            "title": self.title,
        }


@dataclass
class ServiceCapability:
    """Capacité canonique d'un service géo ou API après normalisation."""

    service_id: str
    service_type: str
    connector_kind: str
    endpoint: str
    request_url: str
    connector_name: str
    service_title: str = ""
    description: str = ""
    formats: list[str] = field(default_factory=list)
    layers: list[CapabilityLayer] = field(default_factory=list)
    territorial_roles: list[str] = field(default_factory=list)
    confidence: float = 0.0
    status: str = "ok"
    issue: str = ""

    def to_dict(self) -> dict[str, Any]:
        layers_sorted = sorted(self.layers, key=lambda layer: (layer.name, layer.title))
        return {
            "confidence": self.confidence,
            "connector_kind": self.connector_kind,
            "connector_name": self.connector_name,
            "description": self.description,
            "endpoint": self.endpoint,
            "formats": sorted(self.formats),
            "issue": self.issue,
            "layers": [layer.to_dict() for layer in layers_sorted],
            "request_url": self.request_url,
            "service_id": self.service_id,
            "service_title": self.service_title,
            "service_type": self.service_type,
            "status": self.status,
            "territorial_roles": sorted(self.territorial_roles),
        }


@dataclass
class PlannedCapabilityStep:
    order: int
    service_id: str
    endpoint: str
    connector_kind: str
    service_type: str
    relevance_score: float
    recommended_layers: list[str]
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "confidence": self.confidence,
            "connector_kind": self.connector_kind,
            "endpoint": self.endpoint,
            "order": self.order,
            "recommended_layers": list(self.recommended_layers),
            "relevance_score": self.relevance_score,
            "service_id": self.service_id,
            "service_type": self.service_type,
        }


@dataclass
class TerritorialCapabilityPlan:
    intent: str
    steps: list[PlannedCapabilityStep]

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent,
            "steps": [step.to_dict() for step in self.steps],
        }


_INTENT_KEYWORDS: dict[str, frozenset[str]] = {
    "parcel_lookup": frozenset(
        {"parcel", "parcelle", "cadastre", "cadastral", "egrid", "plot", "terrain", "liegenschaft"}
    ),
    "parcel_geometry": frozenset(
        {
            "parcel",
            "parcelle",
            "cadastre",
            "cadastral",
            "egrid",
            "plot",
            "geometry",
            "polygon",
            "esri",
            "shape",
        }
    ),
    "zoning_lookup": frozenset(
        {
            "zone",
            "zoning",
            "plu",
            "plan",
            "urban",
            "affectation",
            "destination",
            "landuse",
            "usage",
        }
    ),
    "restriction_lookup": frozenset(
        {
            "restriction",
            "servitude",
            "oereb",
            "protection",
            "site",
            "inventaire",
            "biotope",
            "patrimoine",
            "forest",
        }
    ),
    "legal_lookup": frozenset(
        {
            "legal",
            "loi",
            "lci",
            "ldtr",
            "lat",
            "ordonnance",
            "jurisprudence",
            "article",
            "texte",
            "reglement",
        }
    ),
    "risk_lookup": frozenset(
        {
            "risk",
            "risque",
            "hazard",
            "inondation",
            "flood",
            "avalanche",
            "ppr",
            "danger",
            "mouvement",
            "seismic",
        }
    ),
}

_KIND_WEIGHT: dict[str, dict[str, float]] = {
    "parcel_lookup": {"arcgis": 2.5, "wfs": 2.5, "wms": 1.0, "wmts": 0.8, "rest": 0.4},
    "parcel_geometry": {"arcgis": 3.5, "wfs": 3.5, "wms": 0.9, "wmts": 0.7, "rest": 0.3},
    "zoning_lookup": {"arcgis": 3.0, "wfs": 3.0, "wms": 1.4, "wmts": 1.2, "rest": 0.35},
    "restriction_lookup": {"arcgis": 2.8, "wfs": 2.8, "wms": 1.2, "wmts": 1.0, "rest": 0.35},
    "legal_lookup": {"rest": 3.0, "arcgis": 0.6, "wfs": 0.6, "wms": 0.4, "wmts": 0.4},
    "risk_lookup": {"arcgis": 2.6, "wfs": 2.6, "wms": 1.3, "wmts": 1.1, "rest": 0.5},
}


def _infer_layer_roles(layer: CapabilityLayer) -> list[str]:
    blob = _norm_text(layer.name, layer.title, layer.description)
    tokens = _tokens(blob)
    roles: set[str] = set()
    if tokens & _INTENT_KEYWORDS["parcel_lookup"]:
        roles.add("parcel")
    if tokens & _INTENT_KEYWORDS["zoning_lookup"]:
        roles.add("zoning")
    if tokens & _INTENT_KEYWORDS["restriction_lookup"]:
        roles.add("restriction")
    if tokens & _INTENT_KEYWORDS["legal_lookup"]:
        roles.add("legal")
    if tokens & _INTENT_KEYWORDS["risk_lookup"]:
        roles.add("risk")
    return sorted(roles)


def _infer_service_roles(cap: ServiceCapability) -> list[str]:
    blob = _norm_text(
        cap.connector_name,
        cap.service_title,
        cap.description,
        cap.service_type,
    )
    tokens = _tokens(blob)
    roles: set[str] = set()
    if tokens & _INTENT_KEYWORDS["parcel_lookup"]:
        roles.add("parcel")
    if tokens & _INTENT_KEYWORDS["zoning_lookup"]:
        roles.add("zoning")
    if tokens & _INTENT_KEYWORDS["restriction_lookup"]:
        roles.add("restriction")
    if tokens & _INTENT_KEYWORDS["legal_lookup"]:
        roles.add("legal")
    if tokens & _INTENT_KEYWORDS["risk_lookup"]:
        roles.add("risk")
    return sorted(roles)


def _layer_keyword_score(intent: str, layer: CapabilityLayer) -> float:
    keywords = _INTENT_KEYWORDS[intent]
    blob = _norm_text(layer.name, layer.title, layer.description, " ".join(layer.fields))
    tokens = _tokens(blob)
    hits = len(tokens & keywords)
    score = float(hits) * 1.4
    if intent == "parcel_geometry" and layer.geometry_type:
        score += 1.8
    return score


def _service_keyword_score(intent: str, cap: ServiceCapability) -> float:
    keywords = _INTENT_KEYWORDS[intent]
    blob = _norm_text(cap.connector_name, cap.service_title, cap.description, cap.service_type)
    return float(len(_tokens(blob) & keywords)) * 1.1


def score_capability_for_intent(cap: ServiceCapability, intent: str) -> tuple[float, list[str]]:
    """Score déterministe et couches recommandées (noms triés)."""
    kind = cap.connector_kind.lower()
    kind_bonus = _KIND_WEIGHT.get(intent, {}).get(kind, 0.0)
    status_factor = 1.0 if cap.status == "ok" else 0.35
    layer_scores: list[tuple[float, str]] = []
    for layer in cap.layers:
        ls = _layer_keyword_score(intent, layer)
        if ls > 0:
            layer_scores.append((ls, layer.name))
    layer_scores.sort(key=lambda item: (-item[0], item[1]))
    best_layers = [name for _, name in layer_scores]
    layer_total = sum(score for score, _ in layer_scores)
    svc_kw = _service_keyword_score(intent, cap)
    total = (kind_bonus + layer_total + svc_kw) * status_factor
    total = round(total, 6)
    return total, best_layers


class CapabilityRegistry:
    """Registre des capacités services, dédoublonné par endpoint canonique."""

    def __init__(self, services: dict[str, ServiceCapability]) -> None:
        self._by_id = dict(sorted(services.items()))

    @classmethod
    def from_service_metadata(cls, items: Iterable[Mapping[str, Any]]) -> CapabilityRegistry:
        merged: dict[str, ServiceCapability] = {}
        for raw in sorted(items, key=lambda m: (_canonical_service_url(str(m.get("endpoint", ""))), str(m.get("connector_name", "")))):
            cap = _metadata_to_capability(raw)
            key = cap.service_id
            if key not in merged:
                merged[key] = cap
            else:
                merged[key] = _merge_capabilities(merged[key], cap)
        return cls(merged)

    def all_capabilities(self) -> list[ServiceCapability]:
        return [self._by_id[k] for k in sorted(self._by_id)]

    def get(self, service_id: str) -> ServiceCapability | None:
        return self._by_id.get(service_id)

    def find_by_intent(self, intent: TerritorialQueryIntent | str) -> list[ServiceCapability]:
        name = intent.name if isinstance(intent, TerritorialQueryIntent) else intent
        if name not in INTENT_NAMES:
            raise ValueError(f"intent inconnu: {name!r}")
        scored: list[tuple[float, str, ServiceCapability]] = []
        for sid in sorted(self._by_id):
            cap = self._by_id[sid]
            score, _ = score_capability_for_intent(cap, name)
            scored.append((score, sid, cap))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [cap for _, _, cap in scored]

    def to_dict(self) -> dict[str, Any]:
        return {
            "services": [self._by_id[k].to_dict() for k in sorted(self._by_id)],
        }


class QueryCapabilityPlanner:
    """Sélectionne les services les plus pertinents pour une intention métier."""

    def __init__(self, registry: CapabilityRegistry) -> None:
        self._registry = registry

    def plan(self, intent: TerritorialQueryIntent | str) -> TerritorialCapabilityPlan:
        name = intent.name if isinstance(intent, TerritorialQueryIntent) else intent
        if name not in INTENT_NAMES:
            raise ValueError(f"intent inconnu: {name!r}")
        steps: list[PlannedCapabilityStep] = []
        order = 0
        for cap in self._registry.find_by_intent(TerritorialQueryIntent(name)):
            score, layers = score_capability_for_intent(cap, name)
            if score <= 0:
                continue
            layer_names = list(layers)
            if not layer_names and cap.layers:
                layer_names = sorted(layer.name for layer in cap.layers)
            steps.append(
                PlannedCapabilityStep(
                    order=order,
                    service_id=cap.service_id,
                    endpoint=cap.endpoint,
                    connector_kind=cap.connector_kind,
                    service_type=cap.service_type,
                    relevance_score=score,
                    recommended_layers=layer_names,
                    confidence=cap.confidence,
                )
            )
            order += 1
        steps.sort(key=lambda s: (-s.relevance_score, s.service_id))
        for i, step in enumerate(steps):
            step.order = i
        return TerritorialCapabilityPlan(intent=name, steps=steps)


def _confidence_from_metadata(meta: Mapping[str, Any]) -> float:
    status = str(meta.get("status", "ok"))
    kind = str(meta.get("connector_kind", "")).lower()
    layers = meta.get("layers") or []
    n_layers = len(layers) if isinstance(layers, list) else 0
    base = 0.52 + min(0.38, 0.018 * float(n_layers))
    if kind in {"wfs", "arcgis"}:
        base += 0.06
    if status != "ok":
        base *= 0.34
    return round(min(0.99, base), 4)


def _metadata_to_capability(meta: Mapping[str, Any]) -> ServiceCapability:
    endpoint = str(meta.get("endpoint", "")).strip()
    canonical = _canonical_service_url(endpoint)
    connector_kind = str(meta.get("connector_kind", "")).lower()
    service_id = f"{connector_kind}:{canonical}"
    formats = [str(f) for f in (meta.get("formats") or []) if f is not None]
    layers_out: list[CapabilityLayer] = []
    for layer_raw in meta.get("layers") or []:
        if not isinstance(layer_raw, Mapping):
            continue
        fields_raw = layer_raw.get("fields") or []
        fields = [str(f) for f in fields_raw if f is not None] if isinstance(fields_raw, list) else []
        layer = CapabilityLayer(
            name=str(layer_raw.get("name", "")),
            title=str(layer_raw.get("title", "")),
            description=str(layer_raw.get("description", "")),
            geometry_type=str(layer_raw.get("geometry_type", "")),
            fields=fields,
            formats=[str(f) for f in (layer_raw.get("formats") or []) if f is not None]
            if isinstance(layer_raw.get("formats"), list)
            else [],
        )
        layer.territorial_roles = _infer_layer_roles(layer)
        layers_out.append(layer)
    layers_out.sort(key=lambda layer: (layer.name, layer.title))
    cap = ServiceCapability(
        service_id=service_id,
        service_type=str(meta.get("service_type", meta.get("connector_kind", ""))),
        connector_kind=connector_kind,
        endpoint=endpoint,
        request_url=str(meta.get("request_url", endpoint)),
        connector_name=str(meta.get("connector_name", "")),
        service_title=str(meta.get("service_title", "")),
        description=str(meta.get("description", "")),
        formats=formats,
        layers=layers_out,
        confidence=_confidence_from_metadata(meta),
        status=str(meta.get("status", "ok")),
        issue=str(meta.get("issue", "")),
    )
    cap.territorial_roles = sorted(set(_infer_service_roles(cap)) | {role for layer in cap.layers for role in layer.territorial_roles})
    return cap


def _merge_capabilities(left: ServiceCapability, right: ServiceCapability) -> ServiceCapability:
    formats = sorted(set(left.formats) | set(right.formats))
    layer_index: dict[tuple[str, str], CapabilityLayer] = {}
    for layer in left.layers + right.layers:
        key = (layer.name, layer.title)
        if key not in layer_index:
            layer_index[key] = layer
        else:
            prev = layer_index[key]
            merged_fields = sorted(set(prev.fields) | set(layer.fields))
            merged_formats = sorted(set(prev.formats) | set(layer.formats))
            layer_index[key] = CapabilityLayer(
                name=prev.name,
                title=prev.title or layer.title,
                description=prev.description or layer.description,
                geometry_type=prev.geometry_type or layer.geometry_type,
                fields=merged_fields,
                formats=merged_formats,
                territorial_roles=sorted(set(prev.territorial_roles) | set(layer.territorial_roles)),
            )
    merged_layers = sorted(layer_index.values(), key=lambda layer: (layer.name, layer.title))
    for layer in merged_layers:
        if not layer.territorial_roles:
            layer.territorial_roles = _infer_layer_roles(layer)
    connector_name = "|".join(sorted({left.connector_name, right.connector_name}))
    confidence = round(max(left.confidence, right.confidence), 4)
    description = left.description if len(left.description) >= len(right.description) else right.description
    service_title = left.service_title if len(left.service_title) >= len(right.service_title) else right.service_title
    merged = ServiceCapability(
        service_id=left.service_id,
        service_type="|".join(sorted({left.service_type, right.service_type})),
        connector_kind="|".join(sorted({left.connector_kind, right.connector_kind})),
        endpoint=left.endpoint,
        request_url=left.request_url,
        connector_name=connector_name,
        service_title=service_title,
        description=description,
        formats=formats,
        layers=merged_layers,
        confidence=confidence,
        status="ok" if left.status == "ok" and right.status == "ok" else "merged_partial",
        issue="|".join(s for s in (left.issue, right.issue) if s),
    )
    merged.territorial_roles = sorted(
        set(_infer_service_roles(merged)) | {role for layer in merged.layers for role in layer.territorial_roles}
    )
    return merged
