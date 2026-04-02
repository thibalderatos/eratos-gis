from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import date
from typing import Optional

from eratos.brick3.engine import (
    Conclusion,
    DefeasibleSolver,
    EratosReasoningEngine,
    Rule,
    RuleBase,
)


LAW_REVISION_DATE = date(2022, 1, 1)
ATA_2019_PUBLICATION_DATE = date(2019, 1, 1)


class TemporalRuleBase(RuleBase):
    """Rule base that adapts selected rules to the dossier deposit date."""

    def __init__(self, deposit_date: Optional[date]):
        self.deposit_date = deposit_date
        super().__init__()

    def _load_lci_geneve(self):
        super()._load_lci_geneve()

        base_rule = self.get("LCI_GE_Art59_IUS_base")
        if base_rule is not None:
            old_rule = replace(
                base_rule,
                id="LCI_GE_Art59_IUS_base_legacy",
                label="IUS base Zone 5 (avant révision 2022)",
                source="LCI GE Art.59 al.1 (version avant 2022)",
                priority=11,
                condition=lambda f, d=self.deposit_date: (
                    f.get("canton") == "GE"
                    and d is not None
                    and d < LAW_REVISION_DATE
                ),
                conclusion=lambda f: Conclusion("IUS", 0.20, "ratio"),
                defeats=["LCI_GE_Art59_IUS_base"],
                notes="Application temporelle de la version antérieure à 2022.",
            )
            self.register(old_rule)

    def _load_jurisprudence(self):
        super()._load_jurisprudence()

        defeater = self.get("ATA_2019_roof_terrace_defeater")
        if defeater is not None:
            original_condition = defeater.condition
            defeater.condition = lambda f, oc=original_condition, d=self.deposit_date: (
                oc(f)
                and d is not None
                and d >= ATA_2019_PUBLICATION_DATE
            )


class EratosTemporalEngine:
    """Temporal wrapper around the defeasible reasoning engine."""

    def __init__(self):
        self.base_engine = EratosReasoningEngine()

    def _build_solver(self, deposit_date: Optional[date]) -> DefeasibleSolver:
        return DefeasibleSolver(TemporalRuleBase(deposit_date))

    def query(
        self,
        metric: str,
        facts: dict,
        deposit_date: Optional[date] = None,
        parcel_id: str = "unknown",
    ) -> dict:
        facts_with_time = deepcopy(facts)
        if deposit_date is not None:
            facts_with_time["deposit_date"] = deposit_date.isoformat()

        tree = self._build_solver(deposit_date).solve(metric, facts_with_time, parcel_id)
        if deposit_date is not None:
            tree.reservations.append(f"[TEMPOREL] Dossier apprécié au {deposit_date.isoformat()}.")
        return tree.to_dict()

    def full_report(
        self,
        facts: dict,
        deposit_date: Optional[date] = None,
        parcel_id: str = "unknown",
    ) -> dict:
        metrics = ["H_max_m", "IUS", "setback_m"]
        report = {
            "parcel_id": parcel_id,
            "facts": deepcopy(facts),
            "deposit_date": deposit_date.isoformat() if deposit_date else None,
            "queries": {},
        }
        for metric in metrics:
            report["queries"][metric] = self.query(
                metric,
                facts,
                deposit_date=deposit_date,
                parcel_id=parcel_id,
            )
        return report

