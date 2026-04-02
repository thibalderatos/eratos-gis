"""Tests Brique 7 — Portfolio Intelligence / Scenario Optimization."""

from __future__ import annotations

import pytest

from eratos.brick7 import (
    EratosPortfolioEngine,
    ProjectScenario,
    ScoringWeights,
)


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

def _scenario(
    id: str,
    label: str,
    surface: float = 200.0,
    cout: float = 1_000_000.0,
    revenu: float = 1_400_000.0,
    risque: float = 0.2,
    confiance: float = 0.85,
) -> ProjectScenario:
    return ProjectScenario(
        id=id,
        label=label,
        surface_m2=surface,
        cout_construction_chf=cout,
        revenu_projete_chf=revenu,
        risque_reglementaire=risque,
        confiance_juridique=confiance,
    )


@pytest.fixture
def engine() -> EratosPortfolioEngine:
    return EratosPortfolioEngine()


@pytest.fixture
def three_scenarios() -> list[ProjectScenario]:
    return [
        _scenario("A", "VEFA Zone5 GE",
                  cout=2_000_000, revenu=3_000_000, risque=0.1, confiance=0.95),
        _scenario("B", "Division parcelle VD",
                  cout=500_000,   revenu=650_000,   risque=0.4, confiance=0.60),
        _scenario("C", "Surélévation Carouge",
                  cout=800_000,   revenu=1_100_000, risque=0.2, confiance=0.80),
    ]


# ════════════════════════════════════════════════════════════════
# TEST 1 — Ranking de 3 scénarios
# ════════════════════════════════════════════════════════════════

def test_ranking_three_scenarios(engine, three_scenarios):
    result = engine.rank(three_scenarios)

    assert len(result.scores) == 3
    ranks = [s.rank for s in result.scores]
    assert ranks == [1, 2, 3]   # ordonnés

    # IDs distincts
    ids = [s.scenario_id for s in result.scores]
    assert set(ids) == {"A", "B", "C"}


def test_ranking_best_roi_scores_higher(engine):
    """À risque et confiance égaux, le ROI le plus élevé prime."""
    low_roi  = _scenario("LOW",  "low roi",  cout=1_000_000, revenu=1_100_000,
                          risque=0.2, confiance=0.7)
    high_roi = _scenario("HIGH", "high roi", cout=1_000_000, revenu=1_500_000,
                          risque=0.2, confiance=0.7)

    result = engine.rank([low_roi, high_roi])
    assert result.recommended.scenario_id == "HIGH"
    assert result.scores[0].scenario_id == "HIGH"
    assert result.scores[1].scenario_id == "LOW"


# ════════════════════════════════════════════════════════════════
# TEST 2 — Pénalité risque réglementaire
# ════════════════════════════════════════════════════════════════

def test_penalite_risque_applied(engine):
    """Un scénario à risque élevé doit avoir une pénalité > 0."""
    risky   = _scenario("RISKY",  "risque élevé",  risque=0.9, confiance=0.5)
    safe    = _scenario("SAFE",   "risque faible",  risque=0.1, confiance=0.5)

    result = engine.rank([risky, safe])

    risky_score = next(s for s in result.scores if s.scenario_id == "RISKY")
    safe_score  = next(s for s in result.scores if s.scenario_id == "SAFE")

    assert risky_score.penalite_risque > safe_score.penalite_risque
    assert safe_score.rank < risky_score.rank   # safe est mieux classé


def test_risque_maximal_penalise_classement(engine, three_scenarios):
    """Le scénario B (risque=0.4) doit être moins bien classé que A (risque=0.1)."""
    result = engine.rank(three_scenarios)
    score_b = next(s for s in result.scores if s.scenario_id == "B")
    score_a = next(s for s in result.scores if s.scenario_id == "A")
    assert score_a.rank < score_b.rank


# ════════════════════════════════════════════════════════════════
# TEST 3 — Bonus confiance juridique
# ════════════════════════════════════════════════════════════════

def test_bonus_confiance_juridique(engine):
    """À ROI égal, la confiance juridique élevée améliore le classement."""
    low_conf  = _scenario("LC", "faible confiance",
                           cout=1_000_000, revenu=1_300_000, risque=0.2, confiance=0.3)
    high_conf = _scenario("HC", "haute confiance",
                           cout=1_000_000, revenu=1_300_000, risque=0.2, confiance=0.95)

    result = engine.rank([low_conf, high_conf])
    assert result.recommended.scenario_id == "HC"

    hc_score = next(s for s in result.scores if s.scenario_id == "HC")
    lc_score = next(s for s in result.scores if s.scenario_id == "LC")
    assert hc_score.contribution_confiance > lc_score.contribution_confiance


def test_contribution_confiance_proportionnelle(engine):
    """La contribution confiance doit être proportionnelle à la valeur saisie."""
    s = _scenario("S", "test", confiance=0.8)
    result = engine.rank([s, _scenario("S2", "ref", confiance=0.4)])

    high = next(r for r in result.scores if r.scenario_id == "S")
    low  = next(r for r in result.scores if r.scenario_id == "S2")
    assert high.contribution_confiance > low.contribution_confiance


# ════════════════════════════════════════════════════════════════
# TEST 4 — Scénario recommandé
# ════════════════════════════════════════════════════════════════

def test_recommended_is_rank_one(engine, three_scenarios):
    result = engine.rank(three_scenarios)
    assert result.recommended.rank == 1
    assert result.recommended.recommended is True


def test_recommended_has_reason(engine, three_scenarios):
    result = engine.rank(three_scenarios)
    assert result.recommended.recommendation_reason != ""
    assert "ROI" in result.recommended.recommendation_reason


def test_only_one_recommended(engine, three_scenarios):
    result = engine.rank(three_scenarios)
    recommended_count = sum(1 for s in result.scores if s.recommended)
    assert recommended_count == 1


# ════════════════════════════════════════════════════════════════
# TEST 5 — Stabilité déterministe en cas d'égalité
# ════════════════════════════════════════════════════════════════

def test_deterministic_tiebreak_by_confiance(engine):
    """Égalité parfaite de ROI et marge → départage par confiance_juridique."""
    s1 = _scenario("AAA", "twin 1",
                   cout=1_000_000, revenu=1_300_000, risque=0.2, confiance=0.90)
    s2 = _scenario("BBB", "twin 2",
                   cout=1_000_000, revenu=1_300_000, risque=0.2, confiance=0.60)

    result = engine.rank([s1, s2])
    assert result.recommended.scenario_id == "AAA"  # meilleure confiance


def test_deterministic_tiebreak_by_id(engine):
    """Égalité totale (ROI + marge + risque + confiance) → départage par id alphabétique."""
    s1 = _scenario("ZZZ", "twin Z", cout=1_000_000, revenu=1_300_000,
                   risque=0.2, confiance=0.8)
    s2 = _scenario("AAA", "twin A", cout=1_000_000, revenu=1_300_000,
                   risque=0.2, confiance=0.8)

    result1 = engine.rank([s1, s2])
    result2 = engine.rank([s2, s1])   # ordre d'entrée inversé

    # Même résultat dans les deux cas
    assert result1.recommended.scenario_id == result2.recommended.scenario_id
    assert result1.recommended.scenario_id == "AAA"   # id alphabétiquement premier


def test_result_is_stable_across_calls(engine, three_scenarios):
    """Appels répétés → même ranking."""
    r1 = engine.rank(three_scenarios)
    r2 = engine.rank(three_scenarios)
    assert [s.scenario_id for s in r1.scores] == [s.scenario_id for s in r2.scores]
