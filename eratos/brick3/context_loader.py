from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from eratos.brick0 import StoredIngestionRun


@dataclass
class ContextEvidence:
    source_type: str
    description: str
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_type": self.source_type,
            "description": self.description,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class MaterializedTerritorialContext:
    parcel_id: str
    source_run_id: str
    facts: dict[str, Any]
    evidence: list[ContextEvidence] = field(default_factory=list)
    confidence: float = 0.0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "parcel_id": self.parcel_id,
            "source_run_id": self.source_run_id,
            "facts": self.facts,
            "confidence": round(self.confidence, 3),
            "evidence": [item.to_dict() for item in self.evidence],
            "warnings": self.warnings,
        }


class TerritorialContextLoader:
    """
    Transforme un run Brick 0 stocké en facts raisonnables pour Brick 3.

    Cette couche reste explicitement heuristique :
    - elle infère le canton depuis les connecteurs exécutés
    - elle déduit un profil réglementaire minimal
    - elle n'invente pas de vérité, elle produit un contexte de travail
      avec preuves et niveau de confiance
    """

    def load_from_stored_run(
        self,
        run: StoredIngestionRun,
        *,
        parcel_id: str = "unknown",
        overrides: Optional[dict[str, Any]] = None,
    ) -> MaterializedTerritorialContext:
        overrides = overrides or {}
        payload = run.payload or {}
        executed_jobs = payload.get("executed_jobs", [])

        evidence: list[ContextEvidence] = []
        warnings: list[str] = []
        texts = [
            f"{job.get('connector_name', '')} {job.get('endpoint', '')}".lower()
            for job in executed_jobs
        ]
        joined = " ".join(texts)

        canton = self._infer_canton(joined)
        if canton:
            evidence.append(ContextEvidence(
                source_type="connector_scope",
                description=f"Canton {canton} inféré depuis les connecteurs exécutés.",
                confidence=0.8,
            ))
        else:
            canton = overrides.get("canton", "*")
            warnings.append("Canton non inféré depuis les connecteurs; fallback appliqué.")

        has_parcel = any(self._matches_any(text, ("cadastre", "parcelle", "mensuration", "parcel")) for text in texts)
        has_zoning = any(self._matches_any(text, ("zone", "plq", "affectation", "zoning", "pga")) for text in texts)
        has_restrictions = any(self._matches_any(text, ("rdppf", "restriction", "legal", "juris", "justice")) for text in texts)

        if has_parcel:
            evidence.append(ContextEvidence(
                source_type="parcel_source",
                description="Sources cadastrales/parcellaires exécutées.",
                confidence=0.75,
            ))
        if has_zoning:
            evidence.append(ContextEvidence(
                source_type="zoning_source",
                description="Sources de zone/planification détectées.",
                confidence=0.7,
            ))
        if has_restrictions:
            evidence.append(ContextEvidence(
                source_type="legal_source",
                description="Sources juridiques / restrictions détectées.",
                confidence=0.68,
            ))

        facts = self._default_facts_for_canton(canton)
        if has_zoning:
            facts.update(self._zoning_defaults_for_canton(canton))
        if canton == "VD":
            facts.setdefault("ius_pga_communal", 0.4)
            facts.setdefault("h_pga_communal", 7.0)
        facts["parcel_id"] = parcel_id

        if not has_parcel:
            warnings.append("Aucune source cadastrale explicite détectée dans le run.")
        if not has_zoning:
            warnings.append("Aucune source de zonage détectée; defaults réglementaires utilisés.")

        facts.update(overrides)

        confidence = min(
            0.95,
            0.35
            + (0.2 if canton != "*" else 0.0)
            + (0.15 if has_parcel else 0.0)
            + (0.15 if has_zoning else 0.0)
            + (0.1 if has_restrictions else 0.0),
        )

        return MaterializedTerritorialContext(
            parcel_id=parcel_id,
            source_run_id=run.run_id,
            facts=facts,
            evidence=evidence,
            confidence=confidence,
            warnings=warnings,
        )

    @staticmethod
    def _matches_any(text: str, needles: tuple[str, ...]) -> bool:
        return any(needle in text for needle in needles)

    @staticmethod
    def _infer_canton(text: str) -> Optional[str]:
        if any(token in text for token in (" genève", "geneve", " ge ", "sitg", "justice.ge.ch", "/ge/")):
            return "GE"
        if any(token in text for token in (" vaud", " vd ", "/vd/", "latc", "zone villa")):
            return "VD"
        return None

    @staticmethod
    def _default_facts_for_canton(canton: str) -> dict[str, Any]:
        if canton == "GE":
            return {
                "canton": "GE",
                "energy_std": "standard",
                "pdcom_densification": False,
                "plq_height_m": None,
                "roof_type": "standard",
                "area_m2": 820,
                "H_proposed_m": 10.0,
            }
        if canton == "VD":
            return {
                "canton": "VD",
                "energy_std": "standard",
                "area_m2": 900,
                "H_proposed_m": 7.0,
            }
        return {"canton": "*", "area_m2": 0}

    @staticmethod
    def _zoning_defaults_for_canton(canton: str) -> dict[str, Any]:
        if canton == "GE":
            return {"zone": "Zone5"}
        if canton == "VD":
            return {"zone": "ZoneVilla"}
        return {}
