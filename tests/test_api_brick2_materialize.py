from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick2_sources import _build_source_ontology_xlsx


client = TestClient(app)


def test_ontology_materialize_endpoint_returns_seed_families():
    response = client.post("/ontology/materialize")
    assert response.status_code == 200
    payload = response.json()
    assert payload["graph_scope"] == "seed"
    assert payload["families_count"] >= 3
    domains = {family["domain"] for family in payload["families"]}
    assert "plan" in domains
    assert "metric" in domains


def test_ontology_materialize_sources_endpoint_returns_dataset_family(tmp_path):
    workbook_path = tmp_path / "sources.xlsx"
    _build_source_ontology_xlsx(workbook_path)

    response = client.post(
        "/ontology/materialize/sources",
        json={
            "workbook_path": str(workbook_path),
            "limit": 20,
            "include_maps": True,
            "include_legal": False,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["graph_scope"] == "seed_plus_sources"
    assert payload["source_concepts_added"] >= 2
    assert payload["source_families_count"] >= 1
    source_domains = {family["domain"] for family in payload["source_families"]}
    assert "parcel" in source_domains or "dataset" in source_domains
