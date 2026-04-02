"""Query helpers for canonical territorial objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .store import TerritorialObject, TerritorialObjectStore


@dataclass
class ObjectQuery:
    territory: Optional[str] = None
    object_type: Optional[str] = None
    canton: Optional[str] = None
    zone_code: Optional[str] = None
    source_run_id: Optional[str] = None
    simulation_status: Optional[str] = None
    has_predictions: Optional[bool] = None


@dataclass
class ObjectSummary:
    count: int
    by_territory: dict[str, int] = field(default_factory=dict)
    by_canton: dict[str, int] = field(default_factory=dict)
    by_zone: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "by_territory": self.by_territory,
            "by_canton": self.by_canton,
            "by_zone": self.by_zone,
        }


class TerritorialObjectQueryEngine:
    def __init__(self, store: TerritorialObjectStore):
        self.store = store

    def query(self, query: ObjectQuery | None = None) -> list[TerritorialObject]:
        query = query or ObjectQuery()
        rows = self.store.list_objects(territory=query.territory)
        objects: list[TerritorialObject] = []
        for row in rows:
            obj = self.store.load(row["object_id"])
            if obj is None:
                continue
            if self._matches(obj, query):
                objects.append(obj)
        return sorted(objects, key=lambda item: (item.territory, item.object_id))

    def summarize(self, query: ObjectQuery | None = None) -> ObjectSummary:
        objects = self.query(query)
        by_territory: dict[str, int] = {}
        by_canton: dict[str, int] = {}
        by_zone: dict[str, int] = {}
        for obj in objects:
            by_territory[obj.territory] = by_territory.get(obj.territory, 0) + 1
            canton = str(obj.context_facts.get("canton", ""))
            if canton:
                by_canton[canton] = by_canton.get(canton, 0) + 1
            zone = self._zone_code(obj)
            if zone:
                by_zone[zone] = by_zone.get(zone, 0) + 1
        return ObjectSummary(
            count=len(objects),
            by_territory=dict(sorted(by_territory.items())),
            by_canton=dict(sorted(by_canton.items())),
            by_zone=dict(sorted(by_zone.items())),
        )

    @staticmethod
    def _zone_code(obj: TerritorialObject) -> str:
        if obj.regulatory and obj.regulatory.zone_code:
            return obj.regulatory.zone_code
        return str(obj.context_facts.get("zone", ""))

    def _matches(self, obj: TerritorialObject, query: ObjectQuery) -> bool:
        if query.object_type and obj.object_type != query.object_type:
            return False
        if query.canton and str(obj.context_facts.get("canton")) != query.canton:
            return False
        if query.zone_code and self._zone_code(obj) != query.zone_code:
            return False
        if query.source_run_id and str(obj.source_refs.get("source_run_id")) != query.source_run_id:
            return False
        if query.simulation_status:
            status = ""
            if obj.simulation is not None:
                status = str(obj.simulation.outcomes.get("status", ""))
            if status != query.simulation_status:
                return False
        if query.has_predictions is not None:
            has_predictions = bool(obj.prediction and obj.prediction.scores)
            if has_predictions != query.has_predictions:
                return False
        return True
