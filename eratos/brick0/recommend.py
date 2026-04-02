from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .catalog import SourceConnector, SwissSourceCatalog


@dataclass
class SourceRecommendation:
    connector: SourceConnector
    score: int
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "reasons": self.reasons,
            "connector": self.connector.to_dict(),
        }


class SourceRecommendationEngine:
    """
    Recommande les connecteurs les plus utiles pour un cas d'usage Eratos.

    Le but n'est pas de télécharger tout le catalogue en même temps, mais de
    prioriser automatiquement les services à interroger pour une parcelle,
    un moteur de contraintes ou une analyse réglementaire.
    """

    def __init__(self, catalog: SwissSourceCatalog):
        self.catalog = catalog

    def recommend(
        self,
        *,
        territory: str = "",
        use_case: str = "parcel",
        include_legal: bool = True,
        include_maps: bool = True,
        limit: int = 20,
    ) -> list[SourceRecommendation]:
        pool: list[SourceConnector] = []
        if include_maps:
            pool.extend(self.catalog.map_connectors())
        if include_legal:
            pool.extend(self.catalog.legal_connectors())

        deduped: dict[tuple[str, str], SourceConnector] = {}
        for connector in pool:
            key = (connector.name, connector.endpoint)
            existing = deduped.get(key)
            if existing is None or connector.priority > existing.priority:
                deduped[key] = connector

        recommendations: list[SourceRecommendation] = []
        for connector in deduped.values():
            score, reasons = self._score_connector(
                connector,
                territory=territory,
                use_case=use_case,
            )
            if score > 0:
                recommendations.append(
                    SourceRecommendation(connector=connector, score=score, reasons=reasons)
                )

        recommendations.sort(
            key=lambda item: (-item.score, -item.connector.priority, item.connector.name)
        )
        return recommendations[:limit]

    def _score_connector(
        self,
        connector: SourceConnector,
        *,
        territory: str,
        use_case: str,
    ) -> tuple[int, list[str]]:
        territory_upper = territory.upper()
        text_blob = " ".join(
            [
                connector.name,
                connector.sheet_name,
                connector.level,
                connector.compiler_role,
                connector.connector_kind,
                " ".join(connector.tags),
                connector.notes,
            ]
        ).lower()

        score = connector.priority
        reasons = [f"base_priority={connector.priority}"]

        if use_case == connector.compiler_role:
            score += 45
            reasons.append(f"role_match={use_case}")
        elif use_case in connector.tags:
            score += 25
            reasons.append(f"tag_match={use_case}")
        elif use_case == "legal" and connector.connector_kind == "legal_corpus":
            score += 30
            reasons.append("legal_connector")
        elif use_case == "maps" and connector.connector_kind in {
            "arcgis",
            "wfs",
            "wms",
            "wmts",
            "stac",
            "tiles_3d",
        }:
            score += 30
            reasons.append("map_connector")

        if territory_upper:
            canton_needles = {
                "GE": [" ge ", "genève", "geneve", "sitg", "justice.ge.ch", "canton ge"],
                "VD": [" vd ", "vaud", "asit", "latc", "canton vd"],
                "CH": ["fédéral", "federal", "suisse", "swisstopo", "fedlex"],
            }.get(territory_upper, [territory.lower()])

            padded_blob = f" {text_blob} "
            if any(needle in padded_blob for needle in canton_needles):
                score += 20
                reasons.append(f"territory_match={territory_upper}")
            elif any(token in padded_blob for token in (" fédéral ", " federal ", " suisse ", " swisstopo ", " fedlex ")):
                score += 10
                reasons.append(f"territory_match={territory_upper}:federal")

        if connector.connector_kind == "arcgis":
            score += 8
            reasons.append("arcgis_bonus")
        elif connector.connector_kind == "wfs":
            score += 6
            reasons.append("wfs_bonus")
        elif connector.connector_kind == "legal_corpus":
            score += 6
            reasons.append("legal_bonus")

        if connector.connector_kind == "legal_corpus" and use_case not in {
            "legal",
            "legal_text",
            "jurisprudence",
        }:
            score -= 20
            reasons.append("non_primary_legal_penalty")

        return score, reasons
