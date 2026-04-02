from eratos.brick2.ontology import (
    EratosOntologyEngine, build_seed_ontology,
    OntologyLearner, ConceptType, RelationType
)


def test_plq_ppa_equivalence_detected():
    """PLQ (GE) et PPA (VD) doivent être détectés comme équivalents."""
    graph = build_seed_ontology()
    learner = OntologyLearner()
    report, proposals = learner.run(graph)
    plq_ppa = next(
        (p for p in proposals
         if set([p.concept_a_id, p.concept_b_id]) == {"GE_PLQ", "VD_PPA"}),
        None
    )
    assert plq_ppa is not None, "Équivalence PLQ-PPA non détectée"
    assert plq_ppa.similarity_score >= 0.90, f"Score trop bas: {plq_ppa.similarity_score}"


def test_ius_ge_vd_equivalence():
    """IUS GE et IUS VD doivent être équivalents (même formule)."""
    graph = build_seed_ontology()
    learner = OntologyLearner()
    _, proposals = learner.run(graph)
    ius_eq = next(
        (p for p in proposals
         if set([p.concept_a_id, p.concept_b_id]) == {"GE_IUS", "VD_IUS"}),
        None
    )
    assert ius_eq is not None
    assert ius_eq.similarity_score >= 0.90


def test_pdcom_ge_vd_equivalence():
    """PDCom GE et PDCom VD doivent être équivalents."""
    graph = build_seed_ontology()
    learner = OntologyLearner()
    _, proposals = learner.run(graph)
    pdcom_eq = next(
        (p for p in proposals
         if set([p.concept_a_id, p.concept_b_id]) == {"GE_PDCom", "VD_PDCom"}),
        None
    )
    assert pdcom_eq is not None
    assert pdcom_eq.similarity_score >= 0.90


def test_plq_pdcom_not_equivalent():
    """PLQ et PDCom ne doivent PAS être équivalents (fonctions différentes)."""
    graph = build_seed_ontology()
    learner = OntologyLearner()
    _, proposals = learner.run(graph)
    wrong = next(
        (p for p in proposals
         if set([p.concept_a_id, p.concept_b_id]) == {"GE_PLQ", "VD_PDCom"}),
        None
    )
    if wrong:
        assert wrong.similarity_score < 0.75, "PLQ et PDCom ne doivent pas être équivalents"


def test_human_validation_integrates_relation():
    """Valider une proposition doit créer une relation EQUIVALENT_TO."""
    graph = build_seed_ontology()
    learner = OntologyLearner()
    _, proposals = learner.run(graph)
    plq_ppa = next(p for p in proposals
                   if set([p.concept_a_id, p.concept_b_id]) == {"GE_PLQ", "VD_PPA"})
    rel = learner.validate_proposal(plq_ppa, graph, accept=True,
                                    notes="Validé par juriste GE/VD")
    assert rel is not None
    assert rel.relation_type == RelationType.EQUIVALENT_TO
    equiv_rels = graph.get_relations("GE_PLQ", RelationType.EQUIVALENT_TO)
    assert len(equiv_rels) >= 1
