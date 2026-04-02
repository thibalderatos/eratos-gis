from eratos.brick1.nlp import (
    EratosNLPEngine, LegalTextParser, MetricExtractor,
    ConditionExtractor, BonusExtractor, ExceptionDetector,
    ExtractionStatus, RuleModality
)

ART59_TEXT = """
Art. 59 - Indice d'utilisation du sol
1 La surface de plancher ne peut excéder 25% de la surface de la parcelle.
2 Cette surface peut être augmentée à 27.5% lorsque la construction répond au standard HPE.
3 Elle peut être portée à 30% lorsque la construction répond au standard THPE.
4 Pour les parcelles dont la surface est supérieure à 5000 m², la surface peut être portée à 55%.
"""

ART26_TEXT = """
Art. 26 - Hauteur
1 Dans la zone 5, la hauteur maximale des constructions est de 10 mètres au faîte.
2 Le recul minimal par rapport à la limite de propriété est de 5 mètres.
"""


def test_ius_base_extracted():
    """IUS 25% extrait depuis Art.59 al.1"""
    ext = MetricExtractor()
    metrics = ext.extract("La surface de plancher ne peut excéder 25% de la surface de la parcelle.")
    ius = next((m for m in metrics if m.name == "IUS"), None)
    assert ius is not None, "IUS non extrait"
    assert ius.value == 0.25
    assert ius.operator == "<="


def test_height_extracted():
    """H_max 10m extrait depuis Art.26"""
    ext = MetricExtractor()
    metrics = ext.extract("la hauteur maximale des constructions est de 10 mètres au faîte.")
    h = next((m for m in metrics if m.name == "H_max_m"), None)
    assert h is not None, "H_max_m non extrait"
    assert h.value == 10.0


def test_energy_condition_extracted():
    """Condition HPE extraite"""
    ext = ConditionExtractor()
    conds = ext.extract("lorsque la construction répond au standard HPE")
    assert any("HPE" in c.variables.get("energy_std", "") for c in conds)


def test_surface_condition_extracted():
    """Condition surface > 5000m² extraite"""
    ext = ConditionExtractor()
    conds = ext.extract("Pour les parcelles dont la surface est supérieure à 5000 m²")
    assert any(c.variables.get("area_m2_min") == 5000 for c in conds)


def test_bonus_extracted():
    """Bonus HPE → 27.5% extrait"""
    ext = BonusExtractor()
    bonuses = ext.extract(
        "Cette surface peut être augmentée à 27.5% lorsque la construction répond au standard HPE"
    )
    assert len(bonuses) >= 1
    assert any(abs(b.modifier_value - 0.275) < 0.001 for b in bonuses)


def test_full_pipeline_art59():
    """Pipeline complet sur Art.59 — au moins 2 règles extraites"""
    engine = EratosNLPEngine()
    report = engine.process(ART59_TEXT, "LCI_GE_Art59_test.txt", "GE")
    assert report["rules_extracted"] >= 2
    assert report["segments_parsed"] >= 3


def test_full_pipeline_art26():
    """Pipeline complet sur Art.26 — hauteur et recul extraits"""
    engine = EratosNLPEngine()
    report = engine.process(ART26_TEXT, "LCI_GE_Art26_test.txt", "GE")
    assert report["rules_extracted"] >= 1
    metrics_found = [s["target_metric"] for s in report["specs"]]
    assert "H_max_m" in metrics_found or "setback_m" in metrics_found


def test_confidence_below_threshold_rejected():
    """Texte sans métrique → aucune règle extraite"""
    engine = EratosNLPEngine()
    report = engine.process(
        "Art. 1\n1 Les dispositions générales s'appliquent au présent règlement.",
        "test.txt", "GE"
    )
    assert report["rules_extracted"] == 0


def test_pipeline_exposes_structured_norm_candidates():
    """Le pipeline NLP expose aussi la couche de knowledge acquisition structurée."""
    engine = EratosNLPEngine()
    report = engine.process(
        """
        Art. 12
        On entend par indice d'utilisation du sol : le rapport entre la surface de plancher et la surface de la parcelle.

        Art. 13
        La surface de plancher peut être augmentée à 30% lorsque la construction répond au standard THPE, sauf disposition contraire de l'art. 15.
        """,
        "structured_norms.txt",
        "GE",
    )
    assert "normalized_legal_text" in report
    assert report["normalized_legal_text"]["article_references"] == ["Art.12", "Art.13", "Art.15"]
    assert len(report["definitions"]) == 1
    assert report["definitions"][0]["term"] == "Indice d'utilisation du sol"
    assert len(report["meta_norms"]) == 1
    assert report["meta_norms"][0]["meta_kind"] == "exception_handling"
    assert len(report["norm_candidates"]) >= 1
    assert any(candidate["norm_type"] == "deontic" for candidate in report["norm_candidates"])
    assert any("THPE" in (candidate["condition"] or "") for candidate in report["norm_candidates"])
    assert len(report["reasoning_candidates"]) >= 1
    assert report["reasoning_candidates"][0]["target_metric"] == "IUS"
    assert report["reasoning_candidates"][0]["suggested_value"] == 0.30
    assert report["reasoning_candidates"][0]["source_article"] == "Art.13"


def test_preview_reasoning_injects_nlp_rules_into_temporary_reasoner():
    engine = EratosNLPEngine()
    preview = engine.preview_reasoning(
        """
        Art. 99 - Règle locale spéciale
        1 Dans la zone 5, la hauteur maximale des constructions est de 12 mètres.
        """,
        "local_override.txt",
        facts={
            "canton": "GE",
            "zone": "Zone5",
            "area_m2": 900,
            "energy_std": "standard",
            "pdcom_densification": False,
            "plq_height_m": None,
            "roof_type": "standard",
        },
        metric="H_max_m",
        parcel_id="CH_PREVIEW",
        territory="GE",
    )
    assert preview["injected_rule_ids"]
    assert preview["proof"]["final_decision"]["value"] == 12.0
    assert any(
        step["rule"].startswith("NLP_GE_Art99")
        and step["status"] == "active"
        for step in preview["proof"]["reasoning_steps"]
    )
