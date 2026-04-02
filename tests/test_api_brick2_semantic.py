from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app
from tests.test_brick2_sources import _build_source_ontology_xlsx


client = TestClient(app)


def test_ontology_materialize_sources_semantic_endpoint_returns_semantic_families(tmp_path):
    workbook_path = tmp_path / "sources.xlsx"
    _build_source_ontology_xlsx(workbook_path)

    response = client.post(
        "/ontology/materialize/sources/semantic",
        json={
            "workbook_path": str(workbook_path),
            "limit": 20,
            "include_maps": True,
            "include_legal": True,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["graph_scope"] == "sources_only_semantic"
    assert payload["source_concepts_added"] >= 3
    assert payload["semantic_families_count"] >= 2
    domains = {family["domain"] for family in payload["semantic_families"]}
    assert "parcel" in domains
    assert "jurisprudence" in domains or "legal_text" in domains
