from eratos.brick4.graph_ml import (
    EratosGraphMLEngine, LinkPredictor, FeatureExtractor,
    build_test_graph, ConstraintType, LinkStatus
)


def test_isos_predicted_for_target():
    """P_TARGET: 5/7 voisins ont ISOS → prédiction attendue."""
    engine = EratosGraphMLEngine()
    results = engine.predict("P_TARGET")
    isos = next((r for r in results if r["object_node"] == "ISOS"), None)
    assert isos is not None, "ISOS non prédit pour P_TARGET"
    assert isos["confidence_score"] >= 0.65
    assert isos["ontological_status"] == "predicted"


def test_prediction_never_established():
    """Une prédiction ne doit JAMAIS avoir le statut established."""
    engine = EratosGraphMLEngine()
    results = engine.predict("P_TARGET")
    for r in results:
        assert r["ontological_status"] != "established", \
            "Une prédiction ML ne peut pas avoir le statut established"


def test_confidence_never_one():
    """La confiance d'une prédiction ne doit jamais être 1.0."""
    engine = EratosGraphMLEngine()
    results = engine.predict("P_TARGET")
    for r in results:
        assert r["confidence_score"] < 1.0, \
            "Confiance = 1.0 interdit pour une prédiction"


def test_established_constraint_not_re_predicted():
    """Un fait établi ne doit pas être re-prédit."""
    g = build_test_graph()
    predictor = LinkPredictor()
    # P_N1 a déjà ISOS établi → predict_isos doit retourner None
    extractor = FeatureExtractor()
    features = extractor.extract("P_N1", g)
    result = predictor.predict_isos(features, g)
    assert result is None, "ISOS déjà établi ne doit pas être re-prédit"


def test_evidence_subgraph_present():
    """Chaque prédiction doit avoir un sous-graphe explicatif."""
    engine = EratosGraphMLEngine()
    results = engine.predict("P_TARGET")
    for r in results:
        assert r["explanation_subgraph"], "Sous-graphe explicatif manquant"
        assert r["evidence"], "Évidences manquantes"


def test_neighbor_ratio_correct():
    """5/7 voisins avec ISOS → ratio = 0.714."""
    g = build_test_graph()
    ratio, count, total = g.neighbor_constraint_ratio("P_TARGET", ConstraintType.ISOS)
    assert total == 7
    assert count == 5
    assert abs(ratio - 5/7) < 0.001
