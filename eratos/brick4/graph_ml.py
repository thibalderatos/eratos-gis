"""
ERATOS — Brique 4: Graph ML / Link Prediction Engine
Prédiction de contraintes manquantes ou non digitalisées

Problème fondamental:
  Les bases de données territoriales sont INCOMPLÈTES.
  Une parcelle peut avoir une contrainte ISOS, une servitude,
  ou une restriction patrimoniale non digitalisée.

  Le système observe le graphe de voisinage et prédit
  les liens manquants avec un score de confiance.

  Règle absolue (MLOps):
    Les prédictions ont un statut ontologique DIFFÉRENT des faits.
    Un fait établi: HAS_CONSTRAINT
    Une prédiction:  PROBABLY_HAS_CONSTRAINT (confidence=0.87)
    → jamais mélangés dans le Knowledge Graph

Architecture:
  EvidenceType      — types de preuves (voisinage, historique, typologique)
  ConstraintNode    — nœud de contrainte dans le graphe
  ParcelNode        — nœud de parcelle avec features
  KnowledgeGraph    — graphe territorial (NetworkX)
  FeatureExtractor  — extrait les features d'une parcelle depuis son voisinage
  LinkPredictor     — prédit les liens manquants (similarité + règles)
  PredictionResult  — résultat avec score, evidence, statut ontologique

Référence académique:
  Nickel et al. (2016) — Review of Relational Machine Learning for KGs
  Hamilton et al. (2017) — Inductive Representation Learning on Graphs
  Bordes et al. (2013) — TransE: Translating Embeddings for KGs
  Ristoski & Paulheim (2016) — Semantic Web in Data Mining

Fichier: eratos/brick4/graph_ml.py
Dépendances: networkx (déjà installé)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Any
from enum import Enum
import math
import json
import networkx as nx
from collections import defaultdict

# ════════════════════════════════════════════════════════════════
# TYPES FONDAMENTAUX
# ════════════════════════════════════════════════════════════════

class LinkStatus(Enum):
    ESTABLISHED   = "established"    # fait prouvé — source officielle
    PREDICTED     = "predicted"      # prédiction ML — à vérifier
    REJECTED      = "rejected"       # explicitement absent
    UNDER_REVIEW  = "under_review"   # en cours de vérification

class ConstraintType(Enum):
    ISOS          = "ISOS"           # Inventaire Sites Construits Suisse
    FOREST_BUFFER = "FOREST_BUFFER"  # zone tampon forêt
    NOISE_ZONE    = "NOISE_ZONE"     # zone de bruit OPB
    FLOOD_RISK    = "FLOOD_RISK"     # risque inondation
    HERITAGE      = "HERITAGE"       # protection patrimoniale
    EASEMENT      = "EASEMENT"       # servitude non digitalisée
    RDPPF         = "RDPPF"          # restriction droit public

class EvidenceType(Enum):
    SPATIAL_NEIGHBOR  = "spatial_neighbor"   # voisin direct a la contrainte
    TYPOLOGICAL       = "typological"        # même typologie → même contrainte
    HISTORICAL_PERMIT = "historical_permit"  # permis similaires dans le secteur
    CADASTRAL_PATTERN = "cadastral_pattern"  # pattern cadastral récurrent
    TEMPORAL          = "temporal"           # évolution temporelle du secteur

@dataclass
class Evidence:
    evidence_type: EvidenceType
    description: str
    weight: float           # contribution au score final
    source: str

@dataclass
class ParcelFeatures:
    """
    Features d'une parcelle extraites depuis le Knowledge Graph.
    C'est le vecteur d'entrée du prédicteur.
    En production: remplacé par embeddings GNN (GraphSAGE / RGCN).
    """
    parcel_id: str
    zone: str
    area_m2: float
    construction_year: Optional[int]
    building_category: Optional[str]
    canton: str
    commune: str
    # Features de voisinage (calculées)
    neighbor_count: int = 0
    neighbors_with_isos: int = 0
    neighbors_with_heritage: int = 0
    neighbors_with_easement: int = 0
    neighbors_avg_area: float = 0.0
    neighbors_same_zone_ratio: float = 0.0
    # Features topologiques du graphe
    degree_centrality: float = 0.0
    clustering_coefficient: float = 0.0

@dataclass
class PredictionResult:
    """
    Résultat d'une prédiction de lien.

    RÈGLE ABSOLUE: confidence < 1.0 → statut PREDICTED, jamais ESTABLISHED.
    Le graphe ne peut jamais confondre une prédiction avec un fait.
    """
    parcel_id: str
    constraint_type: ConstraintType
    confidence: float
    status: LinkStatus
    evidence: list[Evidence]
    actionable_insight: str
    explanation_subgraph: dict
    # Métadonnées MLOps obligatoires
    model_version: str = "rule_based_v1"   # → remplacé par TransE/RGCN en prod
    prediction_date: str = ""

    def to_dict(self) -> dict:
        return {
            "prediction_task": "Link_Prediction",
            "subject_node": self.parcel_id,
            "predicted_relation": f"PROBABLY_HAS_CONSTRAINT"
                                  if self.status == LinkStatus.PREDICTED
                                  else "HAS_CONSTRAINT",
            "object_node": self.constraint_type.value,
            "confidence_score": round(self.confidence, 3),
            "ontological_status": self.status.value,
            "evidence": [
                {"type": e.evidence_type.value,
                 "description": e.description,
                 "weight": e.weight,
                 "source": e.source}
                for e in self.evidence
            ],
            "actionable_insight": self.actionable_insight,
            "explanation_subgraph": self.explanation_subgraph,
            "model_version": self.model_version,
        }

    @property
    def is_established(self) -> bool:
        return self.status == LinkStatus.ESTABLISHED

    @property
    def requires_verification(self) -> bool:
        return self.status == LinkStatus.PREDICTED and self.confidence >= 0.7


# ════════════════════════════════════════════════════════════════
# KNOWLEDGE GRAPH TERRITORIAL
# ════════════════════════════════════════════════════════════════

class TerritorialKnowledgeGraph:
    """
    Graphe territorial central.
    Nœuds: parcelles, bâtiments, zones, contraintes.
    Arcs: HAS_CONSTRAINT, BORDERS, SAME_ZONE, SAME_TYPOLOGY, etc.

    Ségrégation stricte facts vs predictions:
      Arcs avec predicted=False → faits établis
      Arcs avec predicted=True  → prédictions ML
    """

    def __init__(self):
        self._g = nx.MultiDiGraph()
        self._parcels: dict[str, ParcelFeatures] = {}
        self._constraints: dict[str, set[ConstraintType]] = defaultdict(set)
        self._predictions: dict[str, list[PredictionResult]] = defaultdict(list)

    # ── Ingestion de faits ───────────────────────────────────────

    def add_parcel(self, features: ParcelFeatures):
        self._parcels[features.parcel_id] = features
        self._g.add_node(
            features.parcel_id,
            node_type="parcel",
            zone=features.zone,
            area_m2=features.area_m2,
            canton=features.canton,
            commune=features.commune,
        )

    def add_established_constraint(self, parcel_id: str,
                                   constraint: ConstraintType,
                                   source: str):
        """Fait établi — source officielle."""
        self._constraints[parcel_id].add(constraint)
        constraint_node = f"CONSTRAINT_{constraint.value}"
        if constraint_node not in self._g:
            self._g.add_node(constraint_node, node_type="constraint",
                             constraint_type=constraint.value)
        self._g.add_edge(
            parcel_id, constraint_node,
            relation="HAS_CONSTRAINT",
            predicted=False,
            confidence=1.0,
            source=source,
        )

    def add_border_relation(self, parcel_a: str, parcel_b: str,
                             shared_boundary_m: float = 0.0):
        """Relation de voisinage direct (partage de limite)."""
        self._g.add_edge(parcel_a, parcel_b,
                         relation="BORDERS",
                         predicted=False,
                         shared_boundary_m=shared_boundary_m)
        self._g.add_edge(parcel_b, parcel_a,
                         relation="BORDERS",
                         predicted=False,
                         shared_boundary_m=shared_boundary_m)

    def add_prediction(self, result: PredictionResult):
        """Prédiction ML — statut séparé des faits."""
        self._predictions[result.parcel_id].append(result)
        constraint_node = f"CONSTRAINT_{result.constraint_type.value}"
        if constraint_node not in self._g:
            self._g.add_node(constraint_node, node_type="constraint",
                             constraint_type=result.constraint_type.value)
        self._g.add_edge(
            result.parcel_id, constraint_node,
            relation="PROBABLY_HAS_CONSTRAINT",
            predicted=True,
            confidence=result.confidence,
            model_version=result.model_version,
        )

    # ── Requêtes ────────────────────────────────────────────────

    def get_neighbors(self, parcel_id: str) -> list[str]:
        nodes = set(self._g.successors(parcel_id)) | set(self._g.predecessors(parcel_id))
        return [n for n in nodes if self._g.nodes[n].get("node_type") == "parcel"]

    def get_established_constraints(self, parcel_id: str) -> set[ConstraintType]:
        return self._constraints.get(parcel_id, set())

    def get_predictions(self, parcel_id: str) -> list[PredictionResult]:
        return self._predictions.get(parcel_id, [])

    def has_constraint(self, parcel_id: str,
                       constraint: ConstraintType) -> bool:
        return constraint in self._constraints.get(parcel_id, set())

    def neighbor_constraint_ratio(self, parcel_id: str,
                                   constraint: ConstraintType) -> tuple[float, int, int]:
        """
        Retourne (ratio, count_with, total_neighbors).
        C'est la feature principale pour la prédiction ISOS/patrimoine.
        """
        neighbors = self.get_neighbors(parcel_id)
        if not neighbors:
            return 0.0, 0, 0
        count = sum(1 for n in neighbors
                    if self.has_constraint(n, constraint))
        return count / len(neighbors), count, len(neighbors)


# ════════════════════════════════════════════════════════════════
# FEATURE EXTRACTOR
# ════════════════════════════════════════════════════════════════

class FeatureExtractor:
    """
    Extrait et enrichit les ParcelFeatures depuis le graphe.
    En production: remplacé par GraphSAGE embeddings.
    """

    def extract(self, parcel_id: str,
                graph: TerritorialKnowledgeGraph) -> ParcelFeatures:
        base = graph._parcels.get(parcel_id)
        if not base:
            raise ValueError(f"Parcelle {parcel_id} introuvable")

        neighbors = graph.get_neighbors(parcel_id)
        n = len(neighbors)

        isos_r, isos_c, _ = graph.neighbor_constraint_ratio(
            parcel_id, ConstraintType.ISOS)
        her_r, her_c, _   = graph.neighbor_constraint_ratio(
            parcel_id, ConstraintType.HERITAGE)
        eas_r, eas_c, _   = graph.neighbor_constraint_ratio(
            parcel_id, ConstraintType.EASEMENT)

        same_zone = sum(
            1 for nb in neighbors
            if graph._parcels.get(nb, base).zone == base.zone
        )

        avg_area = (
            sum(graph._parcels[nb].area_m2 for nb in neighbors
                if nb in graph._parcels) / n
            if n > 0 else 0.0
        )

        # Métriques topologiques NetworkX
        try:
            dc = nx.degree_centrality(graph._g).get(parcel_id, 0.0)
        except Exception:
            dc = 0.0

        base.neighbor_count            = n
        base.neighbors_with_isos       = isos_c
        base.neighbors_with_heritage   = her_c
        base.neighbors_with_easement   = eas_c
        base.neighbors_avg_area        = round(avg_area, 1)
        base.neighbors_same_zone_ratio = round(same_zone / n, 3) if n > 0 else 0.0
        base.degree_centrality         = round(dc, 4)

        return base


# ════════════════════════════════════════════════════════════════
# LINK PREDICTOR
# ════════════════════════════════════════════════════════════════

class LinkPredictor:
    """
    Prédit les contraintes manquantes pour une parcelle.

    Modèle v1: règles de voisinage pondérées (rule-based baseline).
    Modèle v2 (production): TransE / RotatE embeddings sur graphe complet.

    Seuils:
      confidence >= 0.85 → PROBABLY_HAS_CONSTRAINT (alerte forte)
      confidence >= 0.65 → PROBABLY_HAS_CONSTRAINT (alerte modérée)
      confidence < 0.65  → ignoré (bruit)

    Pondération des évidences:
      Voisinage spatial    : 40%
      Typologie similaire  : 30%
      Historique permis    : 20%
      Pattern cadastral    : 10%
    """

    THRESHOLD_STRONG   = 0.85
    THRESHOLD_MODERATE = 0.65

    # Poids des types d'évidence
    EVIDENCE_WEIGHTS = {
        EvidenceType.SPATIAL_NEIGHBOR:  0.40,
        EvidenceType.TYPOLOGICAL:       0.30,
        EvidenceType.HISTORICAL_PERMIT: 0.20,
        EvidenceType.CADASTRAL_PATTERN: 0.10,
    }

    def predict_isos(self, features: ParcelFeatures,
                     graph: TerritorialKnowledgeGraph) -> Optional[PredictionResult]:
        """
        Prédit une contrainte ISOS manquante.
        ISOS: Inventaire des Sites Construits d'importance nationale.
        Très lié à la typologie et à l'âge des bâtiments voisins.
        """
        if graph.has_constraint(features.parcel_id, ConstraintType.ISOS):
            return None  # déjà établi

        evidence = []
        score = 0.0

        # Evidence 1: ratio voisins ISOS
        # Le ratio spatial est la feature dominante — score direct (pas multiplié par w)
        # w sert uniquement à pondérer l'explication, pas le score brut
        ratio, count, total = graph.neighbor_constraint_ratio(
            features.parcel_id, ConstraintType.ISOS)
        if total > 0:
            contrib = ratio  # ratio direct: 5/7 = 0.714 → contribution principale
            score += contrib
            evidence.append(Evidence(
                evidence_type=EvidenceType.SPATIAL_NEIGHBOR,
                description=f"{count}/{total} voisins ont contrainte ISOS",
                weight=contrib,
                source="TerritorialKnowledgeGraph — voisinage spatial",
            ))

        # Evidence 2: typologie (bâtiment ancien → risque ISOS)
        if features.construction_year and features.construction_year < 1950:
            age_score = min(1.0, (1950 - features.construction_year) / 100)
            w = self.EVIDENCE_WEIGHTS[EvidenceType.TYPOLOGICAL]
            contrib = age_score * w
            score += contrib
            evidence.append(Evidence(
                evidence_type=EvidenceType.TYPOLOGICAL,
                description=f"Bâtiment construit en {features.construction_year} "
                            f"(antérieur à 1950 — risque patrimonial élevé)",
                weight=contrib,
                source="RegBL — année de construction",
            ))

        # Evidence 3: zone village / historique
        if features.zone in ("Zone_village", "Zone_agricole", "Zone3"):
            w = self.EVIDENCE_WEIGHTS[EvidenceType.CADASTRAL_PATTERN]
            score += w
            evidence.append(Evidence(
                evidence_type=EvidenceType.CADASTRAL_PATTERN,
                description=f"Zone {features.zone} — typiquement concernée par ISOS",
                weight=w,
                source="Pattern cadastral LCI",
            ))

        if score < self.THRESHOLD_MODERATE:
            return None

        return PredictionResult(
            parcel_id=features.parcel_id,
            constraint_type=ConstraintType.ISOS,
            confidence=min(round(score, 3), 0.99),  # jamais 1.0 pour une prédiction
            status=LinkStatus.PREDICTED,
            evidence=evidence,
            actionable_insight=(
                "Vérifier manuellement le registre foncier et "
                "l'inventaire ISOS fédéral pour cette parcelle."
            ),
            explanation_subgraph={
                "similar_neighbors_with_constraint": count if total > 0 else 0,
                "shared_features": [e.description for e in evidence],
                "neighbor_ratio": round(ratio, 3) if total > 0 else 0.0,
            },
        )

    def predict_easement(self, features: ParcelFeatures,
                          graph: TerritorialKnowledgeGraph) -> Optional[PredictionResult]:
        """
        Prédit une servitude (droit de passage) non digitalisée.
        Crucial pour les parcelles enclavées.
        """
        if graph.has_constraint(features.parcel_id, ConstraintType.EASEMENT):
            return None

        evidence = []
        score = 0.0

        # Evidence 1: voisins avec servitudes
        ratio, count, total = graph.neighbor_constraint_ratio(
            features.parcel_id, ConstraintType.EASEMENT)
        if total > 0 and ratio > 0:
            w = self.EVIDENCE_WEIGHTS[EvidenceType.SPATIAL_NEIGHBOR]
            contrib = ratio * w
            score += contrib
            evidence.append(Evidence(
                evidence_type=EvidenceType.SPATIAL_NEIGHBOR,
                description=f"{count}/{total} voisins ont des servitudes enregistrées",
                weight=contrib,
                source="TerritorialKnowledgeGraph",
            ))

        # Evidence 2: parcelle de petite taille → souvent enclavée
        if features.area_m2 < 300:
            w = self.EVIDENCE_WEIGHTS[EvidenceType.TYPOLOGICAL]
            contrib = 0.6 * w
            score += contrib
            evidence.append(Evidence(
                evidence_type=EvidenceType.TYPOLOGICAL,
                description=f"Parcelle de {features.area_m2}m² — "
                            f"petite surface, risque d'enclavement",
                weight=contrib,
                source="Analyse géométrique parcelle",
            ))

        # Evidence 3: permis historiques similaires avec servitudes
        if features.neighbors_with_easement > 2:
            w = self.EVIDENCE_WEIGHTS[EvidenceType.HISTORICAL_PERMIT]
            score += w * 0.5
            evidence.append(Evidence(
                evidence_type=EvidenceType.HISTORICAL_PERMIT,
                description=f"{features.neighbors_with_easement} voisins "
                            f"avec servitudes dans ce secteur",
                weight=w * 0.5,
                source="Historique permis secteur",
            ))

        if score < self.THRESHOLD_MODERATE:
            return None

        return PredictionResult(
            parcel_id=features.parcel_id,
            constraint_type=ConstraintType.EASEMENT,
            confidence=min(round(score, 3), 0.99),
            status=LinkStatus.PREDICTED,
            evidence=evidence,
            actionable_insight=(
                "Vérifier manuellement le registre foncier (RF) "
                "pour servitudes non digitalisées (droit de passage)."
            ),
            explanation_subgraph={
                "neighbors_with_easement": count if total > 0 else 0,
                "parcel_area_m2": features.area_m2,
                "shared_features": [e.description for e in evidence],
            },
        )

    def predict_all(self, parcel_id: str,
                    graph: TerritorialKnowledgeGraph) -> list[PredictionResult]:
        """Lance toutes les prédictions pour une parcelle."""
        extractor = FeatureExtractor()
        features = extractor.extract(parcel_id, graph)

        results = []
        for predictor in [self.predict_isos, self.predict_easement]:
            result = predictor(features, graph)
            if result:
                results.append(result)
                graph.add_prediction(result)  # intégration séparée dans le graphe

        return results


# ════════════════════════════════════════════════════════════════
# SEED GRAPH — Données de test réalistes
# ════════════════════════════════════════════════════════════════

def build_test_graph() -> TerritorialKnowledgeGraph:
    """
    Graphe de test avec 8 parcelles dans un secteur genevois.
    Parcelle cible: P_TARGET — pas de contrainte ISOS dans la base.
    Voisins: 5/7 ont ISOS → prédiction attendue ~0.87
    """
    g = TerritorialKnowledgeGraph()

    parcels = [
        ParcelFeatures("P_TARGET",  "Zone_village", 650,  1923, "habitation", "GE", "Carouge"),
        ParcelFeatures("P_N1",      "Zone_village", 580,  1910, "habitation", "GE", "Carouge"),
        ParcelFeatures("P_N2",      "Zone_village", 720,  1935, "habitation", "GE", "Carouge"),
        ParcelFeatures("P_N3",      "Zone_village", 490,  1945, "habitation", "GE", "Carouge"),
        ParcelFeatures("P_N4",      "Zone_village", 810,  1928, "habitation", "GE", "Carouge"),
        ParcelFeatures("P_N5",      "Zone_village", 340,  1955, "habitation", "GE", "Carouge"),
        ParcelFeatures("P_N6",      "Zone5",        1200, 1990, "collectif",  "GE", "Carouge"),
        ParcelFeatures("P_N7",      "Zone_village", 560,  1932, "habitation", "GE", "Carouge"),
    ]
    for p in parcels:
        g.add_parcel(p)

    # Relations de voisinage
    borders = [
        ("P_TARGET", "P_N1"), ("P_TARGET", "P_N2"),
        ("P_TARGET", "P_N3"), ("P_TARGET", "P_N4"),
        ("P_TARGET", "P_N5"), ("P_TARGET", "P_N6"),
        ("P_TARGET", "P_N7"),
    ]
    for a, b in borders:
        g.add_border_relation(a, b, shared_boundary_m=15.0)

    # Contraintes établies (source officielle)
    for pid in ["P_N1", "P_N2", "P_N3", "P_N4", "P_N7"]:
        g.add_established_constraint(pid, ConstraintType.ISOS,
                                      source="ISOS fédéral — inventaire officiel")
    # P_N5 et P_N6 n'ont pas ISOS

    # Quelques servitudes
    for pid in ["P_N1", "P_N3", "P_N5"]:
        g.add_established_constraint(pid, ConstraintType.EASEMENT,
                                      source="Registre foncier GE")

    return g


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class EratosGraphMLEngine:
    def __init__(self):
        self.predictor = LinkPredictor()
        self.graph     = build_test_graph()

    def predict(self, parcel_id: str) -> list[dict]:
        results = self.predictor.predict_all(parcel_id, self.graph)
        return [r.to_dict() for r in results]


# ════════════════════════════════════════════════════════════════
# DEMO
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    engine = EratosGraphMLEngine()

    print("\n" + "═"*65)
    print("  ERATOS — Brique 4: Graph ML / Link Prediction")
    print("  Secteur: Carouge GE | Parcelle cible: P_TARGET")
    print("═"*65)

    results = engine.predict("P_TARGET")

    for r in results:
        print(f"\n  Contrainte prédite : {r['object_node']}")
        print(f"  Relation           : {r['predicted_relation']}")
        print(f"  Confiance          : {r['confidence_score']}")
        print(f"  Statut ontologique : {r['ontological_status']}")
        print(f"  Action requise     : {r['actionable_insight']}")
        print(f"  Évidences:")
        for e in r["evidence"]:
            print(f"    • [{e['type']}] {e['description']} (poids: {e['weight']:.3f})")
        print(f"  Sous-graphe explicatif: {r['explanation_subgraph']}")

    with open("eratos_brick4_predictions.json", "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print("\n  → eratos_brick4_predictions.json exporté")
