from __future__ import annotations

from eratos.brick2.ontology import EratosOntologyEngine


def test_export_rdf_turtle_contains_expected_concepts():
    engine = EratosOntologyEngine()
    turtle = engine.export_rdf_turtle()
    assert "@prefix concept:" in turtle
    assert "concept:GE_PLQ" in turtle
    assert "concept:VD_PPA" in turtle


def test_query_sparql_returns_cross_canton_plan_pairs():
    engine = EratosOntologyEngine()
    result = engine.query_sparql(
        """
        PREFIX prop: <https://eratos.com/ontology/v1/property/>
        PREFIX ctype: <https://eratos.com/ontology/v1/type/>
        SELECT ?a ?b
        WHERE {
          ?a a ctype:plan .
          ?b a ctype:plan .
          ?a prop:canton "GE" .
          ?b prop:canton "VD" .
        }
        """
    )
    assert result["count"] >= 1
    assert "a" in result["variables"]
    assert "b" in result["variables"]
