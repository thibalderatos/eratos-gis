"""
ERATOS — Brique 18: Territorial Provenance Vocabulary (PROV Specialization)

Couche de vocabulaire territorial spécialisée, au-dessus de PROV-DM W3C.
Transforme la provenance Eratos en modèle institutionnel stable et interopérable.

Références:
  PROV-DM  — W3C Recommendation 2013-04-30
  PROV-JSON — https://www.w3.org/Submission/prov-json/
  Eratos brick11 — ProvenanceGraph / LineageEngine (bas niveau)

Architecture:
  ProvEntity               — entité PROV (chose avec aspects fixes)
  ProvActivity             — activité PROV (processus dans le temps)
  ProvAgent                — agent PROV (responsabilité)
  ProvRelation             — relation PROV typée
  TerritorialProvDocument  — document de provenance complet
  TerritorialProvMapper    — construit un document depuis une chaîne causale

Types territoriaux spécialisés (eratos: namespace):
  source_run               — run d'ingestion d'une source externe
  canonical_dataset        — dataset matérialisé et canonisé
  territorial_context      — contexte territorial (canton, parcelle, zone)
  reasoning_result         — résultat du moteur défeasible (brick3)
  simulation_result        — résultat d'optimisation ou de simulation (brick6)
  report                   — rapport investisseur final (brick8)
  territorial_object       — objet territorial (parcelle, bâtiment, zone)

Namespace:
  eratos: https://eratos.com/prov/v1#
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


# ════════════════════════════════════════════════════════════════
# NAMESPACE
# ════════════════════════════════════════════════════════════════

ERATOS_NS = "https://eratos.com/prov/v1#"
PROV_NS   = "http://www.w3.org/ns/prov#"


def _qname(local: str, ns: str = ERATOS_NS) -> str:
    """Retourne un identifiant qualifié sous forme de préfixe:local."""
    if ns == ERATOS_NS:
        return f"eratos:{local}"
    if ns == PROV_NS:
        return f"prov:{local}"
    return f"{ns}{local}"


# ════════════════════════════════════════════════════════════════
# TYPES TERRITORIAUX SPÉCIALISÉS
# ════════════════════════════════════════════════════════════════

class TerritorialEntityType(str, Enum):
    """Types d'entités territoriaux propres à Eratos (sous-types PROV Entity)."""
    SOURCE_RUN          = "source_run"
    CANONICAL_DATASET   = "canonical_dataset"
    TERRITORIAL_CONTEXT = "territorial_context"
    REASONING_RESULT    = "reasoning_result"
    SIMULATION_RESULT   = "simulation_result"
    REPORT              = "report"
    TERRITORIAL_OBJECT  = "territorial_object"


class TerritorialAgentType(str, Enum):
    """Types d'agents territoriaux."""
    SOFTWARE_AGENT   = "software_agent"    # brick, API, service
    ORGANIZATION     = "organization"      # commune, canton, entreprise
    PERSON           = "person"            # expert, validateur
    AUTONOMOUS_AGENT = "autonomous_agent"  # pipeline Eratos


class ProvRelationType(str, Enum):
    """Relations PROV-DM supportées (sous-ensemble minimal + derivation)."""
    WAS_GENERATED_BY    = "wasGeneratedBy"
    USED                = "used"
    WAS_DERIVED_FROM    = "wasDerivedFrom"
    WAS_ATTRIBUTED_TO   = "wasAttributedTo"
    WAS_ASSOCIATED_WITH = "wasAssociatedWith"
    WAS_INFORMED_BY     = "wasInformedBy"
    ACTED_ON_BEHALF_OF  = "actedOnBehalfOf"


# ════════════════════════════════════════════════════════════════
# HELPERS INTERNES
# ════════════════════════════════════════════════════════════════

def _deep_sort(d: Any) -> Any:
    """Sérialisation canonique récursive (déterministe)."""
    if isinstance(d, dict):
        return {k: _deep_sort(d[k]) for k in sorted(d.keys())}
    if isinstance(d, list):
        return [_deep_sort(x) for x in d]
    return d


def _quote(value: Any) -> str:
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


# ════════════════════════════════════════════════════════════════
# TYPES PROV FIRST-CLASS
# ════════════════════════════════════════════════════════════════

@dataclass
class ProvEntity:
    """
    Entité PROV-DM : chose ayant des aspects fixes dans le temps.
    Spécialisée par TerritorialEntityType pour Eratos.
    """
    id: str
    entity_type: TerritorialEntityType
    label: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    def qid(self) -> str:
        return _qname(self.id)

    def to_dict(self) -> dict[str, Any]:
        return _deep_sort({
            "id": self.id,
            "label": self.label,
            "prov_kind": "entity",
            "entity_type": self.entity_type.value,
            "attributes": dict(self.attributes),
        })

    def prov_json_entry(self) -> dict[str, Any]:
        """Entrée au format PROV-JSON W3C."""
        entry: dict[str, Any] = {
            "prov:type": {"$": f"eratos:{self.entity_type.value}", "type": "xsd:QName"},
        }
        if self.label:
            entry["prov:label"] = self.label
        for k, v in sorted(self.attributes.items()):
            entry[f"eratos:{k}"] = v
        return entry

    def text_line(self) -> str:
        return f"entity({_quote(self.id)}, [{_quote(self.entity_type.value)}])"


@dataclass
class ProvActivity:
    """
    Activité PROV-DM : quelque chose qui se produit dans le temps.
    Ex: une session d'inférence, un run d'ingestion, une optimisation.
    """
    id: str
    label: str = ""
    start_time: Optional[str] = None   # ISO 8601
    end_time: Optional[str] = None     # ISO 8601
    attributes: dict[str, Any] = field(default_factory=dict)

    def qid(self) -> str:
        return _qname(self.id)

    def to_dict(self) -> dict[str, Any]:
        return _deep_sort({
            "id": self.id,
            "label": self.label,
            "prov_kind": "activity",
            "start_time": self.start_time,
            "end_time": self.end_time,
            "attributes": dict(self.attributes),
        })

    def prov_json_entry(self) -> dict[str, Any]:
        entry: dict[str, Any] = {}
        if self.label:
            entry["prov:label"] = self.label
        if self.start_time:
            entry["prov:startTime"] = self.start_time
        if self.end_time:
            entry["prov:endTime"] = self.end_time
        for k, v in sorted(self.attributes.items()):
            entry[f"eratos:{k}"] = v
        return entry

    def text_line(self) -> str:
        st = _quote(self.start_time) if self.start_time else "-"
        et = _quote(self.end_time) if self.end_time else "-"
        return f"activity({_quote(self.id)}, {st}, {et})"


@dataclass
class ProvAgent:
    """
    Agent PROV-DM : entité portant la responsabilité d'une activité ou entité.
    """
    id: str
    agent_type: TerritorialAgentType
    label: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    def qid(self) -> str:
        return _qname(self.id)

    def to_dict(self) -> dict[str, Any]:
        return _deep_sort({
            "id": self.id,
            "label": self.label,
            "prov_kind": "agent",
            "agent_type": self.agent_type.value,
            "attributes": dict(self.attributes),
        })

    def prov_json_entry(self) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "prov:type": {"$": f"eratos:{self.agent_type.value}", "type": "xsd:QName"},
        }
        if self.label:
            entry["prov:label"] = self.label
        for k, v in sorted(self.attributes.items()):
            entry[f"eratos:{k}"] = v
        return entry

    def text_line(self) -> str:
        return f"agent({_quote(self.id)}, [prov:label={_quote(self.label or self.id)}])"


@dataclass(frozen=True)
class ProvRelation:
    """
    Relation PROV-DM entre deux éléments du document.

    Mapping PROV-DM selon relation_type:
      wasGeneratedBy   : entity_id ← activity_id
      used             : activity_id → entity_id
      wasDerivedFrom   : generated_id ← used_id
      wasAttributedTo  : entity_id ← agent_id
      wasAssociatedWith: activity_id ← agent_id
      wasInformedBy    : activity_id ← activity_id  (informed ← informant)
      actedOnBehalfOf  : delegate ← responsible
    """
    relation_type: ProvRelationType
    subject_id: str     # l'élément "à expliquer" (entity, activity, agent)
    object_id: str      # l'élément source de la relation
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def _sort_key(self) -> tuple[str, str, str]:
        return (self.relation_type.value, self.subject_id, self.object_id)

    def to_dict(self) -> dict[str, Any]:
        return _deep_sort({
            "relation_type": self.relation_type.value,
            "subject_id": self.subject_id,
            "object_id": self.object_id,
            "attributes": dict(self.attributes),
        })

    def prov_json_entry(self) -> dict[str, Any]:
        """Entrée PROV-JSON pour cette relation."""
        rt = self.relation_type
        entry: dict[str, Any] = {}

        if rt == ProvRelationType.WAS_GENERATED_BY:
            entry = {"prov:entity": _qname(self.subject_id),
                     "prov:activity": _qname(self.object_id)}
        elif rt == ProvRelationType.USED:
            entry = {"prov:activity": _qname(self.subject_id),
                     "prov:entity": _qname(self.object_id)}
        elif rt == ProvRelationType.WAS_DERIVED_FROM:
            entry = {"prov:generatedEntity": _qname(self.subject_id),
                     "prov:usedEntity": _qname(self.object_id)}
        elif rt == ProvRelationType.WAS_ATTRIBUTED_TO:
            entry = {"prov:entity": _qname(self.subject_id),
                     "prov:agent": _qname(self.object_id)}
        elif rt == ProvRelationType.WAS_ASSOCIATED_WITH:
            entry = {"prov:activity": _qname(self.subject_id),
                     "prov:agent": _qname(self.object_id)}
        elif rt == ProvRelationType.WAS_INFORMED_BY:
            entry = {"prov:informed": _qname(self.subject_id),
                     "prov:informant": _qname(self.object_id)}
        elif rt == ProvRelationType.ACTED_ON_BEHALF_OF:
            entry = {"prov:delegate": _qname(self.subject_id),
                     "prov:responsible": _qname(self.object_id)}

        for k, v in sorted(self.attributes.items()):
            entry[f"eratos:{k}"] = v
        return entry

    def text_line(self) -> str:
        rt = self.relation_type
        s, o = _quote(self.subject_id), _quote(self.object_id)
        if rt == ProvRelationType.WAS_GENERATED_BY:
            return f"wasGeneratedBy({s},{o})"
        if rt == ProvRelationType.USED:
            return f"used({s},{o})"
        if rt == ProvRelationType.WAS_DERIVED_FROM:
            return f"wasDerivedFrom({s},{o})"
        if rt == ProvRelationType.WAS_ATTRIBUTED_TO:
            return f"wasAttributedTo({s},{o})"
        if rt == ProvRelationType.WAS_ASSOCIATED_WITH:
            return f"wasAssociatedWith({s},{o})"
        if rt == ProvRelationType.WAS_INFORMED_BY:
            return f"wasInformedBy({s},{o})"
        if rt == ProvRelationType.ACTED_ON_BEHALF_OF:
            return f"actedOnBehalfOf({s},{o})"
        return f"{rt.value}({s},{o})"


# ════════════════════════════════════════════════════════════════
# DOCUMENT
# ════════════════════════════════════════════════════════════════

@dataclass
class TerritorialProvDocument:
    """
    Document de provenance territoriale Eratos.

    Contient les entités, activités, agents et relations PROV-DM,
    avec export déterministe en dict / PROV-JSON / texte.

    Le PROV-JSON généré suit la soumission W3C (2013) :
      { "prefix": {...}, "entity": {...}, "activity": {...},
        "agent": {...}, "wasGeneratedBy": [...], ... }
    """

    entities: list[ProvEntity] = field(default_factory=list)
    activities: list[ProvActivity] = field(default_factory=list)
    agents: list[ProvAgent] = field(default_factory=list)
    relations: list[ProvRelation] = field(default_factory=list)

    # ── Mutateurs ───────────────────────────────────────────────

    def add_entity(self, entity: ProvEntity) -> None:
        self.entities.append(entity)

    def add_activity(self, activity: ProvActivity) -> None:
        self.activities.append(activity)

    def add_agent(self, agent: ProvAgent) -> None:
        self.agents.append(agent)

    def add_relation(self, relation: ProvRelation) -> None:
        self.relations.append(relation)

    # ── Ordre stable ────────────────────────────────────────────

    def _sorted_entities(self) -> list[ProvEntity]:
        return sorted(self.entities, key=lambda e: e.id)

    def _sorted_activities(self) -> list[ProvActivity]:
        return sorted(self.activities, key=lambda a: a.id)

    def _sorted_agents(self) -> list[ProvAgent]:
        return sorted(self.agents, key=lambda a: a.id)

    def _sorted_relations(self) -> list[ProvRelation]:
        return sorted(self.relations, key=lambda r: r._sort_key)

    # ── Exports ─────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        """Sérialisation Eratos native — déterministe."""
        return _deep_sort({
            "entities": [e.to_dict() for e in self._sorted_entities()],
            "activities": [a.to_dict() for a in self._sorted_activities()],
            "agents": [a.to_dict() for a in self._sorted_agents()],
            "relations": [r.to_dict() for r in self._sorted_relations()],
        })

    def prov_json(self) -> dict[str, Any]:
        """
        Sérialisation PROV-JSON W3C (soumission 2013).
        Format: préfixes + sections par type de nœud + listes de relations.
        Déterministe — trié par id / clé.
        """
        doc: dict[str, Any] = {
            "prefix": {
                "eratos": ERATOS_NS,
                "prov":   PROV_NS,
                "xsd":    "http://www.w3.org/2001/XMLSchema#",
            },
        }

        # Entités
        if self.entities:
            doc["entity"] = {
                _qname(e.id): e.prov_json_entry()
                for e in self._sorted_entities()
            }

        # Activités
        if self.activities:
            doc["activity"] = {
                _qname(a.id): a.prov_json_entry()
                for a in self._sorted_activities()
            }

        # Agents
        if self.agents:
            doc["agent"] = {
                _qname(a.id): a.prov_json_entry()
                for a in self._sorted_agents()
            }

        # Relations groupées par type
        by_type: dict[str, list[dict[str, Any]]] = {}
        for rel in self._sorted_relations():
            key = rel.relation_type.value
            by_type.setdefault(key, []).append(rel.prov_json_entry())

        for key in sorted(by_type.keys()):
            doc[key] = by_type[key]

        return _deep_sort(doc)

    def prov_json_str(self) -> str:
        """PROV-JSON comme chaîne JSON déterministe."""
        return json.dumps(self.prov_json(), indent=2, ensure_ascii=False, sort_keys=True)

    def to_text(self) -> str:
        """
        Vue textuelle lisible inspirée PROV-N.
        Ordre : entités → activités → agents → relations.
        """
        lines: list[str] = [
            "document",
            f"  prefix eratos <{ERATOS_NS}>",
            "",
        ]
        for e in self._sorted_entities():
            lines.append(f"  {e.text_line()}")
        if self.entities:
            lines.append("")
        for a in self._sorted_activities():
            lines.append(f"  {a.text_line()}")
        if self.activities:
            lines.append("")
        for a in self._sorted_agents():
            lines.append(f"  {a.text_line()}")
        if self.agents:
            lines.append("")
        for r in self._sorted_relations():
            lines.append(f"  {r.text_line()}")
        lines.append("")
        lines.append("endDocument")
        return "\n".join(lines)


# ════════════════════════════════════════════════════════════════
# MAPPER — chaîne causale Eratos → TerritorialProvDocument
# ════════════════════════════════════════════════════════════════

@dataclass
class _ChainStep:
    """Étape interne d'une chaîne causale."""
    entity_id: str
    entity_type: TerritorialEntityType
    label: str
    attributes: dict[str, Any]


class TerritorialProvMapper:
    """
    Construit un TerritorialProvDocument depuis une chaîne causale Eratos.

    Chaîne typique :
      source_run → canonical_dataset → reasoning_result
                 → simulation_result → report → territorial_object

    Utilisation:
      mapper = TerritorialProvMapper(agent_id="eratos.pipeline", agent_label="Eratos v1")
      doc = mapper.map_chain([
          ("run:001",         "source_run",           "Ingestion SITG"),
          ("ds:parcelle-001", "canonical_dataset",    "Parcelle 1234 GE"),
          ("res:brick3-001",  "reasoning_result",     "LCI Art.59 inference"),
          ("rep:001",         "report",               "Rapport investisseur"),
      ])
    """

    def __init__(
        self,
        agent_id: str = "eratos:pipeline",
        agent_label: str = "Eratos Pipeline",
        agent_type: TerritorialAgentType = TerritorialAgentType.AUTONOMOUS_AGENT,
    ) -> None:
        self.agent_id = agent_id
        self.agent_label = agent_label
        self.agent_type = agent_type

    def map_chain(
        self,
        steps: list[tuple[str, str, str] | tuple[str, str, str, dict[str, Any]]],
        include_agent: bool = True,
    ) -> TerritorialProvDocument:
        """
        Mappe une séquence ordonnée d'étapes en document PROV.

        Chaque step est un tuple:
          (id, entity_type_str, label)
          ou
          (id, entity_type_str, label, {attributs})

        Les étapes consécutives sont reliées par wasDerivedFrom.
        Toutes les entités sont wasAttributedTo l'agent si include_agent=True.
        """
        doc = TerritorialProvDocument()

        # Agent global du pipeline
        agent: Optional[ProvAgent] = None
        if include_agent:
            agent = ProvAgent(
                id=self.agent_id,
                agent_type=self.agent_type,
                label=self.agent_label,
            )
            doc.add_agent(agent)

        parsed: list[_ChainStep] = []
        for step in steps:
            eid = step[0]
            etype_str = step[1]
            elabel = step[2]
            eattrs = step[3] if len(step) > 3 else {}  # type: ignore[misc]
            parsed.append(_ChainStep(
                entity_id=eid,
                entity_type=TerritorialEntityType(etype_str),
                label=elabel,
                attributes=dict(eattrs),
            ))

        # Créer les entités
        for s in parsed:
            doc.add_entity(ProvEntity(
                id=s.entity_id,
                entity_type=s.entity_type,
                label=s.label,
                attributes=s.attributes,
            ))

        # Relations de dérivation entre étapes consécutives
        for i in range(1, len(parsed)):
            prev, curr = parsed[i - 1], parsed[i]
            doc.add_relation(ProvRelation(
                relation_type=ProvRelationType.WAS_DERIVED_FROM,
                subject_id=curr.entity_id,
                object_id=prev.entity_id,
            ))

        # Attribution à l'agent
        if agent is not None:
            for s in parsed:
                doc.add_relation(ProvRelation(
                    relation_type=ProvRelationType.WAS_ATTRIBUTED_TO,
                    subject_id=s.entity_id,
                    object_id=agent.id,
                ))

        return doc

    def map_with_activity(
        self,
        input_entity_id: str,
        input_entity_type: str,
        input_label: str,
        activity_id: str,
        activity_label: str,
        output_entity_id: str,
        output_entity_type: str,
        output_label: str,
        input_attrs: dict[str, Any] | None = None,
        output_attrs: dict[str, Any] | None = None,
        activity_attrs: dict[str, Any] | None = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        include_agent: bool = True,
    ) -> TerritorialProvDocument:
        """
        Mappe un pattern simple input → activity → output.

        Génère:
          entity(input)  used(activity, input)
          activity       wasGeneratedBy(output, activity)
          entity(output) wasAttributedTo(output, agent) si include_agent
        """
        doc = TerritorialProvDocument()

        if include_agent:
            doc.add_agent(ProvAgent(
                id=self.agent_id,
                agent_type=self.agent_type,
                label=self.agent_label,
            ))

        doc.add_entity(ProvEntity(
            id=input_entity_id,
            entity_type=TerritorialEntityType(input_entity_type),
            label=input_label,
            attributes=dict(input_attrs or {}),
        ))
        doc.add_activity(ProvActivity(
            id=activity_id,
            label=activity_label,
            start_time=start_time,
            end_time=end_time,
            attributes=dict(activity_attrs or {}),
        ))
        doc.add_entity(ProvEntity(
            id=output_entity_id,
            entity_type=TerritorialEntityType(output_entity_type),
            label=output_label,
            attributes=dict(output_attrs or {}),
        ))

        doc.add_relation(ProvRelation(
            relation_type=ProvRelationType.USED,
            subject_id=activity_id,
            object_id=input_entity_id,
        ))
        doc.add_relation(ProvRelation(
            relation_type=ProvRelationType.WAS_GENERATED_BY,
            subject_id=output_entity_id,
            object_id=activity_id,
        ))

        if include_agent:
            doc.add_relation(ProvRelation(
                relation_type=ProvRelationType.WAS_ASSOCIATED_WITH,
                subject_id=activity_id,
                object_id=self.agent_id,
            ))

        return doc
