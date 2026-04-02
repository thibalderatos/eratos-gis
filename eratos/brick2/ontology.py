"""
ERATOS — Brique 2: Ontology Learning Engine
Induction automatique de concepts et relations inter-cantonaux

Problème fondamental:
  PLQ (Genève) et PPA (Vaud) sont fonctionnellement identiques
  mais nominalement différents. Un ingénieur ne peut pas coder
  manuellement toutes ces équivalences pour 26 cantons.

  Le système doit INDUIRE ces équivalences depuis les données:
    - Co-occurrence dans les permis
    - Similarité des propriétés fonctionnelles
    - Patterns dans les relations "prime sur"

Architecture:
  ConceptNode       — nœud ontologique avec propriétés fonctionnelles
  OntologyGraph     — graphe RDF-like (NetworkX) de concepts et relations
  SimilarityEngine  — calcule la similarité fonctionnelle entre concepts
  EquivalenceInducer— propose des équivalences inter-cantonales
  OntologyLearner   — pipeline complet d'induction

Référence académique:
  Maedche & Staab (2001) — Ontology Learning for the Semantic Web
  Noy & McGuinness (2001) — Ontology Development 101
  Buitelaar et al. (2005) — Ontology Learning from Text

Fichier: eratos/brick2/ontology.py
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Any
from enum import Enum
import json
import networkx as nx
from itertools import combinations
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, XSD

from eratos.brick0 import SwissSourceCatalog

# ════════════════════════════════════════════════════════════════
# TYPES FONDAMENTAUX
# ════════════════════════════════════════════════════════════════

class RelationType(Enum):
    IS_A           = "is_a"            # hiérarchie
    EQUIVALENT_TO  = "equivalent_to"   # équivalence sémantique
    OVERRIDES      = "overrides"       # priorité légale
    APPLIES_TO     = "applies_to"      # applicabilité territoriale
    DEFINES        = "defines"         # définit une valeur
    PART_OF        = "part_of"         # composition
    TRIGGERS       = "triggers"        # causalité
    CONFLICTS_WITH = "conflicts_with"  # conflit légal

class ConceptType(Enum):
    PLAN           = "plan"            # document de planification
    ZONE           = "zone"            # zone d'affectation
    RULE           = "rule"            # règle légale
    METRIC         = "metric"          # indice numérique
    ACTOR          = "actor"           # acteur institutionnel
    PARCEL         = "parcel"          # parcelle
    BUILDING       = "building"        # bâtiment
    DATASET        = "dataset"         # dataset / service / connector

@dataclass
class FunctionalProperty:
    """
    Propriété fonctionnelle d'un concept.
    C'est sur ces propriétés que l'induction d'équivalence opère.
    Deux concepts avec les mêmes propriétés fonctionnelles
    sont candidats à l'équivalence.
    """
    name: str
    value: Any
    weight: float = 1.0   # importance dans le calcul de similarité

@dataclass
class ConceptNode:
    """Nœud ontologique."""
    id: str
    label: str
    concept_type: ConceptType
    canton: str                          # "GE", "VD", "BE", "*" (fédéral)
    source: str                          # source légale ou dataset
    functional_properties: list[FunctionalProperty] = field(default_factory=list)
    confidence: float = 1.0
    metadata: dict = field(default_factory=dict)

    def property_vector(self) -> dict[str, Any]:
        """Vecteur de propriétés pour calcul de similarité."""
        return {p.name: p.value for p in self.functional_properties}

@dataclass
class OntologyRelation:
    """Relation entre deux concepts."""
    source_id: str
    target_id: str
    relation_type: RelationType
    confidence: float
    evidence: list[str] = field(default_factory=list)  # sources d'évidence
    canton_scope: str = "*"             # "*" = toutes juridictions

@dataclass
class EquivalenceProposal:
    """
    Proposition d'équivalence entre deux concepts.
    Produit par EquivalenceInducer, validé par humain (Human-in-the-Loop).
    """
    concept_a_id: str
    concept_b_id: str
    similarity_score: float
    shared_properties: list[str]
    divergent_properties: list[str]
    evidence: list[str]
    status: str = "proposed"           # "proposed" | "validated" | "rejected"
    validator_notes: str = ""

    def to_dict(self) -> dict:
        return {
            "concept_a": self.concept_a_id,
            "concept_b": self.concept_b_id,
            "similarity_score": round(self.similarity_score, 3),
            "shared_properties": self.shared_properties,
            "divergent_properties": self.divergent_properties,
            "evidence": self.evidence,
            "status": self.status,
        }


# ════════════════════════════════════════════════════════════════
# ONTOLOGY GRAPH
# ════════════════════════════════════════════════════════════════

class OntologyGraph:
    """
    Graphe ontologique central.
    Stocke concepts (nœuds) et relations (arcs).
    Sérialisable en JSON-LD / RDF.
    """

    def __init__(self):
        self._graph = nx.MultiDiGraph()
        self._concepts: dict[str, ConceptNode] = {}
        self._relations: list[OntologyRelation] = []

    def add_concept(self, concept: ConceptNode):
        self._concepts[concept.id] = concept
        self._graph.add_node(
            concept.id,
            label=concept.label,
            type=concept.concept_type.value,
            canton=concept.canton,
            confidence=concept.confidence,
        )

    def add_relation(self, relation: OntologyRelation):
        self._relations.append(relation)
        self._graph.add_edge(
            relation.source_id,
            relation.target_id,
            relation=relation.relation_type.value,
            confidence=relation.confidence,
            evidence=relation.evidence,
        )

    def get_concept(self, concept_id: str) -> Optional[ConceptNode]:
        return self._concepts.get(concept_id)

    def get_relations(self, concept_id: str,
                      relation_type: Optional[RelationType] = None) -> list[OntologyRelation]:
        return [
            r for r in self._relations
            if (r.source_id == concept_id or r.target_id == concept_id)
            and (relation_type is None or r.relation_type == relation_type)
        ]

    def concepts_by_type(self, concept_type: ConceptType) -> list[ConceptNode]:
        return [c for c in self._concepts.values()
                if c.concept_type == concept_type]

    def to_json_ld(self) -> dict:
        """Sérialisation JSON-LD standard."""
        return {
            "@context": "https://eratos.com/ontology/v1/",
            "@type": "OntologyGraph",
            "concepts": [
                {
                    "@id": f"eratos:{c.id}",
                    "@type": c.concept_type.value,
                    "label": c.label,
                    "canton": c.canton,
                    "source": c.source,
                    "confidence": c.confidence,
                    "properties": {p.name: p.value
                                   for p in c.functional_properties},
                }
                for c in self._concepts.values()
            ],
            "relations": [
                {
                    "source": f"eratos:{r.source_id}",
                    "relation": r.relation_type.value,
                    "target": f"eratos:{r.target_id}",
                    "confidence": r.confidence,
                    "evidence": r.evidence,
                }
                for r in self._relations
            ],
        }

    def merge(self, other: "OntologyGraph"):
        """Fusionne un autre graphe dans le graphe courant."""
        for concept in other._concepts.values():
            if concept.id not in self._concepts:
                self.add_concept(concept)
        for relation in other._relations:
            duplicate = any(
                relation.source_id == existing.source_id
                and relation.target_id == existing.target_id
                and relation.relation_type == existing.relation_type
                for existing in self._relations
            )
            if not duplicate:
                self.add_relation(relation)


# ════════════════════════════════════════════════════════════════
# SIMILARITY ENGINE
# ════════════════════════════════════════════════════════════════

class SimilarityEngine:
    """
    Calcule la similarité fonctionnelle entre deux ConceptNodes.

    Méthode: weighted Jaccard sur les propriétés fonctionnelles.
    Propriétés identiques → score élevé.
    Propriétés présentes des deux côtés mais différentes → pénalité.
    Propriétés absentes d'un côté → contribution partielle.

    Extension future: word embeddings sur les labels (CamemBERT).
    """

    def compute(self, a: ConceptNode, b: ConceptNode) -> tuple[float, list[str], list[str]]:
        """
        Retourne (score, shared_properties, divergent_properties).
        Score ∈ [0, 1].
        """
        props_a = a.property_vector()
        props_b = b.property_vector()

        all_keys = set(props_a.keys()) | set(props_b.keys())
        if not all_keys:
            return 0.0, [], []

        shared = []
        divergent = []
        score_sum = 0.0
        weight_sum = 0.0

        # Poids par propriété
        prop_weights = {
            "binds_on_approval": 2.0,    # propriété critique: force contraignante
            "overrides_zone": 2.0,
            "defines_metrics": 1.5,
            "approval_authority": 1.5,
            "spatial_scope": 1.0,
            "document_type": 1.0,
        }

        for key in all_keys:
            w = prop_weights.get(key, 1.0)
            weight_sum += w

            val_a = props_a.get(key)
            val_b = props_b.get(key)

            if val_a is None or val_b is None:
                # Propriété présente d'un seul côté → contribution partielle
                score_sum += w * 0.3
            elif val_a == val_b:
                shared.append(key)
                score_sum += w * 1.0
            else:
                divergent.append(key)
                # Pénalité partielle si valeurs différentes mais même type
                if type(val_a) == type(val_b):
                    score_sum += w * 0.2
                # Pénalité forte si types différents
                else:
                    score_sum += w * 0.0

        score = score_sum / weight_sum if weight_sum > 0 else 0.0
        return round(score, 4), shared, divergent


# ════════════════════════════════════════════════════════════════
# EQUIVALENCE INDUCER
# ════════════════════════════════════════════════════════════════

class EquivalenceInducer:
    """
    Induit des équivalences inter-cantonales entre concepts
    de même type et de cantons différents.

    Seuil par défaut: 0.75 → proposition soumise à validation humaine.
    Seuil haute confiance: 0.90 → intégration directe avec flag "auto".

    Human-in-the-Loop: toute proposition status="proposed" doit être
    validée par un expert juridique avant d'impacter le RuleBase.
    """

    THRESHOLD_PROPOSE = 0.75
    THRESHOLD_AUTO    = 0.90

    def __init__(self, similarity_engine: SimilarityEngine):
        self.sim = similarity_engine

    def induce(self, graph: OntologyGraph) -> list[EquivalenceProposal]:
        """
        Compare tous les concepts de même type mais de cantons différents.
        Retourne les propositions d'équivalence au-dessus du seuil.
        """
        proposals = []

        # Grouper par type de concept
        for concept_type in ConceptType:
            concepts = graph.concepts_by_type(concept_type)

            # Comparer toutes les paires inter-cantonales
            for a, b in combinations(concepts, 2):
                if a.canton == b.canton:
                    continue  # même canton → pas d'équivalence inter-cantonale
                if a.canton == "*" or b.canton == "*":
                    continue  # concept fédéral → pas d'équivalence à induire

                score, shared, divergent = self.sim.compute(a, b)

                if score >= self.THRESHOLD_PROPOSE:
                    status = "auto_validated" if score >= self.THRESHOLD_AUTO else "proposed"
                    proposals.append(EquivalenceProposal(
                        concept_a_id=a.id,
                        concept_b_id=b.id,
                        similarity_score=score,
                        shared_properties=shared,
                        divergent_properties=divergent,
                        evidence=[
                            f"Similarité fonctionnelle: {score:.3f}",
                            f"Propriétés communes: {', '.join(shared)}",
                            f"Type: {concept_type.value}",
                            f"Cantons: {a.canton} ↔ {b.canton}",
                        ],
                        status=status,
                    ))

        # Trier par score décroissant
        proposals.sort(key=lambda p: p.similarity_score, reverse=True)
        return proposals

    def integrate(self, proposals: list[EquivalenceProposal],
                  graph: OntologyGraph,
                  only_validated: bool = True) -> int:
        """
        Intègre les équivalences validées dans le graphe.
        Retourne le nombre de relations ajoutées.
        """
        count = 0
        for proposal in proposals:
            if only_validated and proposal.status not in ("validated", "auto_validated"):
                continue
            graph.add_relation(OntologyRelation(
                source_id=proposal.concept_a_id,
                target_id=proposal.concept_b_id,
                relation_type=RelationType.EQUIVALENT_TO,
                confidence=proposal.similarity_score,
                evidence=proposal.evidence,
            ))
            count += 1
        return count


class SourceOntologyBuilder:
    """
    Transforme le catalogue de sources Brick 0 en concepts ontologiques.

    Idée clé:
    - on ne se contente pas de lister des endpoints;
    - on les convertit en objets exécutables comparables entre cantons.
    """

    ROLE_TO_CONCEPT = {
        "parcel": ConceptType.PARCEL,
        "building": ConceptType.BUILDING,
        "zoning": ConceptType.ZONE,
        "legal_text": ConceptType.RULE,
        "jurisprudence": ConceptType.RULE,
        "permits": ConceptType.PLAN,
        "risk": ConceptType.RULE,
    }

    def build_from_catalog(
        self,
        catalog: SwissSourceCatalog,
        limit: int = 200,
        include_maps: bool = True,
        include_legal: bool = True,
    ) -> OntologyGraph:
        graph = OntologyGraph()
        connectors = []
        if include_maps:
            connectors.extend(catalog.map_connectors())
        if include_legal:
            connectors.extend(catalog.legal_connectors())

        seen_ids = set()
        for connector in connectors:
            if len(seen_ids) >= limit:
                break
            concept = self._connector_to_concept(connector)
            if concept.id in seen_ids:
                continue
            graph.add_concept(concept)
            seen_ids.add(concept.id)

        return graph

    def _connector_to_concept(self, connector) -> ConceptNode:
        canton = self._infer_canton(connector.level, connector.name, connector.endpoint)
        concept_type = self.ROLE_TO_CONCEPT.get(connector.compiler_role, ConceptType.DATASET)
        semantic_domain = connector.compiler_role
        access_family = self._infer_access_family(connector.connector_kind)
        functional_properties = [
            FunctionalProperty("semantic_domain", semantic_domain, 2.0),
            FunctionalProperty("connector_kind", connector.connector_kind, 1.0),
            FunctionalProperty("access_family", access_family, 1.5),
            FunctionalProperty("authority_level", connector.level or "", 1.0),
            FunctionalProperty("supports_live_execution", connector.connector_kind in {"arcgis", "wfs", "rest"}, 1.5),
            FunctionalProperty("is_legal_corpus", connector.connector_kind == "legal_corpus", 2.0),
            FunctionalProperty("is_vector_service", connector.connector_kind in {"arcgis", "wfs"}, 1.0),
            FunctionalProperty("is_federal_source", self._is_federal(connector.level, connector.name), 1.0),
        ]

        return ConceptNode(
            id=self._make_source_id(connector.name, canton, connector.connector_kind),
            label=connector.name,
            concept_type=concept_type,
            canton=canton,
            source=connector.endpoint,
            functional_properties=functional_properties,
            confidence=min(max(connector.priority / 100, 0.5), 0.99),
            metadata={
                "sheet_name": connector.sheet_name,
                "compiler_role": connector.compiler_role,
                "connector_kind": connector.connector_kind,
                "tags": connector.tags,
                "notes": connector.notes,
            },
        )

    @staticmethod
    def _infer_access_family(connector_kind: str) -> str:
        if connector_kind in {"arcgis", "wfs"}:
            return "vector"
        if connector_kind in {"wms", "wmts"}:
            return "raster"
        if connector_kind in {"stac", "tiles_3d"}:
            return "imagery_3d"
        if connector_kind == "legal_corpus":
            return "legal_text"
        return "api"

    @staticmethod
    def _is_federal(level: str, name: str) -> bool:
        text = f"{level} {name}".lower()
        return any(token in text for token in ("fédéral", "federal", "suisse", "swisstopo", "fedlex", "ofs"))

    @staticmethod
    def _infer_canton(level: str, name: str, endpoint: str) -> str:
        text = f"{level} {name} {endpoint}".lower()
        if any(token in text for token in ("genève", "geneve", " ge ", "sitg", "justice.ge.ch", "/ge/")):
            return "GE"
        if any(token in text for token in ("vaud", " vd ", "asit", "latc", "/vd/")):
            return "VD"
        if any(token in text for token in ("fédéral", "federal", "suisse", "swisstopo", "fedlex", "ofs")):
            return "*"
        return "*"

    @staticmethod
    def _make_source_id(name: str, canton: str, connector_kind: str) -> str:
        compact = "".join(char if char.isalnum() else "_" for char in name.upper())
        compact = "_".join(part for part in compact.split("_") if part)[:48]
        return f"{canton or 'X'}_{connector_kind.upper()}_{compact}"


# ════════════════════════════════════════════════════════════════
# SEED KNOWLEDGE — Concepts GE + VD (base manuelle Sprint 1)
# En production: remplacé par ingestion automatique SITG + Fedlex
# ════════════════════════════════════════════════════════════════

def build_seed_ontology() -> OntologyGraph:
    """
    Construit l'ontologie de départ avec les concepts connus
    de Genève et Vaud. C'est la base sur laquelle l'induction opère.
    """
    graph = OntologyGraph()

    # ── Concepts Genève ──────────────────────────────────────────

    # PLQ — Plan Localisé de Quartier (GE)
    graph.add_concept(ConceptNode(
        id="GE_PLQ",
        label="Plan Localisé de Quartier",
        concept_type=ConceptType.PLAN,
        canton="GE",
        source="LCI GE Art.13",
        functional_properties=[
            FunctionalProperty("binds_on_approval", True, 2.0),
            FunctionalProperty("overrides_zone", True, 2.0),
            FunctionalProperty("defines_metrics", True, 1.5),
            FunctionalProperty("approval_authority", "Conseil_Etat", 1.5),
            FunctionalProperty("spatial_scope", "sub_communal", 1.0),
            FunctionalProperty("document_type", "graphical_regulatory", 1.0),
            FunctionalProperty("triggers_dd", True, 1.0),
        ],
    ))

    # Zone 5 GE
    graph.add_concept(ConceptNode(
        id="GE_Zone5",
        label="Zone 5 — villa",
        concept_type=ConceptType.ZONE,
        canton="GE",
        source="LCI GE Art.19",
        functional_properties=[
            FunctionalProperty("residential", True),
            FunctionalProperty("max_units", "low_density"),
            FunctionalProperty("ius_range", (0.20, 0.30)),
            FunctionalProperty("h_max_m", 10.0),
        ],
    ))

    # IUS GE
    graph.add_concept(ConceptNode(
        id="GE_IUS",
        label="Indice d'Utilisation du Sol",
        concept_type=ConceptType.METRIC,
        canton="GE",
        source="LCI GE Art.59",
        functional_properties=[
            FunctionalProperty("metric_type", "floor_area_ratio"),
            FunctionalProperty("formula", "surface_plancher / surface_parcelle"),
            FunctionalProperty("scope", "gross"),
            FunctionalProperty("energy_bonus", True),
        ],
    ))

    # PDCom GE
    graph.add_concept(ConceptNode(
        id="GE_PDCom",
        label="Plan Directeur Communal",
        concept_type=ConceptType.PLAN,
        canton="GE",
        source="LAT Art.8a + LCI GE",
        functional_properties=[
            FunctionalProperty("binds_on_approval", True, 2.0),
            FunctionalProperty("overrides_zone", False, 2.0),
            FunctionalProperty("defines_metrics", False, 1.5),
            FunctionalProperty("approval_authority", "Conseil_Etat", 1.5),
            FunctionalProperty("spatial_scope", "communal", 1.0),
            FunctionalProperty("document_type", "strategic_planning", 1.0),
            FunctionalProperty("triggers_dd", False, 1.0),
        ],
    ))

    # ── Concepts Vaud ────────────────────────────────────────────

    # PPA — Plan Partiel d'Affectation (VD)
    graph.add_concept(ConceptNode(
        id="VD_PPA",
        label="Plan Partiel d'Affectation",
        concept_type=ConceptType.PLAN,
        canton="VD",
        source="LATC VD Art.71",
        functional_properties=[
            FunctionalProperty("binds_on_approval", True, 2.0),
            FunctionalProperty("overrides_zone", True, 2.0),
            FunctionalProperty("defines_metrics", True, 1.5),
            FunctionalProperty("approval_authority", "Conseil_Etat", 1.5),
            FunctionalProperty("spatial_scope", "sub_communal", 1.0),
            FunctionalProperty("document_type", "graphical_regulatory", 1.0),
            FunctionalProperty("triggers_dd", True, 1.0),
        ],
    ))

    # Zone villa VD
    graph.add_concept(ConceptNode(
        id="VD_ZoneVilla",
        label="Zone villa (faible densité)",
        concept_type=ConceptType.ZONE,
        canton="VD",
        source="LATC VD Art.59",
        functional_properties=[
            FunctionalProperty("residential", True),
            FunctionalProperty("max_units", "low_density"),
            FunctionalProperty("ius_range", (0.30, 0.40)),
            FunctionalProperty("h_max_m", 9.0),
        ],
    ))

    # IUS VD
    graph.add_concept(ConceptNode(
        id="VD_IUS",
        label="Indice d'Utilisation du Sol",
        concept_type=ConceptType.METRIC,
        canton="VD",
        source="LATC VD Art.79",
        functional_properties=[
            FunctionalProperty("metric_type", "floor_area_ratio"),
            FunctionalProperty("formula", "surface_plancher / surface_parcelle"),
            FunctionalProperty("scope", "gross"),
            FunctionalProperty("energy_bonus", True),
        ],
    ))

    # PDCom VD (Plan Directeur Communal)
    graph.add_concept(ConceptNode(
        id="VD_PDCom",
        label="Plan Directeur Communal",
        concept_type=ConceptType.PLAN,
        canton="VD",
        source="LAT Art.8a + LATC VD",
        functional_properties=[
            FunctionalProperty("binds_on_approval", True, 2.0),
            FunctionalProperty("overrides_zone", False, 2.0),
            FunctionalProperty("defines_metrics", False, 1.5),
            FunctionalProperty("approval_authority", "Conseil_Etat", 1.5),
            FunctionalProperty("spatial_scope", "communal", 1.0),
            FunctionalProperty("document_type", "strategic_planning", 1.0),
            FunctionalProperty("triggers_dd", False, 1.0),
        ],
    ))

    # ── Relations manuelles (vérités connues) ────────────────────

    # PLQ overrides Zone5
    graph.add_relation(OntologyRelation(
        source_id="GE_PLQ", target_id="GE_Zone5",
        relation_type=RelationType.OVERRIDES,
        confidence=1.0,
        evidence=["LCI GE Art.13 — lex specialis"],
    ))
    # PPA overrides ZoneVilla
    graph.add_relation(OntologyRelation(
        source_id="VD_PPA", target_id="VD_ZoneVilla",
        relation_type=RelationType.OVERRIDES,
        confidence=1.0,
        evidence=["LATC VD Art.71 — lex specialis"],
    ))
    # IUS GE est_a Metric
    graph.add_relation(OntologyRelation(
        source_id="GE_IUS", target_id="GE_Zone5",
        relation_type=RelationType.APPLIES_TO,
        confidence=1.0,
        evidence=["LCI GE Art.59"],
    ))

    return graph


# ════════════════════════════════════════════════════════════════
# ONTOLOGY LEARNER — Pipeline complet
# ════════════════════════════════════════════════════════════════

class OntologyLearner:
    """
    Pipeline d'apprentissage ontologique.

    Phase 1 (Sprint 1 — maintenant):
      Induction sur seed knowledge manuel → équivalences inter-cantonales

    Phase 2 (production):
      Ingestion automatique SITG GE (34 layers WFS)
      + ASIT-VD (~50 layers WFS)
      + Fedlex (textes légaux)
      → extraction automatique de ConceptNodes via Brique 1 (NLP)
      → induction sur graphe complet
    """

    def __init__(self):
        self.sim_engine    = SimilarityEngine()
        self.inducer       = EquivalenceInducer(self.sim_engine)

    def run(self, graph: OntologyGraph,
            auto_integrate: bool = False) -> dict:
        """
        Lance le pipeline complet.
        Retourne un rapport avec proposals + stats.
        """
        # 1. Induire les équivalences
        proposals = self.inducer.induce(graph)

        # 2. Intégrer les auto-validées si demandé
        integrated = 0
        if auto_integrate:
            integrated = self.inducer.integrate(proposals, graph)

        # 3. Rapport
        report = {
            "concepts_count": len(graph._concepts),
            "relations_count": len(graph._relations),
            "proposals": [p.to_dict() for p in proposals],
            "auto_validated": sum(1 for p in proposals
                                  if p.status == "auto_validated"),
            "pending_human_review": sum(1 for p in proposals
                                        if p.status == "proposed"),
            "integrated_relations": integrated,
        }
        return report, proposals

    def validate_proposal(self, proposal: EquivalenceProposal,
                           graph: OntologyGraph,
                           accept: bool, notes: str = "") -> OntologyRelation | None:
        """
        Human-in-the-Loop: valider ou rejeter une proposition.
        Si acceptée, intègre la relation EQUIVALENT_TO dans le graphe.
        """
        proposal.status = "validated" if accept else "rejected"
        proposal.validator_notes = notes
        if accept:
            rel = OntologyRelation(
                source_id=proposal.concept_a_id,
                target_id=proposal.concept_b_id,
                relation_type=RelationType.EQUIVALENT_TO,
                confidence=proposal.similarity_score,
                evidence=proposal.evidence + [f"Validé: {notes}"],
            )
            graph.add_relation(rel)
            return rel
        return None


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class EratosOntologyEngine:
    def __init__(self, store_path=None):
        self.learner = OntologyLearner()
        self.source_builder = SourceOntologyBuilder()
        self.graph   = build_seed_ontology()

        # Persistance + feedback loop
        self._store = None
        if store_path is not None:
            from .relation_store import OntologyRelationStore
            self._store = OntologyRelationStore(store_path)
            # Feedback loop : charger les relations validées dans le graphe au boot
            for rel in self._store.load_as_relations():
                self.graph.add_relation(rel)

    def learn(self, auto_integrate: bool = False) -> dict:
        # Snapshot des EQUIVALENT_TO existantes pour détecter les nouvelles
        before = {
            (r.source_id, r.target_id, r.relation_type)
            for r in self.graph._relations
            if r.relation_type == RelationType.EQUIVALENT_TO
        }

        report, _ = self.learner.run(self.graph, auto_integrate)

        # Persister les relations auto-intégrées dans le store
        if self._store and auto_integrate:
            new_rels = [
                r for r in self.graph._relations
                if r.relation_type == RelationType.EQUIVALENT_TO
                and (r.source_id, r.target_id, r.relation_type) not in before
            ]
            if new_rels:
                self._store.save_many(new_rels)

        return report

    def validate_proposal(
        self,
        proposal,
        accept: bool,
        notes: str = "",
    ):
        """
        Valide ou rejette une EquivalenceProposal sur self.graph.
        Si acceptée et store configuré, persiste immédiatement la relation.
        Retourne l'OntologyRelation créée, ou None si rejetée.
        """
        rel = self.learner.validate_proposal(proposal, self.graph, accept, notes)
        if rel is not None and self._store is not None:
            self._store.save(rel)
        return rel

    def learn_from_sources(
        self,
        workbook_path: str,
        limit: int = 200,
        include_maps: bool = True,
        include_legal: bool = True,
        auto_integrate: bool = False,
    ) -> dict:
        catalog = SwissSourceCatalog.from_xlsx(workbook_path)
        source_graph = self.source_builder.build_from_catalog(
            catalog,
            limit=limit,
            include_maps=include_maps,
            include_legal=include_legal,
        )
        merged = build_seed_ontology()
        merged.merge(source_graph)
        report, proposals = self.learner.run(merged, auto_integrate)
        report["source_workbook"] = workbook_path
        report["source_concepts_added"] = len(source_graph._concepts)
        report["concepts_count_total"] = len(merged._concepts)
        report["source_proposals_top"] = [proposal.to_dict() for proposal in proposals[:10]]
        return report

    def materialize(self) -> dict:
        from .source_materialize import OntologyFamilyMaterializer

        materializer = OntologyFamilyMaterializer()
        families = materializer.materialize(self.graph)
        return {
            "graph_scope": "seed",
            "families_count": len(families),
            "concepts_count_total": len(self.graph._concepts),
            "families": [family.to_dict() for family in families],
        }

    def materialize_from_sources(
        self,
        workbook_path: str,
        limit: int = 200,
        include_maps: bool = True,
        include_legal: bool = True,
    ) -> dict:
        from .source_materialize import OntologyFamilyMaterializer

        catalog = SwissSourceCatalog.from_xlsx(workbook_path)
        source_graph = self.source_builder.build_from_catalog(
            catalog,
            limit=limit,
            include_maps=include_maps,
            include_legal=include_legal,
        )
        merged = build_seed_ontology()
        merged.merge(source_graph)

        materializer = OntologyFamilyMaterializer()
        families = materializer.materialize(merged)
        source_families = materializer.materialize(source_graph)
        return {
            "graph_scope": "seed_plus_sources",
            "source_workbook": workbook_path,
            "source_concepts_added": len(source_graph._concepts),
            "families_count": len(families),
            "source_families_count": len(source_families),
            "concepts_count_total": len(merged._concepts),
            "families": [family.to_dict() for family in families],
            "source_families": [family.to_dict() for family in source_families],
        }

    def materialize_semantic_from_sources(
        self,
        workbook_path: str,
        limit: int = 200,
        include_maps: bool = True,
        include_legal: bool = True,
    ) -> dict:
        from .source_materialize import OntologyFamilyMaterializer

        catalog = SwissSourceCatalog.from_xlsx(workbook_path)
        source_graph = self.source_builder.build_from_catalog(
            catalog,
            limit=limit,
            include_maps=include_maps,
            include_legal=include_legal,
        )

        materializer = OntologyFamilyMaterializer()
        semantic_families = materializer.materialize_semantic(source_graph)
        return {
            "graph_scope": "sources_only_semantic",
            "source_workbook": workbook_path,
            "source_concepts_added": len(source_graph._concepts),
            "semantic_families_count": len(semantic_families),
            "semantic_families": [family.to_dict() for family in semantic_families],
        }

    def export_json_ld(self) -> dict:
        return self.graph.to_json_ld()

    def export_rdf_turtle(self) -> str:
        graph = self._to_rdf_graph(self.graph)
        return graph.serialize(format="turtle")

    def query_sparql(self, query: str) -> dict:
        rdf_graph = self._to_rdf_graph(self.graph)
        result = rdf_graph.query(query)

        rows: list[dict[str, str]] = []
        for row in result:
            rendered: dict[str, str] = {}
            for var_name in result.vars:
                value = row.get(var_name)
                rendered[str(var_name)] = str(value) if value is not None else ""
            rows.append(rendered)

        return {
            "query": query,
            "variables": [str(var_name) for var_name in result.vars],
            "rows": rows,
            "count": len(rows),
        }

    @staticmethod
    def _to_rdf_graph(ontology_graph: OntologyGraph) -> Graph:
        graph = Graph()
        eratos = Namespace("https://eratos.com/ontology/v1/")
        concept_ns = Namespace("https://eratos.com/ontology/v1/concept/")
        relation_ns = Namespace("https://eratos.com/ontology/v1/relation/")
        concept_type_ns = Namespace("https://eratos.com/ontology/v1/type/")
        property_ns = Namespace("https://eratos.com/ontology/v1/property/")

        graph.bind("eratos", eratos)
        graph.bind("concept", concept_ns)
        graph.bind("relation", relation_ns)
        graph.bind("ctype", concept_type_ns)
        graph.bind("prop", property_ns)

        for concept in ontology_graph._concepts.values():
            concept_uri = URIRef(f"{concept_ns}{concept.id}")
            graph.add((concept_uri, RDF.type, URIRef(f"{concept_type_ns}{concept.concept_type.value}")))
            graph.add((concept_uri, RDFS.label, Literal(concept.label)))
            graph.add((concept_uri, URIRef(f"{property_ns}canton"), Literal(concept.canton)))
            graph.add((concept_uri, URIRef(f"{property_ns}source"), Literal(concept.source)))
            graph.add((
                concept_uri,
                URIRef(f"{property_ns}confidence"),
                Literal(concept.confidence, datatype=XSD.float),
            ))
            for prop in concept.functional_properties:
                graph.add((concept_uri, URIRef(f"{property_ns}{prop.name}"), Literal(prop.value)))

        for relation in ontology_graph._relations:
            source_uri = URIRef(f"{concept_ns}{relation.source_id}")
            target_uri = URIRef(f"{concept_ns}{relation.target_id}")
            relation_uri = URIRef(f"{relation_ns}{relation.relation_type.value}")
            graph.add((source_uri, relation_uri, target_uri))
            graph.add((
                source_uri,
                URIRef(f"{property_ns}relation_confidence"),
                Literal(relation.confidence, datatype=XSD.float),
            ))

        return graph


# ════════════════════════════════════════════════════════════════
# DEMO
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    engine = EratosOntologyEngine()
    report, proposals = engine.learner.run(engine.graph, auto_integrate=True)

    print("\n" + "═"*65)
    print("  ERATOS — Brique 2: Ontology Learning Engine")
    print("═"*65)
    print(f"\n  Concepts: {report['concepts_count']}")
    print(f"  Relations initiales: {report['relations_count']}")
    print(f"  Propositions induites: {len(report['proposals'])}")
    print(f"  Auto-validées (score >= 0.90): {report['auto_validated']}")
    print(f"  En attente validation humaine: {report['pending_human_review']}")
    print(f"  Relations intégrées: {report['integrated_relations']}")

    print("\n  ── Propositions d'équivalence ──")
    for p in proposals:
        icon = "✓" if p.status == "auto_validated" else "?"
        print(f"\n  [{icon}] {p.concept_a_id} ≡ {p.concept_b_id}")
        print(f"      Score: {p.similarity_score:.3f}")
        print(f"      Propriétés communes: {', '.join(p.shared_properties)}")
        if p.divergent_properties:
            print(f"      Divergences: {', '.join(p.divergent_properties)}")
        print(f"      Statut: {p.status}")

    # Export JSON-LD
    with open("eratos_ontology.json", "w") as f:
        json.dump(engine.export_json_ld(), f, indent=2, ensure_ascii=False)
    print("\n  → eratos_ontology.json exporté")
