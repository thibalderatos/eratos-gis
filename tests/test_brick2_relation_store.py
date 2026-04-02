"""Tests Brique 2 — OntologyRelationStore + feedback loop EratosOntologyEngine."""

from __future__ import annotations

import json
import pytest
from pathlib import Path

from eratos.brick2.ontology import (
    EratosOntologyEngine,
    OntologyRelation,
    RelationType,
    build_seed_ontology,
)
from eratos.brick2.relation_store import OntologyRelationStore, StoredRelation


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

FIXED_TS = "2026-04-02T10:00:00+00:00"


def _rel(
    source: str = "GE_PLQ",
    target: str = "VD_PPA",
    rtype: RelationType = RelationType.EQUIVALENT_TO,
    confidence: float = 0.92,
    evidence: list[str] | None = None,
) -> OntologyRelation:
    return OntologyRelation(
        source_id=source,
        target_id=target,
        relation_type=rtype,
        confidence=confidence,
        evidence=evidence or ["test_evidence"],
        canton_scope="*",
    )


@pytest.fixture
def store(tmp_path) -> OntologyRelationStore:
    return OntologyRelationStore(tmp_path / "store")


# ════════════════════════════════════════════════════════════════
# TEST 1 — StoredRelation sérialisation
# ════════════════════════════════════════════════════════════════

def test_stored_relation_round_trip():
    rel = _rel()
    stored = StoredRelation.from_ontology_relation(rel, session_id="s1",
                                                   recorded_at=FIXED_TS)
    restored = StoredRelation.from_dict(stored.to_dict())
    assert restored.source_id == "GE_PLQ"
    assert restored.target_id == "VD_PPA"
    assert restored.relation_type == "equivalent_to"
    assert restored.confidence == 0.92
    assert restored.session_id == "s1"
    assert restored.recorded_at == FIXED_TS


def test_stored_relation_key():
    stored = StoredRelation.from_ontology_relation(_rel(), recorded_at=FIXED_TS)
    assert stored.key == "GE_PLQ|VD_PPA|equivalent_to"


def test_to_ontology_relation_round_trip():
    rel = _rel()
    stored = StoredRelation.from_ontology_relation(rel, recorded_at=FIXED_TS)
    restored = stored.to_ontology_relation()
    assert restored.source_id == rel.source_id
    assert restored.target_id == rel.target_id
    assert restored.relation_type == rel.relation_type
    assert restored.confidence == rel.confidence


def test_to_dict_all_keys():
    stored = StoredRelation.from_ontology_relation(_rel(), recorded_at=FIXED_TS)
    d = stored.to_dict()
    for key in ("source_id", "target_id", "relation_type", "confidence",
                "evidence", "canton_scope", "recorded_at", "session_id"):
        assert key in d


# ════════════════════════════════════════════════════════════════
# TEST 2 — OntologyRelationStore save / load
# ════════════════════════════════════════════════════════════════

def test_save_and_load(store):
    rel = _rel()
    store.save(rel, session_id="s1", recorded_at=FIXED_TS)
    loaded = store.load_all()
    assert len(loaded) == 1
    assert loaded[0].source_id == "GE_PLQ"


def test_load_as_relations(store):
    store.save(_rel(), recorded_at=FIXED_TS)
    rels = store.load_as_relations()
    assert len(rels) == 1
    assert isinstance(rels[0], OntologyRelation)
    assert rels[0].relation_type == RelationType.EQUIVALENT_TO


def test_save_many(store):
    rels = [
        _rel("GE_PLQ", "VD_PPA"),
        _rel("GE_IUS", "VD_IUS", rtype=RelationType.EQUIVALENT_TO, confidence=0.88),
    ]
    stored = store.save_many(rels, session_id="batch", recorded_at=FIXED_TS)
    assert len(stored) == 2
    assert store.count() == 2


def test_count_empty(store):
    assert store.count() == 0


def test_count_after_save(store):
    store.save(_rel("A", "B"), recorded_at=FIXED_TS)
    store.save(_rel("C", "D"), recorded_at=FIXED_TS)
    assert store.count() == 2


def test_empty_store_returns_empty_list(store):
    assert store.load_all() == []
    assert store.load_as_relations() == []


# ════════════════════════════════════════════════════════════════
# TEST 3 — Déduplication
# ════════════════════════════════════════════════════════════════

def test_idempotent_same_key(store):
    """Sauver deux fois la même relation → 1 seule entrée (last-write wins)."""
    store.save(_rel(confidence=0.80), recorded_at=FIXED_TS)
    store.save(_rel(confidence=0.95), recorded_at=FIXED_TS)
    assert store.count() == 1
    # La deuxième écriture écrase la première
    assert store.load_all()[0].confidence == 0.95


def test_different_keys_coexist(store):
    store.save(_rel("GE_PLQ", "VD_PPA"), recorded_at=FIXED_TS)
    store.save(_rel("GE_IUS", "VD_IUS"), recorded_at=FIXED_TS)
    assert store.count() == 2


def test_same_pair_different_type_not_dedup(store):
    store.save(_rel(rtype=RelationType.EQUIVALENT_TO), recorded_at=FIXED_TS)
    store.save(_rel(rtype=RelationType.IS_A), recorded_at=FIXED_TS)
    assert store.count() == 2


# ════════════════════════════════════════════════════════════════
# TEST 4 — Fichier JSON déterministe
# ════════════════════════════════════════════════════════════════

def test_file_is_valid_json(store):
    store.save(_rel(), recorded_at=FIXED_TS)
    path = store._file
    assert path.exists()
    data = json.loads(path.read_text())
    assert isinstance(data, list)
    assert len(data) == 1


def test_file_sorted_recorded_at_desc(store, tmp_path):
    """Plusieurs relations triées par recorded_at décroissant."""
    store.save(_rel("A", "B"), recorded_at="2026-01-01T00:00:00+00:00")
    store.save(_rel("C", "D"), recorded_at="2026-03-01T00:00:00+00:00")
    store.save(_rel("E", "F"), recorded_at="2026-02-01T00:00:00+00:00")
    data = json.loads(store._file.read_text())
    timestamps = [d["recorded_at"] for d in data]
    assert timestamps == sorted(timestamps, reverse=True)


def test_deterministic_output(tmp_path):
    """Même input → même fichier JSON byte-for-byte."""
    s1 = OntologyRelationStore(tmp_path / "s1")
    s2 = OntologyRelationStore(tmp_path / "s2")
    rel = _rel()
    s1.save(rel, session_id="x", recorded_at=FIXED_TS)
    s2.save(rel, session_id="x", recorded_at=FIXED_TS)
    assert s1._file.read_text() == s2._file.read_text()


# ════════════════════════════════════════════════════════════════
# TEST 5 — Feedback loop (EratosOntologyEngine)
# ════════════════════════════════════════════════════════════════

def test_engine_boots_without_store():
    """Sans store_path, l'engine fonctionne normalement (compat arrière)."""
    engine = EratosOntologyEngine()
    assert engine._store is None
    report = engine.learn()
    assert "proposals" in report


def test_engine_boots_with_store(tmp_path):
    engine = EratosOntologyEngine(store_path=tmp_path / "store")
    assert engine._store is not None


def test_feedback_loop_relation_loaded_at_boot(tmp_path):
    """Relation persistée en session 1 → présente dans le graphe en session 2."""
    store_path = tmp_path / "store"

    # Session 1 : sauver une relation manuellement dans le store
    store = OntologyRelationStore(store_path)
    rel = _rel("GE_PLQ", "VD_PPA", RelationType.EQUIVALENT_TO, 0.92)
    store.save(rel, recorded_at=FIXED_TS)

    # Session 2 : un nouvel engine charge depuis le store
    engine2 = EratosOntologyEngine(store_path=store_path)
    loaded_rels = [
        r for r in engine2.graph._relations
        if r.relation_type == RelationType.EQUIVALENT_TO
        and r.source_id == "GE_PLQ"
        and r.target_id == "VD_PPA"
    ]
    assert len(loaded_rels) == 1
    assert loaded_rels[0].confidence == 0.92


def test_learn_auto_integrate_persists_to_store(tmp_path):
    """learn(auto_integrate=True) persiste les nouvelles EQUIVALENT_TO dans le store."""
    engine = EratosOntologyEngine(store_path=tmp_path / "store")
    engine.learn(auto_integrate=True)
    # PLQ≡PPA et IUS≡IUS et PDCom≡PDCom devraient être auto-validées (score ≥ 0.90)
    assert engine._store.count() >= 1


def test_learn_auto_integrate_idempotent(tmp_path):
    """Deux appels learn(auto_integrate=True) ne créent pas de doublons."""
    engine = EratosOntologyEngine(store_path=tmp_path / "store")
    engine.learn(auto_integrate=True)
    count_after_first = engine._store.count()
    engine.learn(auto_integrate=True)
    count_after_second = engine._store.count()
    assert count_after_first == count_after_second


def test_validate_proposal_persists(tmp_path):
    """validate_proposal(accept=True) persiste la relation dans le store."""
    engine = EratosOntologyEngine(store_path=tmp_path / "store")
    _, proposals = engine.learner.run(engine.graph, auto_integrate=False)

    # Trouver une proposition PLQ ≡ PPA
    plq_ppa = next(
        (p for p in proposals
         if {p.concept_a_id, p.concept_b_id} == {"GE_PLQ", "VD_PPA"}),
        None,
    )
    assert plq_ppa is not None, "Proposal PLQ≡PPA introuvable dans le seed"

    rel = engine.validate_proposal(plq_ppa, accept=True, notes="validé test")
    assert rel is not None
    assert engine._store.count() == 1

    stored = engine._store.load_all()[0]
    assert {stored.source_id, stored.target_id} == {"GE_PLQ", "VD_PPA"}


def test_validate_proposal_reject_not_persisted(tmp_path):
    """validate_proposal(accept=False) ne persiste rien."""
    engine = EratosOntologyEngine(store_path=tmp_path / "store")
    _, proposals = engine.learner.run(engine.graph, auto_integrate=False)
    plq_ppa = next(
        (p for p in proposals
         if {p.concept_a_id, p.concept_b_id} == {"GE_PLQ", "VD_PPA"}),
        None,
    )
    engine.validate_proposal(plq_ppa, accept=False, notes="rejeté test")
    assert engine._store.count() == 0


def test_feedback_loop_persisted_avoids_re_induction(tmp_path):
    """
    Si PLQ≡PPA est déjà dans le store, le graphe au boot la contient déjà.
    L'induction ne doit pas créer de doublon.
    """
    store_path = tmp_path / "store"
    store = OntologyRelationStore(store_path)
    store.save(_rel("GE_PLQ", "VD_PPA"), recorded_at=FIXED_TS)

    engine = EratosOntologyEngine(store_path=store_path)
    rels_before = sum(
        1 for r in engine.graph._relations
        if r.source_id == "GE_PLQ" and r.target_id == "VD_PPA"
        and r.relation_type == RelationType.EQUIVALENT_TO
    )
    # Le graphe seed + feedback loop ne doit avoir qu'une seule fois cette relation
    assert rels_before == 1
