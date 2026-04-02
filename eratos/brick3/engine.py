"""
ERATOS — Brique 3: Defeasible Reasoning Engine
Logique non-monotonique sur droit de la construction suisse (GE/VD)

Principe fondamental:
  La logique classique est monotonique: si A → B, ajouter C ne change pas B.
  Le droit est NON-MONOTONIQUE: une règle générale peut être invalidée
  par une exception locale, qui peut elle-même être annulée par la jurisprudence.

  Zone5 → H=10m       (règle générale)
  + PLQ  → H=14m       (exception locale — OVERRIDE #1)
  + Jurisprudence → H=10m  (exception à l'exception — OVERRIDE #2)

Architecture:
  RuleBase     — registre de toutes les règles avec priorité + source
  FactBase     — faits connus sur la parcelle / projet
  Defeater     — relation "règle X est battue par règle Y si condition C"
  Solver       — résolution par chaîne de défaisabilité (Argument Game)
  ProofTree    — trace complète juridiquement défendable

Référence académique:
  Prakken & Sartor (1997) — Argument-based defeasible reasoning
  Governatori et al. (2004) — Defeasible Logic for legal reasoning
  Lam & Governatori (2009) — compliance checking with defeasible logic

Dépendances: pip install networkx
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Callable
from enum import Enum
import networkx as nx
import json

# ════════════════════════════════════════════════════════════════
# TYPES FONDAMENTAUX
# ════════════════════════════════════════════════════════════════

class RuleStatus(Enum):
    ACTIVE     = "active"       # règle s'applique et n'est pas battue
    DEFEATED   = "defeated"     # battue par une règle de priorité supérieure
    BLOCKED    = "blocked"      # condition d'application non remplie
    RESERVED   = "reserved"     # incertitude légale — ne bloque pas mais signale

class RuleType(Enum):
    STRICT       = "strict"       # règle légale pure — 100% certitude
    DEFEASIBLE   = "defeasible"   # règle réfutable par exception
    DEFEATER     = "defeater"     # règle dont le seul rôle est d'annuler une autre
    PRESUMPTION  = "presumption"  # vrai sauf preuve contraire

class Certainty(Enum):
    DETERMINISTIC = 1.00
    HIGH          = 0.92
    MEDIUM        = 0.75
    LOW           = 0.55
    UNCERTAIN     = 0.30

@dataclass
class Conclusion:
    metric: str           # "H_max_m", "IUS", "setback_m", ...
    value: float
    unit: str

@dataclass
class Rule:
    id: str
    label: str
    source: str           # article de loi exact
    rule_type: RuleType
    certainty: Certainty
    priority: int         # résolution conflits: priorité haute = prime
    condition: Callable[[dict], bool]   # prédicat sur FactBase
    conclusion: Callable[[dict], Conclusion]
    defeats: list[str] = field(default_factory=list)  # IDs des règles battues
    notes: str = ""

@dataclass
class Argument:
    """Un argument = une règle appliquée à des faits → une conclusion."""
    rule: Rule
    conclusion: Conclusion
    status: RuleStatus
    defeated_by: Optional[str] = None   # ID de la règle qui bat celle-ci
    defeats: list[str] = field(default_factory=list)

@dataclass
class ProofStep:
    step: int
    rule_id: str
    source: str
    metric: str
    value: float
    unit: str
    status: str
    certainty: float
    defeated_by: str = ""
    defeat_reason: str = ""

@dataclass
class ProofTree:
    query: str
    parcel_id: str
    facts_used: dict
    steps: list[ProofStep] = field(default_factory=list)
    final_value: float = 0.0
    final_unit: str = ""
    final_confidence: float = 0.0
    final_source: str = ""
    reservations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "parcel_id": self.parcel_id,
            "reasoning_steps": [
                {
                    "step": s.step,
                    "rule": s.rule_id,
                    "source": s.source,
                    "conclusion": f"{s.metric} = {s.value} {s.unit}",
                    "status": s.status,
                    "certainty": s.certainty,
                    "defeated_by": s.defeated_by,
                    "defeat_reason": s.defeat_reason,
                }
                for s in self.steps
            ],
            "final_decision": {
                "value": self.final_value,
                "unit": self.final_unit,
                "confidence": self.final_confidence,
                "source": self.final_source,
            },
            "reservations": self.reservations,
        }


# ════════════════════════════════════════════════════════════════
# RULE BASE — Droit de la construction GE/VD
# Encodage manuel Sprint 1 → remplacé par Brique 1 (NLP) en prod
# ════════════════════════════════════════════════════════════════

class RuleBase:
    def __init__(self):
        self._rules: dict[str, Rule] = {}
        self._load_lci_geneve()
        self._load_lci_vaud()
        self._load_jurisprudence()

    def register(self, rule: Rule):
        self._rules[rule.id] = rule

    def get(self, rule_id: str) -> Optional[Rule]:
        return self._rules.get(rule_id)

    def all_rules(self) -> list[Rule]:
        return list(self._rules.values())

    # ── LCI Genève ──────────────────────────────────────────────

    def _load_lci_geneve(self):
        # Hauteur Zone 5
        self.register(Rule(
            id="LCI_GE_Z5_height_base",
            label="Hauteur max Zone 5 (base)",
            source="LCI GE Art.26 al.1",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=10,
            condition=lambda f: f.get("canton") == "GE" and f.get("zone") == "Zone5",
            conclusion=lambda f: Conclusion("H_max_m", 10.0, "m"),
        ))
        # Hauteur Zone 4B
        self.register(Rule(
            id="LCI_GE_Z4B_height_base",
            label="Hauteur max Zone 4B (base)",
            source="LCI GE Art.26 al.2",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=10,
            condition=lambda f: f.get("canton") == "GE" and f.get("zone") == "Zone4B",
            conclusion=lambda f: Conclusion("H_max_m", 11.0, "m"),
        ))
        # IUS Zone 5 base
        self.register(Rule(
            id="LCI_GE_Art59_IUS_base",
            label="IUS base Zone 5",
            source="LCI GE Art.59 al.1",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=10,
            condition=lambda f: f.get("canton") == "GE",
            conclusion=lambda f: Conclusion("IUS", 0.25, "ratio"),
        ))
        # Bonus HPE
        self.register(Rule(
            id="LCI_GE_Art59_IUS_HPE",
            label="IUS bonifié HPE",
            source="LCI GE Art.59 al.4",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=20,
            condition=lambda f: f.get("canton") == "GE" and f.get("energy_std") == "HPE",
            conclusion=lambda f: Conclusion("IUS", 0.275, "ratio"),
            defeats=["LCI_GE_Art59_IUS_base"],
        ))
        # Bonus THPE
        self.register(Rule(
            id="LCI_GE_Art59_IUS_THPE",
            label="IUS bonifié THPE",
            source="LCI GE Art.59 al.4",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=25,
            condition=lambda f: f.get("canton") == "GE" and f.get("energy_std") == "THPE",
            conclusion=lambda f: Conclusion("IUS", 0.30, "ratio"),
            defeats=["LCI_GE_Art59_IUS_base", "LCI_GE_Art59_IUS_HPE"],
        ))
        # PDCom densification
        self.register(Rule(
            id="LCI_GE_Art59_IUS_PDCom",
            label="IUS périmètre densification PDCom",
            source="LCI GE Art.59 al.8",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=30,
            condition=lambda f: (f.get("canton") == "GE"
                                 and f.get("pdcom_densification") == True),
            conclusion=lambda f: Conclusion(
                "IUS",
                0.48 if f.get("energy_std") == "THPE" else 0.44,
                "ratio"
            ),
            defeats=["LCI_GE_Art59_IUS_base",
                     "LCI_GE_Art59_IUS_HPE",
                     "LCI_GE_Art59_IUS_THPE"],
        ))
        # Grande parcelle > 5000m²
        self.register(Rule(
            id="LCI_GE_Art59_IUS_large",
            label="IUS grande parcelle (>5000m²)",
            source="LCI GE Art.59 al.10",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=40,
            condition=lambda f: (f.get("canton") == "GE"
                                 and f.get("area_m2", 0) > 5000),
            conclusion=lambda f: Conclusion(
                "IUS",
                0.60 if f.get("energy_std") == "THPE" else 0.55,
                "ratio"
            ),
            defeats=["LCI_GE_Art59_IUS_base", "LCI_GE_Art59_IUS_HPE",
                     "LCI_GE_Art59_IUS_THPE", "LCI_GE_Art59_IUS_PDCom"],
        ))
        # Recul limite (setback)
        self.register(Rule(
            id="LCI_GE_Art26_setback",
            label="Recul limite parcelle GE",
            source="LCI GE Art.26 al.3",
            rule_type=RuleType.STRICT,
            certainty=Certainty.DETERMINISTIC,
            priority=10,
            condition=lambda f: f.get("canton") == "GE",
            conclusion=lambda f: Conclusion(
                "setback_m",
                max(5.0, f.get("H_proposed_m", 10.0) / 2),
                "m"
            ),
        ))

    # ── LCI Vaud ────────────────────────────────────────────────

    def _load_lci_vaud(self):
        # IUS Vaud — dépend du PGA communal (externe)
        self.register(Rule(
            id="LATC_VD_Art79_IUS_external",
            label="IUS Vaud — défini par PGA communal",
            source="LATC VD Art.79",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=10,
            condition=lambda f: f.get("canton") == "VD",
            conclusion=lambda f: Conclusion(
                "IUS", f.get("ius_pga_communal", 0.4), "ratio"
            ),
        ))
        # Bonus Minergie VD
        self.register(Rule(
            id="LATC_VD_Minergie_bonus",
            label="IUS + 10% Minergie",
            source="LATC VD Art.79 al.3",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=20,
            condition=lambda f: (f.get("canton") == "VD"
                                 and f.get("energy_std") == "Minergie"),
            conclusion=lambda f: Conclusion(
                "IUS",
                round(f.get("ius_pga_communal", 0.4) * 1.10, 3),
                "ratio"
            ),
            defeats=["LATC_VD_Art79_IUS_external"],
        ))
        # Bonus Minergie-P VD — standard supérieur à Minergie (+15%)
        self.register(Rule(
            id="LATC_VD_Minergie_P_bonus",
            label="IUS + 15% Minergie-P",
            source="LATC VD Art.79 al.3",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=25,
            condition=lambda f: (f.get("canton") == "VD"
                                 and f.get("energy_std") in ("Minergie_P", "Minergie-P")),
            conclusion=lambda f: Conclusion(
                "IUS",
                round(f.get("ius_pga_communal", 0.4) * 1.15, 3),
                "ratio"
            ),
            defeats=["LATC_VD_Art79_IUS_external", "LATC_VD_Minergie_bonus"],
        ))
        # Hauteur Vaud — délègue au PGA communal (défaut zone villa: 7m)
        self.register(Rule(
            id="LATC_VD_Art84_height_base",
            label="Hauteur max Vaud — définie par PGA communal",
            source="RLATC VD Art.84",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC,
            priority=10,
            condition=lambda f: f.get("canton") == "VD",
            conclusion=lambda f: Conclusion(
                "H_max_m", f.get("h_pga_communal", 7.0), "m"
            ),
        ))
        # Recul limite Vaud — H/3 (différent de GE qui applique H/2)
        self.register(Rule(
            id="LATC_VD_setback",
            label="Recul limite parcelle Vaud (H/3)",
            source="RLATC VD Art.83",
            rule_type=RuleType.STRICT,
            certainty=Certainty.DETERMINISTIC,
            priority=10,
            condition=lambda f: f.get("canton") == "VD",
            conclusion=lambda f: Conclusion(
                "setback_m",
                max(4.0, f.get("H_proposed_m", 7.0) / 3),
                "m"
            ),
        ))

    # ── Jurisprudence ────────────────────────────────────────────

    def _load_jurisprudence(self):
        # PLQ override hauteur (lex specialis)
        self.register(Rule(
            id="PLQ_height_override",
            label="PLQ prime sur zone — lex specialis",
            source="PLQ approuvé Conseil d'État GE",
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.HIGH,
            priority=50,
            condition=lambda f: f.get("plq_height_m") is not None,
            conclusion=lambda f: Conclusion("H_max_m", f["plq_height_m"], "m"),
            defeats=["LCI_GE_Z5_height_base", "LCI_GE_Z4B_height_base"],
        ))
        # Jurisprudence terrasse — annule le PLQ si terrasse toiture
        self.register(Rule(
            id="ATA_2019_roof_terrace_defeater",
            label="Jurisprudence — dérogation nulle si terrasse toiture",
            source="ATA/2019/00832 — confirmé TF 1C_451/2019",
            rule_type=RuleType.DEFEATER,
            certainty=Certainty.HIGH,
            priority=80,
            condition=lambda f: (f.get("plq_height_m") is not None
                                 and f.get("roof_type") == "terrasse"),
            conclusion=lambda f: Conclusion(
                "H_max_m",
                {"Zone5": 10.0, "Zone4B": 11.0, "Zone3": 14.0}.get(
                    f.get("zone", "Zone5"), 10.0),
                "m"
            ),
            defeats=["PLQ_height_override"],
            notes="Exception à l'exception: le PLQ ne peut déroger si terrasse en toiture."
        ))
        # Réserve: notion 'harmonie du quartier' (vague)
        self.register(Rule(
            id="LCI_GE_harmonie_quartier_reservation",
            label="Réserve: harmonie du quartier (notion vague)",
            source="LCI GE Art.15",
            rule_type=RuleType.PRESUMPTION,
            certainty=Certainty.UNCERTAIN,
            priority=0,
            condition=lambda f: f.get("canton") == "GE",
            conclusion=lambda f: Conclusion("harmonie_quartier", 0.0, "flag"),
            notes="Concept subjectif — quantification impossible. Risque juridique résiduel."
        ))


# ════════════════════════════════════════════════════════════════
# DEFEASIBLE SOLVER — Argument Game
# ════════════════════════════════════════════════════════════════

class DefeasibleSolver:
    """
    Implémentation simplifiée d'un Argument Game (Prakken & Sartor 1997).

    Algorithme:
      1. Collecter toutes les règles dont la condition est vraie (arguments actifs)
      2. Construire le graphe de défaite (qui bat qui)
      3. Résoudre par propagation: un argument est "out" si au moins un
         de ses batteurs est "in" (et non lui-même battu)
      4. L'argument "in" de plus haute priorité sur la métrique requise
         est la conclusion finale
    """

    def __init__(self, rule_base: RuleBase):
        self.rb = rule_base

    def solve(self, query_metric: str, facts: dict,
              parcel_id: str = "unknown") -> ProofTree:

        tree = ProofTree(
            query=query_metric,
            parcel_id=parcel_id,
            facts_used={k: v for k, v in facts.items()
                        if not callable(v)}
        )

        # ── 1. Arguments applicables ────────────────────────────
        applicable: dict[str, Argument] = {}
        for rule in self.rb.all_rules():
            if rule.condition(facts):
                concl = rule.conclusion(facts)
                # Ne garder que les règles pertinentes pour la métrique
                # + les DEFEATER (leur conclusion peut avoir une métrique diff.)
                if concl.metric == query_metric or rule.rule_type == RuleType.DEFEATER:
                    applicable[rule.id] = Argument(
                        rule=rule,
                        conclusion=concl,
                        status=RuleStatus.ACTIVE,
                    )

        if not applicable:
            tree.reservations.append(
                f"Aucune règle applicable pour {query_metric} avec ces faits."
            )
            return tree

        # ── 2. Graphe de défaite ─────────────────────────────────
        # Un nœud par argument; arc A→B signifie "A bat B"
        defeat_graph = nx.DiGraph()
        for aid, arg in applicable.items():
            defeat_graph.add_node(aid)
        for aid, arg in applicable.items():
            for defeated_id in arg.rule.defeats:
                if defeated_id in applicable:
                    defeat_graph.add_edge(aid, defeated_id,
                                          reason=f"{arg.rule.label} prime sur {defeated_id}")

        # ── 3. Résolution statuts (Grounded Semantics simplifiée) ─
        # Itérer jusqu'à stabilité
        statuses: dict[str, RuleStatus] = {
            aid: RuleStatus.ACTIVE for aid in applicable
        }
        changed = True
        while changed:
            changed = False
            for aid in applicable:
                # Un argument est DEFEATED si au moins un de ses batteurs
                # est ACTIVE (et non lui-même defeated)
                defeated_by_ids = list(defeat_graph.predecessors(aid))
                for beater_id in defeated_by_ids:
                    if statuses.get(beater_id) == RuleStatus.ACTIVE:
                        if statuses[aid] != RuleStatus.DEFEATED:
                            statuses[aid] = RuleStatus.DEFEATED
                            applicable[aid].status = RuleStatus.DEFEATED
                            applicable[aid].defeated_by = beater_id
                            changed = True

        # ── 4. Construire le ProofTree (ordre chronologique) ─────
        # Trier par priorité croissante pour raconter la chaîne
        ordered = sorted(
            applicable.values(),
            key=lambda a: a.rule.priority
        )
        step_num = 0
        for arg in ordered:
            if arg.conclusion.metric != query_metric:
                continue  # DEFEATER pur — apparaît via son effet
            step_num += 1
            defeat_reason = ""
            if arg.status == RuleStatus.DEFEATED and arg.defeated_by:
                beater = applicable.get(arg.defeated_by)
                if beater:
                    edge_data = defeat_graph.get_edge_data(
                        arg.defeated_by, arg.rule.id, {}
                    )
                    defeat_reason = edge_data.get("reason", beater.rule.label)
            tree.steps.append(ProofStep(
                step=step_num,
                rule_id=arg.rule.id,
                source=arg.rule.source,
                metric=arg.conclusion.metric,
                value=arg.conclusion.value,
                unit=arg.conclusion.unit,
                status=arg.status.value,
                certainty=arg.rule.certainty.value,
                defeated_by=arg.defeated_by or "",
                defeat_reason=defeat_reason,
            ))

        # Ajouter les DEFEATER actifs dans les réservations
        for arg in ordered:
            if arg.rule.rule_type == RuleType.DEFEATER and arg.status == RuleStatus.ACTIVE:
                tree.reservations.append(
                    f"[DEFEATER actif] {arg.rule.label} — {arg.rule.source}: "
                    f"{arg.rule.notes}"
                )
        # Réserves probabilistes
        for rule in self.rb.all_rules():
            if (rule.rule_type == RuleType.PRESUMPTION
                    and rule.condition(facts)
                    and rule.certainty == Certainty.UNCERTAIN):
                tree.reservations.append(
                    f"[RÉSERVE] {rule.label} ({rule.source}): {rule.notes}"
                )

        # ── 5. Conclusion finale ─────────────────────────────────
        active_args = [
            a for a in applicable.values()
            if a.status == RuleStatus.ACTIVE
            and a.conclusion.metric == query_metric
        ]
        if active_args:
            winner = max(active_args, key=lambda a: a.rule.priority)
            tree.final_value    = winner.conclusion.value
            tree.final_unit     = winner.conclusion.unit
            tree.final_confidence = winner.rule.certainty.value
            tree.final_source   = winner.rule.source

        return tree


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class EratosReasoningEngine:
    """
    Point d'entrée unique du moteur de raisonnement.
    Accepte un FactBase (dict) et répond à n'importe quelle
    requête juridique avec un ProofTree complet.
    """

    def __init__(self):
        self.rule_base = RuleBase()
        self.solver    = DefeasibleSolver(self.rule_base)

    def query(self, metric: str, facts: dict,
              parcel_id: str = "unknown") -> dict:
        """Retourne un ProofTree sérialisé en dict JSON."""
        tree = self.solver.solve(metric, facts, parcel_id)
        return tree.to_dict()

    def full_report(self, facts: dict, parcel_id: str = "unknown") -> dict:
        """Lance toutes les requêtes pertinentes et consolide."""
        metrics = ["H_max_m", "IUS", "setback_m"]
        report = {"parcel_id": parcel_id, "facts": facts, "queries": {}}
        for m in metrics:
            report["queries"][m] = self.query(m, facts, parcel_id)
        return report


# ════════════════════════════════════════════════════════════════
# DEMO — Parcelle CH976380396516
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":

    engine = EratosReasoningEngine()

    # ── Cas 1: Zone5 GE, THPE, PDCom densification ──────────────
    facts_ge = {
        "parcel_id":          "CH976380396516",
        "canton":             "GE",
        "zone":               "Zone5",
        "area_m2":            820,
        "energy_std":         "THPE",
        "pdcom_densification": True,
        "plq_height_m":       None,
        "roof_type":          "standard",
        "H_proposed_m":       10.0,
    }

    print("\n" + "═"*65)
    print("  ERATOS — Brique 3: Defeasible Reasoning Engine")
    print("  Parcelle CH976380396516 | Genève Zone5 | THPE | PDCom")
    print("═"*65)

    report = engine.full_report(facts_ge, parcel_id="CH976380396516")
    for metric, proof in report["queries"].items():
        print(f"\n── QUERY: {metric} ──")
        for s in proof["reasoning_steps"]:
            icon = "✓" if s["status"] == "active" else "✗"
            print(f"  [{s['step']}] {icon} {s['source']}")
            print(f"      → {s['conclusion']} (certitude: {s['certainty']})")
            if s["defeated_by"]:
                print(f"      ⚡ battu par: {s['defeat_reason']}")
        fd = proof["final_decision"]
        print(f"\n  DÉCISION FINALE: {fd['value']} {fd['unit']}")
        print(f"  Confiance: {fd['confidence']} | Source: {fd['source']}")
        if proof["reservations"]:
            print(f"  ⚠ Réserves:")
            for r in proof["reservations"]:
                print(f"    • {r}")

    # ── Cas 2: PLQ override + terrasse (non-monotonique pur) ─────
    print("\n" + "═"*65)
    print("  Cas 2: PLQ 14m + terrasse toiture → jurisprudence ATA/2019")
    print("═"*65)
    facts_plq = {**facts_ge,
                 "plq_height_m": 14.0,
                 "roof_type": "terrasse"}

    proof_h = engine.query("H_max_m", facts_plq, "CH976380396516")
    for s in proof_h["reasoning_steps"]:
        icon = "✓" if s["status"] == "active" else "✗"
        print(f"  [{s['step']}] {icon} {s['source']} → {s['conclusion']}")
        if s["defeated_by"]:
            print(f"      ⚡ {s['defeat_reason']}")
    fd = proof_h["final_decision"]
    print(f"\n  DÉCISION FINALE: {fd['value']} {fd['unit']} "
          f"(confiance: {fd['confidence']})")
    for r in proof_h["reservations"]:
        print(f"  ⚠ {r}")

    # Export JSON
    with open("eratos_brick3_proof.json", "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print("\n  → eratos_brick3_proof.json exporté")

