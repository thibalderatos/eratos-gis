"""
ERATOS — Brique 8: Reporting / Investor Output Layer

Prend un payload consolidé Eratos et produit un rapport structuré,
lisible par un investisseur ou promoteur immobilier.

Architecture:
  EratosPayload       — payload d'entrée consolidé (toutes briques)
  RiskItem            — un risque identifié avec sévérité
  OpportunityItem     — une opportunité identifiée avec impact estimé
  ExecutiveSummary    — résumé exécutif 5 lignes max
  InvestorReport      — rapport complet sérialisable
  ReportBuilder       — construit le rapport depuis le payload
  EratosReportingEngine — point d'entrée public

Décision GO / REVIEW / NO-GO:
  GO      — confiance juridique >= 0.75 ET risque réglementaire <= 0.30
             ET solution DSL faisable ET portfolio recommandé
  NO-GO   — infeasible DSL OU risque réglementaire >= 0.70
             OU confiance juridique <= 0.30
  REVIEW  — tous les autres cas
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


# ════════════════════════════════════════════════════════════════
# PAYLOAD D'ENTRÉE
# ════════════════════════════════════════════════════════════════

@dataclass
class EratosPayload:
    """
    Payload consolidé issu des briques 3, 6, 4, 7.
    Tous les champs sont optionnels — le rapport s'adapte à ce qui est disponible.
    """
    parcel_id: str
    parcel_label: str = ""

    # Brick3 — reasoning report
    reasoning: Optional[dict] = None
    # Clés attendues : final_decision {value, unit, confidence, source},
    #                  reasoning_steps [{rule, status, certainty, ...}],
    #                  reservations [str]

    # Brick6 — DSL constraint solver result
    dsl_solution: Optional[dict] = None
    # Clés attendues : status ("feasible"|"infeasible"|"unbounded"),
    #                  values {var: float}, objective {variable, value}

    # Brick4 — predicted constraints (ML)
    predicted_constraints: Optional[list[dict]] = None
    # Clés attendues par item : metric, predicted_value, confidence, method

    # Brick7 — portfolio recommendation
    portfolio: Optional[dict] = None
    # Clés attendues : recommended {score_normalized, roi_pct, marge_chf,
    #                               marge_ratio, recommendation_reason},
    #                  ranking [...]


# ════════════════════════════════════════════════════════════════
# TYPES DU RAPPORT
# ════════════════════════════════════════════════════════════════

class Decision(Enum):
    GO     = "GO"
    REVIEW = "REVIEW"
    NO_GO  = "NO-GO"


@dataclass
class RiskItem:
    code: str            # identifiant court ex. "RISK_PLU"
    label: str           # description lisible
    severity: str        # "HIGH" | "MEDIUM" | "LOW"
    source: str          # origine (brick3 jurisprudence, brick4 ML, etc.)
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "label": self.label,
            "severity": self.severity,
            "source": self.source,
            "detail": self.detail,
        }


@dataclass
class OpportunityItem:
    code: str
    label: str
    impact: str          # "HIGH" | "MEDIUM" | "LOW"
    metric: str = ""     # ex. "SBP = 128 m²"
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "label": self.label,
            "impact": self.impact,
            "metric": self.metric,
            "detail": self.detail,
        }


@dataclass
class ExecutiveSummary:
    decision: Decision
    headline: str                    # 1 phrase synthèse
    constructible_m2: Optional[float]
    roi_pct: Optional[float]
    marge_chf: Optional[float]
    confidence: float                # 0..1 confiance globale
    summary_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "decision": self.decision.value,
            "headline": self.headline,
            "constructible_m2": self.constructible_m2,
            "roi_pct": round(self.roi_pct, 2) if self.roi_pct is not None else None,
            "marge_chf": round(self.marge_chf, 0) if self.marge_chf is not None else None,
            "confidence": round(self.confidence, 3),
            "summary_lines": self.summary_lines,
        }


@dataclass
class LegalSection:
    confidence_juridique: float
    active_rules: list[str]
    reservations: list[str]
    defeated_rules: list[str]

    def to_dict(self) -> dict:
        return {
            "confidence_juridique": round(self.confidence_juridique, 3),
            "active_rules": self.active_rules,
            "defeated_rules": self.defeated_rules,
            "reservations": self.reservations,
        }


@dataclass
class InvestorReport:
    parcel_id: str
    parcel_label: str
    executive_summary: ExecutiveSummary
    risks: list[RiskItem]
    opportunities: list[OpportunityItem]
    legal: LegalSection
    recommended_action: str
    audit_trail: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "parcel_id": self.parcel_id,
            "parcel_label": self.parcel_label,
            "executive_summary": self.executive_summary.to_dict(),
            "risks": [r.to_dict() for r in self.risks],
            "opportunities": [o.to_dict() for o in self.opportunities],
            "legal": self.legal.to_dict(),
            "recommended_action": self.recommended_action,
            "audit_trail": self.audit_trail,
        }


# ════════════════════════════════════════════════════════════════
# REPORT BUILDER
# ════════════════════════════════════════════════════════════════

class ReportBuilder:
    """Construit un InvestorReport depuis un EratosPayload."""

    def build(self, payload: EratosPayload) -> InvestorReport:
        audit: list[str] = []

        # ── Extraire signaux clés ────────────────────────────────
        confidence_juridique = self._get_confidence(payload)
        risque_reglementaire = self._get_risque(payload)
        dsl_feasible         = self._is_dsl_feasible(payload)
        constructible_m2     = self._get_constructible(payload)
        roi_pct              = self._get_roi(payload)
        marge_chf            = self._get_marge(payload)

        audit.append(f"confiance_juridique={confidence_juridique:.2f}")
        audit.append(f"risque_reglementaire={risque_reglementaire:.2f}")
        audit.append(f"dsl_feasible={dsl_feasible}")

        # ── Décision GO / REVIEW / NO-GO ────────────────────────
        decision = self._decide(
            confidence_juridique, risque_reglementaire, dsl_feasible, payload
        )
        audit.append(f"decision={decision.value}")

        # ── Risques ─────────────────────────────────────────────
        risks = self._extract_risks(payload, risque_reglementaire, dsl_feasible)

        # ── Opportunités ─────────────────────────────────────────
        opportunities = self._extract_opportunities(payload, constructible_m2, roi_pct)

        # ── Section légale ───────────────────────────────────────
        legal = self._build_legal(payload, confidence_juridique)

        # ── Executive summary ────────────────────────────────────
        summary = self._build_summary(
            decision, confidence_juridique, constructible_m2, roi_pct, marge_chf,
            risks, opportunities
        )

        # ── Action recommandée ───────────────────────────────────
        action = self._recommended_action(decision, risks, opportunities, payload)

        return InvestorReport(
            parcel_id=payload.parcel_id,
            parcel_label=payload.parcel_label,
            executive_summary=summary,
            risks=risks,
            opportunities=opportunities,
            legal=legal,
            recommended_action=action,
            audit_trail=audit,
        )

    # ── Extraction des signaux ───────────────────────────────────

    def _get_confidence(self, p: EratosPayload) -> float:
        if p.reasoning:
            return p.reasoning.get("final_decision", {}).get("confidence", 0.5)
        if p.portfolio:
            rec = p.portfolio.get("recommended", {})
            return rec.get("score_normalized", 0.5)
        return 0.5

    def _get_risque(self, p: EratosPayload) -> float:
        """Risque réglementaire : déduit depuis les réservations brick3 ou ML brick4."""
        if p.predicted_constraints:
            # Confiance ML faible → risque élevé
            confidences = [c.get("confidence", 1.0) for c in p.predicted_constraints]
            avg_conf = sum(confidences) / len(confidences) if confidences else 1.0
            ml_risk = 1.0 - avg_conf
        else:
            ml_risk = 0.0

        if p.reasoning:
            n_reservations = len(p.reasoning.get("reservations", []))
            reservation_risk = min(0.5, n_reservations * 0.15)
        else:
            reservation_risk = 0.0

        return min(1.0, max(ml_risk, reservation_risk))

    def _is_dsl_feasible(self, p: EratosPayload) -> bool:
        if p.dsl_solution is None:
            return True   # pas de DSL → pas de contrainte infeasible détectée
        return p.dsl_solution.get("status") == "feasible"

    def _get_constructible(self, p: EratosPayload) -> Optional[float]:
        if p.dsl_solution and p.dsl_solution.get("status") == "feasible":
            obj = p.dsl_solution.get("objective")
            if obj and obj.get("variable") in ("SBP", "surface", "H"):
                return obj.get("value")
            values = p.dsl_solution.get("values", {})
            return values.get("SBP") or values.get("surface")
        return None

    def _get_roi(self, p: EratosPayload) -> Optional[float]:
        if p.portfolio:
            return p.portfolio.get("recommended", {}).get("roi_pct")
        return None

    def _get_marge(self, p: EratosPayload) -> Optional[float]:
        if p.portfolio:
            return p.portfolio.get("recommended", {}).get("marge_chf")
        return None

    # ── Décision ────────────────────────────────────────────────

    def _decide(self, conf: float, risque: float, feasible: bool,
                p: EratosPayload) -> Decision:
        if not feasible or risque >= 0.70 or conf <= 0.30:
            return Decision.NO_GO
        if conf >= 0.75 and risque <= 0.30:
            return Decision.GO
        return Decision.REVIEW

    # ── Risques ─────────────────────────────────────────────────

    def _extract_risks(self, p: EratosPayload, risque: float,
                       feasible: bool) -> list[RiskItem]:
        risks: list[RiskItem] = []

        if not feasible:
            risks.append(RiskItem(
                code="RISK_INFEASIBLE",
                label="Parcelle inconstructible selon le DSL réglementaire",
                severity="HIGH",
                source="brick6/DSL",
                detail="Aucune solution ne satisfait les contraintes cumulées.",
            ))

        if p.reasoning:
            for step in p.reasoning.get("reasoning_steps", []):
                if step.get("status") == "defeated":
                    risks.append(RiskItem(
                        code=f"RISK_RULE_{step['rule'].upper()[:20]}",
                        label=f"Règle annulée : {step['rule']}",
                        severity="MEDIUM",
                        source=f"brick3/{step.get('source', '')}",
                        detail=step.get("defeat_reason", ""),
                    ))
            for r in p.reasoning.get("reservations", []):
                risks.append(RiskItem(
                    code="RISK_RESERVATION",
                    label=r[:80],
                    severity="LOW" if risque < 0.4 else "MEDIUM",
                    source="brick3/jurisprudence",
                ))

        if p.predicted_constraints:
            for c in p.predicted_constraints:
                conf_ml = c.get("confidence", 1.0)
                if conf_ml < 0.6:
                    risks.append(RiskItem(
                        code=f"RISK_ML_{c.get('metric','?').upper()}",
                        label=f"Prédiction ML incertaine : {c.get('metric')} = {c.get('predicted_value')}",
                        severity="MEDIUM" if conf_ml < 0.5 else "LOW",
                        source=f"brick4/{c.get('method', 'knn')}",
                        detail=f"confiance ML = {conf_ml:.0%}",
                    ))

        # Dédupliquer par code, garder le premier
        seen: set[str] = set()
        deduped: list[RiskItem] = []
        for r in risks:
            if r.code not in seen:
                seen.add(r.code)
                deduped.append(r)

        # Trier : HIGH > MEDIUM > LOW
        order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        return sorted(deduped, key=lambda r: order.get(r.severity, 9))

    # ── Opportunités ─────────────────────────────────────────────

    def _extract_opportunities(self, p: EratosPayload, constructible: Optional[float],
                                roi_pct: Optional[float]) -> list[OpportunityItem]:
        opps: list[OpportunityItem] = []

        if constructible is not None:
            opps.append(OpportunityItem(
                code="OPP_SURFACE",
                label="Surface de plancher constructible optimisée",
                impact="HIGH",
                metric=f"SBP = {constructible:.0f} m²",
                detail="Valeur maximisée sous toutes les contraintes réglementaires.",
            ))

        if roi_pct is not None:
            impact = "HIGH" if roi_pct > 25 else "MEDIUM" if roi_pct > 10 else "LOW"
            opps.append(OpportunityItem(
                code="OPP_ROI",
                label="Retour sur investissement projeté",
                impact=impact,
                metric=f"ROI = {roi_pct:.1f}%",
            ))

        if p.portfolio:
            rec = p.portfolio.get("recommended", {})
            marge = rec.get("marge_chf")
            if marge and marge > 0:
                opps.append(OpportunityItem(
                    code="OPP_MARGE",
                    label="Marge brute positive",
                    impact="HIGH" if marge > 500_000 else "MEDIUM",
                    metric=f"Marge = {marge:,.0f} CHF",
                ))

        if p.reasoning:
            fd = p.reasoning.get("final_decision", {})
            if fd.get("confidence", 0) >= 0.90:
                opps.append(OpportunityItem(
                    code="OPP_LEGAL_CERTAINTY",
                    label="Certitude juridique maximale",
                    impact="MEDIUM",
                    metric=f"confiance = {fd['confidence']:.0%}",
                    detail="Règle déterministe appliquée sans réserve.",
                ))

        return opps

    # ── Section légale ───────────────────────────────────────────

    def _build_legal(self, p: EratosPayload, conf: float) -> LegalSection:
        active, defeated, reservations = [], [], []
        if p.reasoning:
            for step in p.reasoning.get("reasoning_steps", []):
                if step.get("status") == "active":
                    active.append(f"{step['rule']} ({step.get('source', '')})")
                elif step.get("status") == "defeated":
                    defeated.append(step["rule"])
            reservations = p.reasoning.get("reservations", [])
        return LegalSection(
            confidence_juridique=conf,
            active_rules=active,
            reservations=reservations,
            defeated_rules=defeated,
        )

    # ── Executive summary ────────────────────────────────────────

    def _build_summary(self, decision: Decision, conf: float,
                       constructible: Optional[float], roi: Optional[float],
                       marge: Optional[float], risks: list[RiskItem],
                       opps: list[OpportunityItem]) -> ExecutiveSummary:

        decision_labels = {
            Decision.GO:     "Opportunité validée — procéder à l'acquisition",
            Decision.REVIEW: "Opportunité à approfondir — due diligence requise",
            Decision.NO_GO:  "Parcelle non recommandée — risques bloquants",
        }
        headline = decision_labels[decision]

        lines: list[str] = []
        if constructible is not None:
            lines.append(f"Surface constructible optimisée : {constructible:.0f} m².")
        if roi is not None:
            lines.append(f"ROI projeté : {roi:.1f}%.")
        if marge is not None:
            lines.append(f"Marge brute : {marge:,.0f} CHF.")

        high_risks = [r for r in risks if r.severity == "HIGH"]
        if high_risks:
            lines.append(f"Risques critiques : {', '.join(r.label for r in high_risks[:2])}.")
        elif risks:
            lines.append(f"{len(risks)} risque(s) identifié(s), aucun bloquant.")
        else:
            lines.append("Aucun risque réglementaire majeur identifié.")

        high_opps = [o for o in opps if o.impact == "HIGH"]
        if high_opps:
            lines.append(f"Potentiel principal : {high_opps[0].label} ({high_opps[0].metric}).")

        return ExecutiveSummary(
            decision=decision,
            headline=headline,
            constructible_m2=constructible,
            roi_pct=roi,
            marge_chf=marge,
            confidence=conf,
            summary_lines=lines,
        )

    # ── Action recommandée ───────────────────────────────────────

    def _recommended_action(self, decision: Decision, risks: list[RiskItem],
                             opps: list[OpportunityItem],
                             p: EratosPayload) -> str:
        if decision == Decision.NO_GO:
            high = [r.label for r in risks if r.severity == "HIGH"]
            reason = high[0] if high else "risques bloquants"
            return f"Ne pas poursuivre. Motif : {reason}."

        if decision == Decision.GO:
            action = "Lancer la phase d'acquisition."
            if opps:
                action += f" Prioriser : {opps[0].label}."
            return action

        # REVIEW
        medium_risks = [r.label for r in risks if r.severity == "MEDIUM"]
        if medium_risks:
            return f"Approfondir la due diligence sur : {medium_risks[0]}."
        return "Consulter un juriste spécialisé avant décision d'acquisition."


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class EratosReportingEngine:
    """Point d'entrée unique de la brique 8."""

    def __init__(self):
        self._builder = ReportBuilder()

    def generate(self, payload: EratosPayload) -> InvestorReport:
        """Génère un rapport investisseur depuis un payload Eratos consolidé."""
        return self._builder.build(payload)
