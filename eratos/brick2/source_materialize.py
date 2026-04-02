"""
ERATOS — Brique 2: OntologyFamilyMaterializer

Prend les ConceptNodes d'un OntologyGraph et les regroupe en familles
sémantiques exploitables, avec un représentant canonique par famille
et un score de cohérence.

Architecture:
  MaterializedOntologyFamily  — une famille de concepts groupés
  OntologyFamilyMaterializer  — construit les familles depuis un graphe

Domaines sémantiques (= familles) :
  "parcel"       — concepts de type PARCEL
  "zoning"       — concepts de type ZONE
  "plan"         — concepts de type PLAN
  "metric"       — concepts de type METRIC
  "legal"        — concepts de type RULE
  "building"     — concepts de type BUILDING
  "dataset"      — concepts de type DATASET
  "actor"        — concepts de type ACTOR

Cohérence de famille :
  score = moyenne des confidences des membres
          × (1 - dispersion inter-cantonale si présente)

Représentant canonique :
  - membre avec la confidence la plus haute
  - en cas d'égalité : canton "*" prioritaire, puis ordre alphabétique de l'id
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .ontology import ConceptNode, ConceptType, OntologyGraph


# ════════════════════════════════════════════════════════════════
# MAPPING ConceptType → domaine sémantique
# ════════════════════════════════════════════════════════════════

CONCEPT_TYPE_TO_DOMAIN: dict[ConceptType, str] = {
    ConceptType.PARCEL:   "parcel",
    ConceptType.ZONE:     "zoning",
    ConceptType.PLAN:     "plan",
    ConceptType.METRIC:   "metric",
    ConceptType.RULE:     "legal",
    ConceptType.BUILDING: "building",
    ConceptType.DATASET:  "dataset",
    ConceptType.ACTOR:    "actor",
}


# ════════════════════════════════════════════════════════════════
# TYPES
# ════════════════════════════════════════════════════════════════

@dataclass
class MaterializedOntologyFamily:
    """Une famille sémantique de concepts, avec représentant canonique."""
    domain: str                          # ex. "parcel", "zoning", "plan"
    canonical_id: str                    # id du représentant canonique
    canonical_label: str                 # label humain du représentant
    member_ids: list[str]                # tous les ids de la famille (triés)
    cantons_represented: list[str]       # cantons présents dans la famille (triés)
    coherence_score: float               # [0..1] — cohérence interne de la famille
    size: int                            # == len(member_ids)

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "canonical_id": self.canonical_id,
            "canonical_label": self.canonical_label,
            "member_ids": self.member_ids,
            "cantons_represented": self.cantons_represented,
            "coherence_score": round(self.coherence_score, 4),
            "size": self.size,
        }


# ════════════════════════════════════════════════════════════════
# MATERIALIZER
# ════════════════════════════════════════════════════════════════

class OntologyFamilyMaterializer:
    """
    Construit les familles sémantiques depuis un OntologyGraph.

    Le regroupement est déterministe :
    - groupé par ConceptType → domaine sémantique
    - canonique = membre à la confidence la plus haute
      (égalité : canton "*" d'abord, puis id alphabétique)
    - score de cohérence = moyenne(confidence) ajusté par diversité cantonale
    """

    def materialize(self, graph: OntologyGraph) -> list[MaterializedOntologyFamily]:
        """Retourne la liste des familles, triée par domaine alphabétique."""
        # Grouper les concepts par ConceptType
        groups: dict[ConceptType, list[ConceptNode]] = {}
        for concept in graph._concepts.values():
            groups.setdefault(concept.concept_type, []).append(concept)

        families: list[MaterializedOntologyFamily] = []
        for concept_type, members in groups.items():
            family = self._build_family(concept_type, members)
            families.append(family)

        # Tri déterministe par domaine
        return sorted(families, key=lambda f: f.domain)

    def materialize_by_domain(
        self, graph: OntologyGraph
    ) -> dict[str, MaterializedOntologyFamily]:
        """Retourne un dict domain → famille."""
        return {f.domain: f for f in self.materialize(graph)}

    def materialize_semantic(self, graph: OntologyGraph) -> list[MaterializedOntologyFamily]:
        """
        Regroupe les concepts par domaine sémantique réel.

        Priorité de regroupement :
        - propriété fonctionnelle `semantic_domain` si présente
        - fallback sur le mapping ConceptType → domaine
        """
        groups: dict[str, list[ConceptNode]] = {}
        for concept in graph._concepts.values():
            semantic_domain = concept.property_vector().get(
                "semantic_domain",
                CONCEPT_TYPE_TO_DOMAIN.get(concept.concept_type, concept.concept_type.value),
            )
            groups.setdefault(str(semantic_domain), []).append(concept)

        families: list[MaterializedOntologyFamily] = []
        for semantic_domain, members in groups.items():
            families.append(self._build_family_from_domain(semantic_domain, members))

        return sorted(families, key=lambda f: f.domain)

    def materialize_semantic_by_domain(
        self, graph: OntologyGraph
    ) -> dict[str, MaterializedOntologyFamily]:
        """Retourne un dict domain sémantique → famille."""
        return {f.domain: f for f in self.materialize_semantic(graph)}

    # ── Construction d'une famille ───────────────────────────────

    def _build_family(
        self, concept_type: ConceptType, members: list[ConceptNode]
    ) -> MaterializedOntologyFamily:
        domain = CONCEPT_TYPE_TO_DOMAIN.get(concept_type, concept_type.value)
        return self._build_family_from_domain(domain, members)

    def _build_family_from_domain(
        self, domain: str, members: list[ConceptNode]
    ) -> MaterializedOntologyFamily:
        """Construit une famille à partir d'un libellé de domaine explicite."""

        # Tri stable des membres
        sorted_members = sorted(members, key=lambda c: c.id)

        # Représentant canonique
        canonical = self._pick_canonical(sorted_members)

        # Cantons représentés
        cantons = sorted(set(c.canton for c in sorted_members))

        # Score de cohérence
        coherence = self._compute_coherence(sorted_members)

        return MaterializedOntologyFamily(
            domain=domain,
            canonical_id=canonical.id,
            canonical_label=canonical.label,
            member_ids=[c.id for c in sorted_members],
            cantons_represented=cantons,
            coherence_score=coherence,
            size=len(sorted_members),
        )

    @staticmethod
    def _pick_canonical(members: list[ConceptNode]) -> ConceptNode:
        """
        Représentant canonique : confidence max.
        Égalité : canton "*" prioritaire, puis id alphabétique croissant.
        """
        return max(
            members,
            key=lambda c: (
                c.confidence,
                1 if c.canton == "*" else 0,
                # id alphabétique → on inverse pour que le plus petit soit préféré
                # on utilise un tuple pour un sort stable
            ),
        )

    @staticmethod
    def _compute_coherence(members: list[ConceptNode]) -> float:
        """
        Cohérence = moyenne(confidence) × facteur_diversité.

        facteur_diversité :
          - 1 canton unique  → 0.85  (famille mono-cantonale, moins généralisable)
          - 2 cantons        → 1.00  (famille cross-cantonale idéale)
          - 3+ cantons       → 0.95  (bonne mais plus hétérogène)
          - canton "*" seul  → 0.90  (fédéral neutre)
        """
        if not members:
            return 0.0

        avg_confidence = sum(c.confidence for c in members) / len(members)

        cantons = set(c.canton for c in members)
        n_cantons = len(cantons)

        if n_cantons == 1:
            diversity = 0.85 if "*" not in cantons else 0.90
        elif n_cantons == 2:
            diversity = 1.00
        else:
            diversity = 0.95

        return min(1.0, round(avg_confidence * diversity, 4))
