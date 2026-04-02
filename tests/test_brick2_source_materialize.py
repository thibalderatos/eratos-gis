"""Tests Brique 2 — OntologyFamilyMaterializer."""

from __future__ import annotations

import json
import pytest

from eratos.brick2.ontology import (
    ConceptNode,
    ConceptType,
    FunctionalProperty,
    OntologyGraph,
    build_seed_ontology,
)
from eratos.brick2.source_materialize import (
    MaterializedOntologyFamily,
    OntologyFamilyMaterializer,
)


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

@pytest.fixture
def materializer() -> OntologyFamilyMaterializer:
    return OntologyFamilyMaterializer()


@pytest.fixture
def seed_graph() -> OntologyGraph:
    """Graphe seed : GE_PLQ, GE_PDCom, VD_PPA, VD_PDCom (plans)
                   + GE_Zone5, VD_ZoneVilla (zones)
                   + GE_IUS, VD_IUS (metrics)"""
    return build_seed_ontology()


def _concept(cid: str, ctype: ConceptType, canton: str, confidence: float = 0.8) -> ConceptNode:
    return ConceptNode(
        id=cid,
        label=f"Label {cid}",
        concept_type=ctype,
        canton=canton,
        source="test",
        confidence=confidence,
    )


def _small_graph() -> OntologyGraph:
    g = OntologyGraph()
    g.add_concept(_concept("P_GE", ConceptType.PLAN, "GE", 0.9))
    g.add_concept(_concept("P_VD", ConceptType.PLAN, "VD", 0.8))
    g.add_concept(_concept("Z_GE", ConceptType.ZONE, "GE", 0.7))
    return g


# ════════════════════════════════════════════════════════════════
# TEST 1 — Groupement stable
# ════════════════════════════════════════════════════════════════

def test_groupement_par_domaine(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    domains = {f.domain for f in families}
    assert "plan"   in domains
    assert "zoning" in domains
    assert "metric" in domains


def test_groupement_stable_appels_multiples(materializer, seed_graph):
    f1 = [(f.domain, f.member_ids) for f in materializer.materialize(seed_graph)]
    f2 = [(f.domain, f.member_ids) for f in materializer.materialize(seed_graph)]
    assert f1 == f2


def test_groupement_trie_par_domaine(materializer):
    g = _small_graph()
    families = materializer.materialize(g)
    domains = [f.domain for f in families]
    assert domains == sorted(domains)


def test_tous_concepts_couverts(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    all_member_ids = {mid for f in families for mid in f.member_ids}
    all_concept_ids = set(seed_graph._concepts.keys())
    assert all_member_ids == all_concept_ids


def test_pas_de_doublon_dans_membres(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    all_ids = [mid for f in families for mid in f.member_ids]
    assert len(all_ids) == len(set(all_ids))


# ════════════════════════════════════════════════════════════════
# TEST 2 — Famille canonique
# ════════════════════════════════════════════════════════════════

def test_canonique_est_dans_membres(materializer):
    g = _small_graph()
    families = materializer.materialize(g)
    for f in families:
        assert f.canonical_id in f.member_ids


def test_canonique_haute_confidence(materializer):
    """Le canonique doit être le membre à la confidence la plus haute."""
    g = OntologyGraph()
    g.add_concept(_concept("LOW",  ConceptType.ZONE, "GE", confidence=0.5))
    g.add_concept(_concept("HIGH", ConceptType.ZONE, "VD", confidence=0.95))
    families = materializer.materialize(g)
    zone_family = next(f for f in families if f.domain == "zoning")
    assert zone_family.canonical_id == "HIGH"


def test_canonique_tiebreak_federal(materializer):
    """À confidence égale, le canton '*' (fédéral) est préféré."""
    g = OntologyGraph()
    g.add_concept(_concept("GE_M",  ConceptType.METRIC, "GE", confidence=0.8))
    g.add_concept(_concept("FED_M", ConceptType.METRIC, "*",  confidence=0.8))
    families = materializer.materialize(g)
    metric_family = next(f for f in families if f.domain == "metric")
    assert metric_family.canonical_id == "FED_M"


def test_canonique_label_non_vide(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    for f in families:
        assert f.canonical_label != ""


def test_seed_plan_canonical_is_highest_confidence(materializer, seed_graph):
    by_domain = materializer.materialize_by_domain(seed_graph)
    plan_family = by_domain["plan"]
    # Tous les plans seed ont confidence=1.0 → tiebreak id alphabétique
    assert plan_family.canonical_id in plan_family.member_ids


# ════════════════════════════════════════════════════════════════
# TEST 3 — Membres listés
# ════════════════════════════════════════════════════════════════

def test_membres_listes_plans(materializer, seed_graph):
    by_domain = materializer.materialize_by_domain(seed_graph)
    plan_family = by_domain["plan"]
    # seed contient : GE_PLQ, GE_PDCom, VD_PPA, VD_PDCom
    assert set(plan_family.member_ids) == {"GE_PLQ", "GE_PDCom", "VD_PPA", "VD_PDCom"}
    assert plan_family.size == 4


def test_membres_listes_zones(materializer, seed_graph):
    by_domain = materializer.materialize_by_domain(seed_graph)
    zone_family = by_domain["zoning"]
    assert set(zone_family.member_ids) == {"GE_Zone5", "VD_ZoneVilla"}
    assert zone_family.size == 2


def test_membres_listes_metrics(materializer, seed_graph):
    by_domain = materializer.materialize_by_domain(seed_graph)
    metric_family = by_domain["metric"]
    assert set(metric_family.member_ids) == {"GE_IUS", "VD_IUS"}
    assert metric_family.size == 2


def test_membres_tries_par_id(materializer):
    g = OntologyGraph()
    g.add_concept(_concept("ZZZ", ConceptType.ZONE, "GE"))
    g.add_concept(_concept("AAA", ConceptType.ZONE, "VD"))
    families = materializer.materialize(g)
    zone_f = next(f for f in families if f.domain == "zoning")
    assert zone_f.member_ids == sorted(zone_f.member_ids)


def test_cantons_represented(materializer, seed_graph):
    by_domain = materializer.materialize_by_domain(seed_graph)
    plan_family = by_domain["plan"]
    assert "GE" in plan_family.cantons_represented
    assert "VD" in plan_family.cantons_represented
    assert plan_family.cantons_represented == sorted(plan_family.cantons_represented)


# ════════════════════════════════════════════════════════════════
# TEST 4 — Score de cohérence
# ════════════════════════════════════════════════════════════════

def test_score_coherence_entre_0_et_1(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    for f in families:
        assert 0.0 <= f.coherence_score <= 1.0


def test_score_famille_crosscantonale_plus_eleve(materializer):
    """2 cantons différents → diversité=1.0 → score > famille mono-cantonale."""
    g_cross = OntologyGraph()
    g_cross.add_concept(_concept("A", ConceptType.ZONE, "GE", 0.8))
    g_cross.add_concept(_concept("B", ConceptType.ZONE, "VD", 0.8))

    g_mono = OntologyGraph()
    g_mono.add_concept(_concept("C", ConceptType.ZONE, "GE", 0.8))
    g_mono.add_concept(_concept("D", ConceptType.ZONE, "GE", 0.8))

    cross_score = materializer.materialize_by_domain(g_cross)["zoning"].coherence_score
    mono_score  = materializer.materialize_by_domain(g_mono)["zoning"].coherence_score
    assert cross_score > mono_score


def test_score_coherence_haute_confidence(materializer):
    g = OntologyGraph()
    g.add_concept(_concept("X", ConceptType.METRIC, "GE", 0.99))
    g.add_concept(_concept("Y", ConceptType.METRIC, "VD", 0.99))
    f = materializer.materialize_by_domain(g)["metric"]
    assert f.coherence_score >= 0.90


def test_score_coherence_basse_confidence(materializer):
    g = OntologyGraph()
    g.add_concept(_concept("X", ConceptType.METRIC, "GE", 0.3))
    f = materializer.materialize_by_domain(g)["metric"]
    assert f.coherence_score < 0.5


def test_score_stable_appels_multiples(materializer, seed_graph):
    f1 = {f.domain: f.coherence_score for f in materializer.materialize(seed_graph)}
    f2 = {f.domain: f.coherence_score for f in materializer.materialize(seed_graph)}
    assert f1 == f2


# ════════════════════════════════════════════════════════════════
# TEST 5 — Sérialisation déterministe
# ════════════════════════════════════════════════════════════════

def test_to_dict_est_serialisable(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    for f in families:
        serialized = json.dumps(f.to_dict(), ensure_ascii=False)
        assert len(serialized) > 10


def test_to_dict_contient_champs_requis(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    for f in families:
        d = f.to_dict()
        for key in ("domain", "canonical_id", "canonical_label",
                    "member_ids", "cantons_represented", "coherence_score", "size"):
            assert key in d, f"Clé manquante : {key}"


def test_to_dict_size_coherent(materializer, seed_graph):
    families = materializer.materialize(seed_graph)
    for f in families:
        d = f.to_dict()
        assert d["size"] == len(d["member_ids"])


def test_sortie_deterministe(materializer, seed_graph):
    d1 = [f.to_dict() for f in materializer.materialize(seed_graph)]
    d2 = [f.to_dict() for f in materializer.materialize(seed_graph)]
    assert d1 == d2


def test_graphe_vide_retourne_liste_vide(materializer):
    g = OntologyGraph()
    families = materializer.materialize(g)
    assert families == []


def test_materialize_semantic_uses_semantic_domain(materializer):
    g = OntologyGraph()
    g.add_concept(
        ConceptNode(
            id="GE_RISK_A",
            label="Risque GE",
            concept_type=ConceptType.RULE,
            canton="GE",
            source="test",
            confidence=0.8,
            functional_properties=[FunctionalProperty("semantic_domain", "risk", 2.0)],
        )
    )
    g.add_concept(
        ConceptNode(
            id="VD_RISK_B",
            label="Risque VD",
            concept_type=ConceptType.RULE,
            canton="VD",
            source="test",
            confidence=0.85,
            functional_properties=[FunctionalProperty("semantic_domain", "risk", 2.0)],
        )
    )

    families = materializer.materialize_semantic_by_domain(g)
    assert "risk" in families
    assert families["risk"].size == 2


def test_materialize_semantic_falls_back_to_concept_type(materializer):
    g = OntologyGraph()
    g.add_concept(_concept("P_GE", ConceptType.PLAN, "GE", 0.9))
    families = materializer.materialize_semantic_by_domain(g)
    assert "plan" in families
    assert families["plan"].size == 1
