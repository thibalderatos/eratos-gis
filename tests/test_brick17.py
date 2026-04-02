from __future__ import annotations

import pytest

from eratos.brick17 import (
    CapabilityRegistry,
    QueryCapabilityPlanner,
    TerritorialQueryIntent,
    dumps_deterministic,
)


def _sample_metadata() -> list[dict]:
    return [
        {
            "connector_name": "GE — Cadastre vectoriel",
            "connector_kind": "arcgis",
            "endpoint": "https://ge.example/cadastre/MapServer",
            "request_url": "https://ge.example/cadastre/MapServer?f=json",
            "service_type": "ArcGIS REST",
            "service_title": "Cadastre parcelles",
            "description": "Parcel boundaries and identifiers",
            "formats": ["json"],
            "layers": [
                {
                    "name": "0",
                    "title": "Parcelles cadastrales",
                    "description": "Polygons with EGRID",
                    "geometry_type": "esriGeometryPolygon",
                    "fields": ["EGRID", "NUMERO"],
                }
            ],
            "status": "ok",
            "issue": "",
        },
        {
            "connector_name": "GE — PLQ WFS",
            "connector_kind": "wfs",
            "endpoint": "https://ge.example/wfs/plq",
            "request_url": "https://ge.example/wfs/plq?SERVICE=WFS&REQUEST=GetCapabilities",
            "service_type": "WFS",
            "service_title": "Plans de zones",
            "description": "Zoning and land use",
            "formats": ["application/gml+xml", "json"],
            "layers": [
                {
                    "name": "zones_destination",
                    "title": "Zones d'affectation",
                    "description": "PLU zones for urban planning",
                }
            ],
            "status": "ok",
            "issue": "",
        },
        {
            "connector_name": "Canton — OEREB WMS",
            "connector_kind": "wms",
            "endpoint": "https://oereb.example/wms",
            "request_url": "https://oereb.example/wms?SERVICE=WMS&REQUEST=GetCapabilities",
            "service_type": "WMS",
            "service_title": "Restrictions et servitudes",
            "description": "OEREB layers",
            "formats": ["image/png"],
            "layers": [
                {
                    "name": "ch.RestrictionOnLandownership",
                    "title": "Restrictions",
                }
            ],
            "status": "ok",
            "issue": "",
        },
        {
            "connector_name": "Corpus juridique",
            "connector_kind": "rest",
            "endpoint": "https://legal.example/api/v1/corpus",
            "request_url": "https://legal.example/api/v1/corpus",
            "service_type": "REST",
            "service_title": "LCI Genève — textes consolidés",
            "description": "Articles et ordonnances",
            "formats": ["application/json"],
            "layers": [],
            "top_level_keys": ["items", "version"],
            "status": "ok",
            "issue": "",
        },
    ]


def test_build_registry_from_multiple_services():
    reg = CapabilityRegistry.from_service_metadata(_sample_metadata())
    assert len(reg.all_capabilities()) == 4


def test_deduplicate_same_canonical_endpoint():
    meta = _sample_metadata()
    dup = dict(meta[0])
    dup["connector_name"] = "Alias cadastre"
    dup["layers"] = list(meta[0]["layers"]) + [
        {
            "name": "1",
            "title": "Batiments",
            "description": "Building footprints",
            "geometry_type": "esriGeometryPolygon",
        }
    ]
    reg = CapabilityRegistry.from_service_metadata([meta[0], dup])
    assert len(reg.all_capabilities()) == 1
    cap = reg.all_capabilities()[0]
    assert "Alias cadastre" in cap.connector_name or "GE — Cadastre" in cap.connector_name
    assert len(cap.layers) == 2


def test_find_by_intent_zoning_ranks_above_pure_parcel_for_zoning_lookup():
    reg = CapabilityRegistry.from_service_metadata(_sample_metadata())
    ordered = reg.find_by_intent(TerritorialQueryIntent("zoning_lookup"))
    assert ordered[0].connector_kind == "wfs"
    assert ordered[0].layers[0].name == "zones_destination"


def test_plan_parcel_geometry_prefers_vector_with_geometry():
    reg = CapabilityRegistry.from_service_metadata(_sample_metadata())
    planner = QueryCapabilityPlanner(reg)
    plan = planner.plan(TerritorialQueryIntent("parcel_geometry"))
    assert plan.steps
    assert plan.steps[0].connector_kind == "arcgis"
    assert plan.steps[0].recommended_layers
    assert "0" in plan.steps[0].recommended_layers


def test_plan_zoning_lookup():
    reg = CapabilityRegistry.from_service_metadata(_sample_metadata())
    plan = QueryCapabilityPlanner(reg).plan("zoning_lookup")
    assert plan.steps[0].service_type == "WFS"
    assert "zones_destination" in plan.steps[0].recommended_layers


def test_plan_legal_lookup():
    reg = CapabilityRegistry.from_service_metadata(_sample_metadata())
    plan = QueryCapabilityPlanner(reg).plan(TerritorialQueryIntent("legal_lookup"))
    assert plan.steps[0].connector_kind == "rest"
    assert "legal.example" in plan.steps[0].endpoint


def test_stable_ordering_independent_of_input_metadata_order():
    items = _sample_metadata()
    reg_a = CapabilityRegistry.from_service_metadata(items)
    reg_b = CapabilityRegistry.from_service_metadata(list(reversed(items)))
    assert dumps_deterministic(reg_a.to_dict()) == dumps_deterministic(reg_b.to_dict())
    plan_a = QueryCapabilityPlanner(reg_a).plan("restriction_lookup")
    plan_b = QueryCapabilityPlanner(reg_b).plan("restriction_lookup")
    assert dumps_deterministic(plan_a.to_dict()) == dumps_deterministic(plan_b.to_dict())


def test_deterministic_serialization():
    reg = CapabilityRegistry.from_service_metadata(_sample_metadata())
    d = reg.to_dict()
    assert dumps_deterministic(d) == dumps_deterministic(d)


def test_invalid_intent_raises():
    with pytest.raises(ValueError, match="intent inconnu"):
        TerritorialQueryIntent("unknown_intent")
