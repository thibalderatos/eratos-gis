"""
ERATOS — Brique 9: ChangeAlert / Monitoring / Impact Analysis

Surveille des événements de changement réglementaire ou graphe,
détermine quelles parcelles/scénarios sont impactés, et produit
des alertes déterministes exploitables par le produit.

Architecture:
  ChangeEvent       — un événement entrant (nouvelle règle, PLQ, graphe, etc.)
  WatchedObject     — une parcelle ou scénario sous surveillance
  ChangeAlert       — une alerte produite pour un objet impacté
  ImpactAssessment  — agrégat de toutes les alertes pour un événement
  ImpactAnalyzer    — moteur de détection d'impact
  ChangeAlertEngine — point d'entrée public

Modèle d'impact:
  HIGH   — règle STRICT modifiée, ou PLQ sur zone directe, ou graphe principal
  MEDIUM — règle DEFEASIBLE modifiée, ou voisinage indirect
  LOW    — présomption, réserve, ou métadonnée mise à jour

Déduplication:
  Une alerte est identifiée par (event_id, object_id, rule_id).
  Les doublons exacts sont supprimés; le plus sévère est gardé.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ════════════════════════════════════════════════════════════════
# TYPES FONDAMENTAUX
# ════════════════════════════════════════════════════════════════

class EventType(Enum):
    NEW_RULE      = "new_rule"       # nouvelle règle ajoutée au RuleBase
    RULE_MODIFIED = "rule_modified"  # règle existante modifiée (priorité, condition)
    RULE_REMOVED  = "rule_removed"   # règle supprimée
    GRAPH_UPDATE  = "graph_update"   # mise à jour du Knowledge Graph (brick2)
    PLQ_RECEIVED  = "plq_received"   # nouveau PLQ reçu / approuvé
    JURISPRUDENCE = "jurisprudence"  # nouvelle jurisprudence publiée


class RuleKind(Enum):
    STRICT       = "strict"
    DEFEASIBLE   = "defeasible"
    DEFEATER     = "defeater"
    PRESUMPTION  = "presumption"


class Severity(Enum):
    HIGH   = "HIGH"
    MEDIUM = "MEDIUM"
    LOW    = "LOW"

    def __lt__(self, other: "Severity") -> bool:
        order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
        return order[self] < order[other]


# ════════════════════════════════════════════════════════════════
# EVENT D'ENTRÉE
# ════════════════════════════════════════════════════════════════

@dataclass
class ChangeEvent:
    """Un événement de changement à analyser."""
    event_id: str
    event_type: EventType

    # Identifiant de la règle ou du nœud graphe concerné
    rule_id: Optional[str] = None
    rule_kind: Optional[RuleKind] = None

    # Cantons / zones / métriques affectés
    affected_cantons: list[str] = field(default_factory=list)   # ["GE", "VD"]
    affected_zones: list[str] = field(default_factory=list)     # ["Zone5", "Zone4B"]
    affected_metrics: list[str] = field(default_factory=list)   # ["H_max_m", "IUS"]

    # Pour PLQ / graphe : parcelles directement nommées
    named_parcels: list[str] = field(default_factory=list)

    # Pour graphe : nœuds/relations modifiés
    graph_nodes: list[str] = field(default_factory=list)

    description: str = ""
    source: str = ""       # "LCI GE Art.26 al.1", "ATA/2025/...", etc.


# ════════════════════════════════════════════════════════════════
# OBJET SOUS SURVEILLANCE
# ════════════════════════════════════════════════════════════════

@dataclass
class WatchedObject:
    """Une parcelle ou un scénario sous surveillance."""
    object_id: str          # EGRID ou ID scénario
    object_type: str        # "parcel" | "scenario"
    label: str = ""

    # Attributs de la parcelle — utilisés pour le matching d'impact
    canton: Optional[str] = None
    zone: Optional[str] = None
    metrics_used: list[str] = field(default_factory=list)  # ["H_max_m", "IUS"]
    active_rules: list[str] = field(default_factory=list)  # IDs des règles actives
    graph_nodes: list[str] = field(default_factory=list)   # nœuds graphe liés


# ════════════════════════════════════════════════════════════════
# ALERTE
# ════════════════════════════════════════════════════════════════

@dataclass
class ChangeAlert:
    """Une alerte produite pour un objet impacté par un événement."""
    alert_id: str            # hash déterministe (event_id, object_id, rule_id)
    event_id: str
    object_id: str
    object_label: str
    severity: Severity
    reason: str              # explication lisible
    rule_id: Optional[str]
    event_type: EventType
    affected_metrics: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "event_id": self.event_id,
            "object_id": self.object_id,
            "object_label": self.object_label,
            "severity": self.severity.value,
            "reason": self.reason,
            "rule_id": self.rule_id,
            "event_type": self.event_type.value,
            "affected_metrics": self.affected_metrics,
        }


# ════════════════════════════════════════════════════════════════
# RÉSULTAT AGRÉGÉ
# ════════════════════════════════════════════════════════════════

@dataclass
class ImpactAssessment:
    """Agrégat de toutes les alertes produites pour un ou plusieurs événements."""
    alerts: list[ChangeAlert]              # triées severity HIGH > MEDIUM > LOW, puis object_id
    impacted_object_ids: list[str]         # dédupliqués, triés
    summary: str                           # 1 ligne synthèse

    def to_dict(self) -> dict:
        return {
            "summary": self.summary,
            "total_alerts": len(self.alerts),
            "impacted_objects": self.impacted_object_ids,
            "alerts": [a.to_dict() for a in self.alerts],
        }

    def by_severity(self, severity: Severity) -> list[ChangeAlert]:
        return [a for a in self.alerts if a.severity == severity]


# ════════════════════════════════════════════════════════════════
# MOTEUR D'ANALYSE D'IMPACT
# ════════════════════════════════════════════════════════════════

class ImpactAnalyzer:
    """
    Détermine quels objets sont impactés par un ChangeEvent.

    Logique de matching :
      1. PLQ_RECEIVED      → parcelles nommées directement (HIGH)
                             + même zone (MEDIUM)
      2. NEW_RULE /
         RULE_MODIFIED /
         RULE_REMOVED      → objets utilisant la règle (HIGH si STRICT, MEDIUM si DEFEASIBLE)
                             + même canton + même métrique (MEDIUM)
                             + même canton uniquement (LOW)
      3. GRAPH_UPDATE      → objets partageant un nœud graphe (HIGH)
                             + même canton (LOW)
      4. JURISPRUDENCE     → même canton + même métrique (MEDIUM)
                             + même canton (LOW)
    """

    def analyze(
        self,
        event: ChangeEvent,
        watched: list[WatchedObject],
    ) -> ImpactAssessment:
        raw_alerts: list[ChangeAlert] = []

        for obj in watched:
            alert = self._assess_object(event, obj)
            if alert is not None:
                raw_alerts.append(alert)

        deduped   = self._deduplicate(raw_alerts)
        sorted_alerts = self._sort(deduped)
        impacted  = sorted(set(a.object_id for a in sorted_alerts))
        summary   = self._summarize(event, sorted_alerts)

        return ImpactAssessment(
            alerts=sorted_alerts,
            impacted_object_ids=impacted,
            summary=summary,
        )

    # ── Évaluation par objet ─────────────────────────────────────

    def _assess_object(
        self, event: ChangeEvent, obj: WatchedObject
    ) -> Optional[ChangeAlert]:

        severity, reason = None, ""

        if event.event_type == EventType.PLQ_RECEIVED:
            severity, reason = self._match_plq(event, obj)

        elif event.event_type in (
            EventType.NEW_RULE, EventType.RULE_MODIFIED, EventType.RULE_REMOVED
        ):
            severity, reason = self._match_rule(event, obj)

        elif event.event_type == EventType.GRAPH_UPDATE:
            severity, reason = self._match_graph(event, obj)

        elif event.event_type == EventType.JURISPRUDENCE:
            severity, reason = self._match_jurisprudence(event, obj)

        if severity is None:
            return None

        return ChangeAlert(
            alert_id=self._make_id(event.event_id, obj.object_id, event.rule_id),
            event_id=event.event_id,
            object_id=obj.object_id,
            object_label=obj.label or obj.object_id,
            severity=severity,
            reason=reason,
            rule_id=event.rule_id,
            event_type=event.event_type,
            affected_metrics=list(
                set(event.affected_metrics) & set(obj.metrics_used)
            ) or event.affected_metrics,
        )

    # ── Matchers par type d'événement ────────────────────────────

    def _match_plq(
        self, event: ChangeEvent, obj: WatchedObject
    ) -> tuple[Optional[Severity], str]:
        # Parcelle nommée directement
        if obj.object_id in event.named_parcels:
            return Severity.HIGH, (
                f"PLQ '{event.rule_id or event.source}' s'applique directement "
                f"à la parcelle {obj.object_id}."
            )
        # Même zone
        if obj.zone and event.affected_zones and obj.zone in event.affected_zones:
            return Severity.MEDIUM, (
                f"PLQ '{event.rule_id or event.source}' couvre la zone {obj.zone} "
                f"de la parcelle {obj.object_id}."
            )
        # Même canton
        if obj.canton and event.affected_cantons and obj.canton in event.affected_cantons:
            return Severity.LOW, (
                f"PLQ '{event.rule_id or event.source}' émis dans le canton {obj.canton} "
                f"— impact indirect possible."
            )
        return None, ""

    def _match_rule(
        self, event: ChangeEvent, obj: WatchedObject
    ) -> tuple[Optional[Severity], str]:
        verb = {
            EventType.NEW_RULE:      "ajoutée",
            EventType.RULE_MODIFIED: "modifiée",
            EventType.RULE_REMOVED:  "supprimée",
        }.get(event.event_type, "changée")

        # Règle directement active sur l'objet
        if event.rule_id and event.rule_id in obj.active_rules:
            sev = (
                Severity.HIGH
                if event.rule_kind in (RuleKind.STRICT, RuleKind.DEFEATER)
                else Severity.MEDIUM
            )
            return sev, (
                f"Règle '{event.rule_id}' {verb} — elle est active "
                f"sur la parcelle {obj.object_id}."
            )

        # Même canton + même métrique
        canton_match  = (
            obj.canton and event.affected_cantons
            and obj.canton in event.affected_cantons
        )
        metric_match  = bool(
            set(event.affected_metrics) & set(obj.metrics_used)
        )
        zone_match    = (
            obj.zone and event.affected_zones
            and obj.zone in event.affected_zones
        )

        if canton_match and metric_match:
            sev = Severity.HIGH if zone_match else Severity.MEDIUM
            metrics_str = ", ".join(set(event.affected_metrics) & set(obj.metrics_used))
            return sev, (
                f"Règle '{event.rule_id}' {verb} — affecte la métrique "
                f"{metrics_str} pour le canton {obj.canton}"
                + (f", zone {obj.zone}" if zone_match else "") + "."
            )

        # Canton seul
        if canton_match:
            return Severity.LOW, (
                f"Règle '{event.rule_id}' {verb} dans le canton {obj.canton} "
                f"— impact indirect à vérifier."
            )

        return None, ""

    def _match_graph(
        self, event: ChangeEvent, obj: WatchedObject
    ) -> tuple[Optional[Severity], str]:
        shared = set(event.graph_nodes) & set(obj.graph_nodes)
        if shared:
            return Severity.HIGH, (
                f"Mise à jour graphe — nœuds partagés avec {obj.object_id} : "
                f"{', '.join(sorted(shared))}."
            )
        if obj.canton and event.affected_cantons and obj.canton in event.affected_cantons:
            return Severity.LOW, (
                f"Mise à jour graphe dans le canton {obj.canton} "
                f"— impact indirect possible sur {obj.object_id}."
            )
        return None, ""

    def _match_jurisprudence(
        self, event: ChangeEvent, obj: WatchedObject
    ) -> tuple[Optional[Severity], str]:
        canton_match = (
            obj.canton and event.affected_cantons
            and obj.canton in event.affected_cantons
        )
        metric_match = bool(set(event.affected_metrics) & set(obj.metrics_used))

        if canton_match and metric_match:
            metrics_str = ", ".join(set(event.affected_metrics) & set(obj.metrics_used))
            return Severity.MEDIUM, (
                f"Nouvelle jurisprudence ({event.source}) affecte "
                f"{metrics_str} pour le canton {obj.canton}."
            )
        if canton_match:
            return Severity.LOW, (
                f"Nouvelle jurisprudence ({event.source}) dans le canton {obj.canton} "
                f"— surveillance recommandée."
            )
        return None, ""

    # ── Utilitaires ──────────────────────────────────────────────

    @staticmethod
    def _make_id(event_id: str, object_id: str, rule_id: Optional[str]) -> str:
        key = f"{event_id}|{object_id}|{rule_id or ''}"
        return hashlib.sha1(key.encode()).hexdigest()[:12]

    @staticmethod
    def _deduplicate(alerts: list[ChangeAlert]) -> list[ChangeAlert]:
        """Garde une seule alerte par alert_id; en cas de doublon, garde le plus sévère."""
        best: dict[str, ChangeAlert] = {}
        sev_order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
        for alert in alerts:
            existing = best.get(alert.alert_id)
            if existing is None or sev_order[alert.severity] < sev_order[existing.severity]:
                best[alert.alert_id] = alert
        return list(best.values())

    @staticmethod
    def _sort(alerts: list[ChangeAlert]) -> list[ChangeAlert]:
        sev_order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
        return sorted(alerts, key=lambda a: (sev_order[a.severity], a.object_id))

    @staticmethod
    def _summarize(event: ChangeEvent, alerts: list[ChangeAlert]) -> str:
        if not alerts:
            return f"Événement '{event.event_id}' : aucun objet surveillé impacté."
        high   = sum(1 for a in alerts if a.severity == Severity.HIGH)
        medium = sum(1 for a in alerts if a.severity == Severity.MEDIUM)
        low    = sum(1 for a in alerts if a.severity == Severity.LOW)
        parts  = []
        if high:
            parts.append(f"{high} HIGH")
        if medium:
            parts.append(f"{medium} MEDIUM")
        if low:
            parts.append(f"{low} LOW")
        n_obj = len(set(a.object_id for a in alerts))
        return (
            f"Événement '{event.event_id}' [{event.event_type.value}] : "
            f"{len(alerts)} alerte(s) sur {n_obj} objet(s) — "
            + ", ".join(parts) + "."
        )


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class ChangeAlertEngine:
    """Point d'entrée unique de la brique 9."""

    def __init__(self):
        self._analyzer = ImpactAnalyzer()

    def assess(
        self,
        event: ChangeEvent,
        watched: list[WatchedObject],
    ) -> ImpactAssessment:
        """Analyse l'impact d'un événement sur une liste d'objets surveillés."""
        return self._analyzer.analyze(event, watched)

    def assess_batch(
        self,
        events: list[ChangeEvent],
        watched: list[WatchedObject],
    ) -> ImpactAssessment:
        """Analyse plusieurs événements et agrège les alertes (dédupliquées)."""
        all_alerts: list[ChangeAlert] = []
        for event in events:
            result = self._analyzer.analyze(event, watched)
            all_alerts.extend(result.alerts)

        deduped = ImpactAnalyzer._deduplicate(all_alerts)
        sorted_alerts = ImpactAnalyzer._sort(deduped)
        impacted = sorted(set(a.object_id for a in sorted_alerts))

        if not events:
            summary = "Aucun événement."
        else:
            n_ev = len(events)
            n_obj = len(impacted)
            summary = (
                f"{n_ev} événement(s) traité(s) — "
                f"{len(sorted_alerts)} alerte(s) sur {n_obj} objet(s)."
            )

        return ImpactAssessment(
            alerts=sorted_alerts,
            impacted_object_ids=impacted,
            summary=summary,
        )
