from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app


client = TestClient(app)


def test_ontology_export_turtle_endpoint_returns_turtle_payload():
    response = client.get("/ontology/export/turtle")
    assert response.status_code == 200
    payload = response.json()
    assert payload["format"] == "turtle"
    assert "concept:GE_PLQ" in payload["content"]


def test_ontology_query_sparql_endpoint_returns_rows():
    response = client.post(
        "/ontology/query/sparql",
        json={
            "query": """
            PREFIX prop: <https://eratos.com/ontology/v1/property/>
            PREFIX ctype: <https://eratos.com/ontology/v1/type/>
            SELECT ?a ?b
            WHERE {
              ?a a ctype:plan .
              ?b a ctype:plan .
              ?a prop:canton "GE" .
              ?b prop:canton "VD" .
            }
            """,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] >= 1
    assert "a" in payload["variables"]
    assert "b" in payload["variables"]
