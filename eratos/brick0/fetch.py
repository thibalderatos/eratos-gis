from __future__ import annotations

from typing import Any, Optional

import requests
from pydantic import BaseModel, ConfigDict, Field


class ParcelGeometryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    egrid: str
    geom: Optional[dict[str, Any]] = None
    raw: dict[str, Any] = Field(default_factory=dict)


class OerebRestrictionsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    egrid: str
    restrictions: dict[str, Any] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)


class RegBLBuildingsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    egrid: str
    buildings: list[dict[str, Any]] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class SwissGeoDataFetcher:
    """Thin clients around official Swiss geodata endpoints."""

    GEO_ADMIN_IDENTIFY_URL = "https://api3.geo.admin.ch/rest/services/api/MapServer/identify"
    GEO_ADMIN_SEARCH_URL = "https://api3.geo.admin.ch/rest/services/api/SearchServer"
    OEREB_URL = "https://oereb.geo.admin.ch/api/v1/extract/reduced/json/geometry"
    REG_BL_SEARCH_URL = "https://api3.geo.admin.ch/rest/services/api/SearchServer"

    def __init__(self, timeout: float = 20.0):
        self.timeout = timeout
        self.session = requests.Session()

    def _get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        response = self.session.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def _search_parcel(self, egrid: str, sr: int = 2056) -> dict[str, Any]:
        payload = self._get(
            self.GEO_ADMIN_SEARCH_URL,
            {
                "type": "locations",
                "searchText": egrid,
                "origins": "parcel",
                "lang": "fr",
                "sr": sr,
            },
        )
        results = payload.get("results", [])
        if not results:
            raise ValueError(f"Parcelle {egrid} introuvable via SearchServer")
        return results[0]

    def fetch_parcel_geometry(self, egrid: str) -> ParcelGeometryResponse:
        parcel_match = self._search_parcel(egrid, sr=2056)
        attrs = parcel_match.get("attrs", {})
        x = attrs.get("x")
        y = attrs.get("y")
        if x is None or y is None:
            raise ValueError(f"Coordonnees introuvables pour {egrid}")
        # geo.admin parcel search may return the LV95 pair in northing/easting order.
        if x < y:
            x, y = y, x
        identify_payload = self._get(
            self.GEO_ADMIN_IDENTIFY_URL,
            {
                "geometryType": "esriGeometryPoint",
                "geometry": f"{x},{y}",
                "layers": "all:ch.kantone.cadastralwebmap-farbe",
                "returnGeometry": "true",
                "sr": 2056,
                "tolerance": 0,
                "lang": "fr",
            },
        )
        results = identify_payload.get("results", [])
        geom = results[0].get("geometry") if results else None
        return ParcelGeometryResponse(
            egrid=egrid,
            geom=geom,
            raw={"search": parcel_match, "identify": identify_payload},
        )

    def fetch_oereb_restrictions(self, egrid: str, canton: str = "GE") -> OerebRestrictionsResponse:
        payload = self._get(
            self.OEREB_URL,
            {
                "EGRID": egrid,
                "CANTON": canton,
                "LANG": "fr",
                "GEOMETRY": "true",
            },
        )
        return OerebRestrictionsResponse(
            egrid=egrid,
            restrictions=payload.get("realEstateDPR", payload),
            raw=payload,
        )

    def fetch_regbl_buildings(self, egrid: str) -> RegBLBuildingsResponse:
        payload = self._get(
            self.REG_BL_SEARCH_URL,
            {
                "type": "locations",
                "searchText": egrid,
                "origins": "gg25",
                "lang": "fr",
            },
        )
        return RegBLBuildingsResponse(
            egrid=egrid,
            buildings=payload.get("results", []),
            raw=payload,
        )
