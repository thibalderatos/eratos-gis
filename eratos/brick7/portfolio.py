"""
ERATOS — Brique 7: Portfolio Intelligence / Scenario Optimization

Prend N scénarios immobiliers candidats, les score selon des critères
financiers et réglementaires, et produit un classement avec recommandation.

Architecture:
  ProjectScenario   — données brutes d'un scénario immobilier
  ScenarioScore     — résultat du scoring pour un scénario
  PortfolioOptimizer— calcule et classe les scores
  EratosPortfolioEngine — point d'entrée public

Modèle de scoring:
  score_brut = roi_pct * w_roi
               + marge_ratio * w_marge
               + confiance_juridique * w_confiance
               - risque_reglementaire * w_risque

  Les poids sont déterministes et explicites (pas de ML).
  Résultat : score normalisé [0..1], ranking, recommandation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# ════════════════════════════════════════════════════════════════
# TYPES
# ════════════════════════════════════════════════════════════════

@dataclass
class ProjectScenario:
    """Données brutes d'un scénario immobilier à évaluer."""
    id: str
    label: str

    # Financier
    surface_m2: float          # surface de plancher constructible
    cout_construction_chf: float  # coût total (construction + foncier)
    revenu_projete_chf: float  # revenu total projeté (vente ou loyers actualisés)

    # Réglementaire
    risque_reglementaire: float   # [0.0 .. 1.0] — 0 = aucun risque, 1 = bloquant
    confiance_juridique: float    # [0.0 .. 1.0] — certitude légale (brick3 certainty)

    # Optionnel
    notes: str = ""


@dataclass
class ScenarioScore:
    """Résultat du scoring pour un scénario."""
    scenario_id: str
    scenario_label: str

    # Métriques calculées
    marge_chf: float
    marge_ratio: float        # marge / revenu
    roi_pct: float            # (marge / coût) * 100

    # Score composite
    score_raw: float          # score avant normalisation
    score_normalized: float   # [0..1] après normalisation sur le batch
    rank: int = 0             # 1 = meilleur

    # Détail scoring
    contribution_roi: float = 0.0
    contribution_marge: float = 0.0
    contribution_confiance: float = 0.0
    penalite_risque: float = 0.0

    # Recommandation
    recommended: bool = False
    recommendation_reason: str = ""

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "label": self.scenario_label,
            "rank": self.rank,
            "recommended": self.recommended,
            "score_normalized": round(self.score_normalized, 4),
            "financials": {
                "marge_chf": round(self.marge_chf, 0),
                "marge_ratio": round(self.marge_ratio, 4),
                "roi_pct": round(self.roi_pct, 2),
            },
            "scoring_detail": {
                "contribution_roi": round(self.contribution_roi, 4),
                "contribution_marge": round(self.contribution_marge, 4),
                "contribution_confiance": round(self.contribution_confiance, 4),
                "penalite_risque": round(self.penalite_risque, 4),
                "score_raw": round(self.score_raw, 4),
            },
            "recommendation_reason": self.recommendation_reason,
        }


@dataclass
class PortfolioResult:
    """Résultat complet d'une optimisation de portefeuille."""
    scores: list[ScenarioScore]              # classés du meilleur au moins bon
    recommended: ScenarioScore               # scénario recommandé (rank=1)
    audit_trail: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "recommended": self.recommended.to_dict(),
            "ranking": [s.to_dict() for s in self.scores],
            "audit_trail": self.audit_trail,
        }


# ════════════════════════════════════════════════════════════════
# POIDS DU MODÈLE DE SCORING
# ════════════════════════════════════════════════════════════════

@dataclass
class ScoringWeights:
    """Poids du modèle — explicites et modifiables."""
    w_roi: float = 0.40          # ROI = levier financier principal
    w_marge: float = 0.25        # marge brute absolue
    w_confiance: float = 0.20    # bonus confiance juridique (brick3)
    w_risque: float = 0.15       # pénalité risque réglementaire

    def validate(self) -> None:
        total = self.w_roi + self.w_marge + self.w_confiance + self.w_risque
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Les poids doivent sommer à 1.0, obtenu {total:.4f}")


DEFAULT_WEIGHTS = ScoringWeights()


# ════════════════════════════════════════════════════════════════
# PORTFOLIO OPTIMIZER
# ════════════════════════════════════════════════════════════════

class PortfolioOptimizer:
    """
    Score et classe N scénarios. Algorithme purement déterministe.

    Formule de score brut :
      score = roi_norm * w_roi
              + marge_ratio_norm * w_marge
              + confiance_juridique * w_confiance
              - risque_reglementaire * w_risque

    Normalisation : min-max sur le batch pour roi et marge_ratio.
    En cas d'égalité parfaite : départage par confiance_juridique puis id.
    """

    def __init__(self, weights: ScoringWeights = DEFAULT_WEIGHTS):
        self.weights = weights
        self.weights.validate()

    def optimize(self, scenarios: list[ProjectScenario]) -> PortfolioResult:
        if not scenarios:
            raise ValueError("Liste de scénarios vide")

        audit: list[str] = [
            f"Poids: ROI={self.weights.w_roi} | "
            f"marge={self.weights.w_marge} | "
            f"confiance={self.weights.w_confiance} | "
            f"risque={self.weights.w_risque}"
        ]

        # ── 1. Calculer métriques brutes ─────────────────────────
        raw_scores: list[ScenarioScore] = []
        for s in scenarios:
            marge = s.revenu_projete_chf - s.cout_construction_chf
            marge_ratio = marge / s.revenu_projete_chf if s.revenu_projete_chf else 0.0
            roi_pct = (marge / s.cout_construction_chf * 100) if s.cout_construction_chf else 0.0
            raw_scores.append(ScenarioScore(
                scenario_id=s.id,
                scenario_label=s.label,
                marge_chf=marge,
                marge_ratio=marge_ratio,
                roi_pct=roi_pct,
                score_raw=0.0,
                score_normalized=0.0,
            ))
            audit.append(
                f"  {s.id}: marge={marge:,.0f} CHF | "
                f"ROI={roi_pct:.1f}% | "
                f"risque={s.risque_reglementaire:.2f} | "
                f"confiance={s.confiance_juridique:.2f}"
            )

        # ── 2. Normalisation min-max (ROI et marge_ratio) ────────
        rois = [r.roi_pct for r in raw_scores]
        marges = [r.marge_ratio for r in raw_scores]
        roi_min, roi_max = min(rois), max(rois)
        marge_min, marge_max = min(marges), max(marges)

        def norm(val: float, lo: float, hi: float) -> float:
            if hi == lo:
                return 1.0   # tous identiques → score neutre
            return (val - lo) / (hi - lo)

        # ── 3. Score composite ───────────────────────────────────
        scenario_map = {s.id: s for s in scenarios}
        for rs in raw_scores:
            sc = scenario_map[rs.scenario_id]
            roi_n    = norm(rs.roi_pct, roi_min, roi_max)
            marge_n  = norm(rs.marge_ratio, marge_min, marge_max)
            c_roi    = roi_n    * self.weights.w_roi
            c_marge  = marge_n  * self.weights.w_marge
            c_conf   = sc.confiance_juridique * self.weights.w_confiance
            pen_risk = sc.risque_reglementaire * self.weights.w_risque
            rs.contribution_roi       = c_roi
            rs.contribution_marge     = c_marge
            rs.contribution_confiance = c_conf
            rs.penalite_risque        = pen_risk
            rs.score_raw = c_roi + c_marge + c_conf - pen_risk

        # ── 4. Normalisation du score_raw sur [0..1] ─────────────
        raw_vals = [r.score_raw for r in raw_scores]
        s_min, s_max = min(raw_vals), max(raw_vals)
        for rs in raw_scores:
            rs.score_normalized = norm(rs.score_raw, s_min, s_max)

        # ── 5. Ranking déterministe ──────────────────────────────
        # Tri: score_normalized desc, puis confiance_juridique desc, puis id asc
        ranked = sorted(
            raw_scores,
            key=lambda r: (
                -r.score_normalized,
                -scenario_map[r.scenario_id].confiance_juridique,
                r.scenario_id,
            )
        )
        for i, rs in enumerate(ranked):
            rs.rank = i + 1

        # ── 6. Recommandation ────────────────────────────────────
        winner = ranked[0]
        sc_winner = scenario_map[winner.scenario_id]
        winner.recommended = True
        parts = [
            f"ROI {winner.roi_pct:.1f}%",
            f"marge {winner.marge_ratio * 100:.1f}%",
        ]
        if sc_winner.risque_reglementaire < 0.3:
            parts.append("faible risque réglementaire")
        if sc_winner.confiance_juridique > 0.7:
            parts.append(f"confiance juridique {sc_winner.confiance_juridique:.0%}")
        winner.recommendation_reason = " | ".join(parts)

        audit.append(f"→ Recommandé : {winner.scenario_id} (score={winner.score_normalized:.3f})")

        return PortfolioResult(scores=ranked, recommended=winner, audit_trail=audit)


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class EratosPortfolioEngine:
    """Point d'entrée unique de la brique 7."""

    def __init__(self, weights: Optional[ScoringWeights] = None):
        self._optimizer = PortfolioOptimizer(weights or DEFAULT_WEIGHTS)

    def rank(self, scenarios: list[ProjectScenario]) -> PortfolioResult:
        """Score et classe une liste de scénarios. Retourne le résultat complet."""
        return self._optimizer.optimize(scenarios)
