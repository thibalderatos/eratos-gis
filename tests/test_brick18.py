"""Tests Brique 18 — Territorial Provenance Vocabulary (PROV Specialization)."""

from __future__ import annotations

import json
import pytest

from eratos.brick18.prov import (
    ERATOS_NS,
    ProvActivity,
    ProvAgent,
    ProvEntity,
    ProvRelation,
    ProvRelationType,
    TerritorialAgentType,
    TerritorialEntityType,
    TerritorialProvDocument,
    TerritorialProvMapper,
)


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

FIXED_TS = "2026-04-02T10:00:00+00:00"


def _entity(eid: str = "e:001", etype: TerritorialEntityType = TerritorialEntityType.SOURCE_RUN,
            label: str = "Source SITG", attrs: dict | None = None) -> ProvEntity:
    return ProvEntity(id=eid, entity_type=etype, label=label, attributes=attrs or {})


def _activity(aid: str = "act:001", label: str = "Inference LCI") -> ProvActivity:
    return ProvActivity(id=aid, label=label, start_time=FIXED_TS)


def _agent(agid: str = "agent:pipeline", label: str = "Eratos Pipeline") -> ProvAgent:
    return ProvAgent(id=agid, agent_type=TerritorialAgentType.AUTONOMOUS_AGENT, label=label)


def _full_doc() -> TerritorialProvDocument:
    doc = TerritorialProvDocument()
    doc.add_entity(_entity("e:001", TerritorialEntityType.SOURCE_RUN, "Run SITG"))
    doc.add_entity(_entity("e:002", TerritorialEntityType.CANONICAL_DATASET, "DS Parcelle"))
    doc.add_entity(_entity("e:003", TerritorialEntityType.REASONING_RESULT, "LCI Résultat"))
    doc.add_activity(_activity("act:001", "Inference"))
    doc.add_agent(_agent("ag:pipeline", "Eratos"))
    doc.add_relation(ProvRelation(
        relation_type=ProvRelationType.WAS_DERIVED_FROM,
        subject_id="e:002", object_id="e:001",
    ))
    doc.add_relation(ProvRelation(
        relation_type=ProvRelationType.WAS_GENERATED_BY,
        subject_id="e:003", object_id="act:001",
    ))
    doc.add_relation(ProvRelation(
        relation_type=ProvRelationType.USED,
        subject_id="act:001", object_id="e:002",
    ))
    return doc


# ════════════════════════════════════════════════════════════════
# TEST 1 — Création entités / activités / agents
# ════════════════════════════════════════════════════════════════

def test_entity_creation():
    e = _entity("e:src-001", TerritorialEntityType.SOURCE_RUN, "Ingestion SITG")
    assert e.id == "e:src-001"
    assert e.entity_type == TerritorialEntityType.SOURCE_RUN
    assert e.label == "Ingestion SITG"


def test_entity_all_types():
    for etype in TerritorialEntityType:
        e = ProvEntity(id=f"e:{etype.value}", entity_type=etype, label=etype.value)
        assert e.entity_type == etype


def test_activity_creation():
    a = ProvActivity(id="act:001", label="Inférence brick3",
                     start_time=FIXED_TS, end_time=FIXED_TS)
    assert a.id == "act:001"
    assert a.start_time == FIXED_TS
    assert a.end_time == FIXED_TS


def test_agent_creation():
    ag = ProvAgent(id="ag:eratos", agent_type=TerritorialAgentType.AUTONOMOUS_AGENT,
                   label="Eratos Pipeline v1")
    assert ag.agent_type == TerritorialAgentType.AUTONOMOUS_AGENT


def test_prov_relation_creation():
    rel = ProvRelation(
        relation_type=ProvRelationType.WAS_DERIVED_FROM,
        subject_id="e:002",
        object_id="e:001",
    )
    assert rel.relation_type == ProvRelationType.WAS_DERIVED_FROM
    assert rel.subject_id == "e:002"
    assert rel.object_id == "e:001"


def test_entity_with_attributes():
    e = ProvEntity(id="e:x", entity_type=TerritorialEntityType.TERRITORIAL_CONTEXT,
                   label="GE", attributes={"canton": "GE", "egrid": "CH12345"})
    assert e.attributes["canton"] == "GE"
    d = e.to_dict()
    assert d["attributes"]["canton"] == "GE"


# ════════════════════════════════════════════════════════════════
# TEST 2 — Document PROV déterministe
# ════════════════════════════════════════════════════════════════

def test_document_creation_empty():
    doc = TerritorialProvDocument()
    d = doc.to_dict()
    assert d["entities"] == []
    assert d["activities"] == []
    assert d["agents"] == []
    assert d["relations"] == []


def test_document_add_and_retrieve():
    doc = TerritorialProvDocument()
    doc.add_entity(_entity("e:001"))
    doc.add_activity(_activity("act:001"))
    doc.add_agent(_agent("ag:001"))
    assert len(doc.entities) == 1
    assert len(doc.activities) == 1
    assert len(doc.agents) == 1


def test_to_dict_sorted_by_id():
    doc = TerritorialProvDocument()
    doc.add_entity(_entity("e:zzz"))
    doc.add_entity(_entity("e:aaa"))
    d = doc.to_dict()
    ids = [e["id"] for e in d["entities"]]
    assert ids == sorted(ids)


def test_to_dict_all_required_keys():
    doc = _full_doc()
    d = doc.to_dict()
    for key in ("entities", "activities", "agents", "relations"):
        assert key in d


def test_document_to_dict_deterministic():
    doc1 = _full_doc()
    doc2 = _full_doc()
    assert doc1.to_dict() == doc2.to_dict()


# ════════════════════════════════════════════════════════════════
# TEST 3 — Mapping chaîne causale source_run → report → object
# ════════════════════════════════════════════════════════════════

FULL_CHAIN = [
    ("run:001",       "source_run",          "Ingestion SITG WFS"),
    ("ds:parc-001",   "canonical_dataset",   "Parcelle 1234 GE"),
    ("res:brick3-01", "reasoning_result",    "LCI Art.59 inference"),
    ("sim:brick6-01", "simulation_result",   "Optimisation SBP"),
    ("rep:001",       "report",              "Rapport investisseur"),
    ("obj:parc-001",  "territorial_object",  "Parcelle résultante"),
]


def test_map_chain_entity_count():
    mapper = TerritorialProvMapper()
    doc = mapper.map_chain(FULL_CHAIN)
    assert len(doc.entities) == 6


def test_map_chain_entity_types():
    mapper = TerritorialProvMapper()
    doc = mapper.map_chain(FULL_CHAIN)
    types = {e.entity_type for e in doc.entities}
    assert TerritorialEntityType.SOURCE_RUN in types
    assert TerritorialEntityType.REPORT in types
    assert TerritorialEntityType.TERRITORIAL_OBJECT in types


def test_map_chain_derivation_relations():
    mapper = TerritorialProvMapper()
    doc = mapper.map_chain(FULL_CHAIN, include_agent=False)
    derived = [r for r in doc.relations
               if r.relation_type == ProvRelationType.WAS_DERIVED_FROM]
    assert len(derived) == 5  # 6 étapes → 5 dérivations


def test_map_chain_attribution_relations():
    mapper = TerritorialProvMapper(agent_id="eratos:pipeline")
    doc = mapper.map_chain(FULL_CHAIN, include_agent=True)
    attributed = [r for r in doc.relations
                  if r.relation_type == ProvRelationType.WAS_ATTRIBUTED_TO]
    assert len(attributed) == 6  # une par entité


def test_map_chain_no_agent():
    mapper = TerritorialProvMapper()
    doc = mapper.map_chain(FULL_CHAIN, include_agent=False)
    assert len(doc.agents) == 0
    attributed = [r for r in doc.relations
                  if r.relation_type == ProvRelationType.WAS_ATTRIBUTED_TO]
    assert len(attributed) == 0


def test_map_with_activity_pattern():
    mapper = TerritorialProvMapper()
    doc = mapper.map_with_activity(
        input_entity_id="ds:001", input_entity_type="canonical_dataset",
        input_label="Dataset SITG",
        activity_id="act:inference", activity_label="Inférence LCI",
        output_entity_id="res:001", output_entity_type="reasoning_result",
        output_label="Résultat LCI",
        include_agent=False,
    )
    rels = {r.relation_type for r in doc.relations}
    assert ProvRelationType.USED in rels
    assert ProvRelationType.WAS_GENERATED_BY in rels
    assert len(doc.activities) == 1


# ════════════════════════════════════════════════════════════════
# TEST 4 — Métadonnées préservées
# ════════════════════════════════════════════════════════════════

def test_entity_metadata_preserved():
    attrs = {"canton": "GE", "egrid": "CH99999", "ius_max": 0.6}
    e = ProvEntity(id="e:001", entity_type=TerritorialEntityType.TERRITORIAL_CONTEXT,
                   label="Contexte GE", attributes=attrs)
    d = e.to_dict()
    assert d["attributes"]["canton"] == "GE"
    assert d["attributes"]["egrid"] == "CH99999"
    assert d["attributes"]["ius_max"] == 0.6


def test_chain_step_attributes_preserved():
    chain = [
        ("run:001", "source_run", "Run SITG", {"connector": "WFS", "records": 120}),
        ("ds:001",  "canonical_dataset", "DS", {}),
    ]
    mapper = TerritorialProvMapper()
    doc = mapper.map_chain(chain, include_agent=False)
    run_entity = next(e for e in doc.entities if e.id == "run:001")
    assert run_entity.attributes["connector"] == "WFS"
    assert run_entity.attributes["records"] == 120


def test_activity_metadata_preserved():
    a = ProvActivity(id="act:001", label="Process",
                     start_time=FIXED_TS, attributes={"brick": "brick3", "rules": 12})
    d = a.to_dict()
    assert d["attributes"]["brick"] == "brick3"
    assert d["start_time"] == FIXED_TS


def test_agent_metadata_preserved():
    ag = ProvAgent(id="ag:001", agent_type=TerritorialAgentType.ORGANIZATION,
                   label="République de Genève",
                   attributes={"canton": "GE", "url": "https://ge.ch"})
    d = ag.to_dict()
    assert d["attributes"]["canton"] == "GE"


def test_relation_attributes_preserved():
    rel = ProvRelation(
        relation_type=ProvRelationType.WAS_DERIVED_FROM,
        subject_id="e:002", object_id="e:001",
        attributes={"step": "materialization", "quality": 0.95},
    )
    d = rel.to_dict()
    assert d["attributes"]["step"] == "materialization"


# ════════════════════════════════════════════════════════════════
# TEST 5 — Export prov_json
# ════════════════════════════════════════════════════════════════

def test_prov_json_is_dict():
    doc = _full_doc()
    pj = doc.prov_json()
    assert isinstance(pj, dict)


def test_prov_json_has_prefix():
    doc = _full_doc()
    pj = doc.prov_json()
    assert "prefix" in pj
    assert "eratos" in pj["prefix"]
    assert pj["prefix"]["eratos"] == ERATOS_NS


def test_prov_json_has_entity_section():
    doc = TerritorialProvDocument()
    doc.add_entity(_entity("e:001"))
    pj = doc.prov_json()
    assert "entity" in pj
    assert "eratos:e:001" in pj["entity"]


def test_prov_json_has_activity_section():
    doc = TerritorialProvDocument()
    doc.add_activity(_activity("act:001"))
    pj = doc.prov_json()
    assert "activity" in pj
    assert "eratos:act:001" in pj["activity"]


def test_prov_json_entity_type_format():
    doc = TerritorialProvDocument()
    doc.add_entity(_entity("e:001", TerritorialEntityType.CANONICAL_DATASET))
    pj = doc.prov_json()
    entry = pj["entity"]["eratos:e:001"]
    assert "prov:type" in entry
    assert "canonical_dataset" in entry["prov:type"]["$"]


def test_prov_json_str_is_valid_json():
    doc = _full_doc()
    s = doc.prov_json_str()
    parsed = json.loads(s)
    assert "prefix" in parsed


def test_prov_json_relation_sections():
    doc = _full_doc()
    pj = doc.prov_json()
    # wasGeneratedBy et used sont dans _full_doc
    assert "wasGeneratedBy" in pj or "used" in pj


# ════════════════════════════════════════════════════════════════
# TEST 6 — Tri stable
# ════════════════════════════════════════════════════════════════

def test_entities_sorted_by_id():
    doc = TerritorialProvDocument()
    for eid in ["e:zzz", "e:aaa", "e:mmm"]:
        doc.add_entity(_entity(eid))
    d = doc.to_dict()
    ids = [e["id"] for e in d["entities"]]
    assert ids == sorted(ids)


def test_activities_sorted_by_id():
    doc = TerritorialProvDocument()
    for aid in ["act:z", "act:a", "act:m"]:
        doc.add_activity(ProvActivity(id=aid, label=aid))
    d = doc.to_dict()
    ids = [a["id"] for a in d["activities"]]
    assert ids == sorted(ids)


def test_agents_sorted_by_id():
    doc = TerritorialProvDocument()
    for agid in ["ag:z", "ag:a", "ag:m"]:
        doc.add_agent(ProvAgent(id=agid,
                                agent_type=TerritorialAgentType.SOFTWARE_AGENT,
                                label=agid))
    d = doc.to_dict()
    ids = [a["id"] for a in d["agents"]]
    assert ids == sorted(ids)


def test_relations_sorted_by_type_then_subject():
    doc = TerritorialProvDocument()
    doc.add_relation(ProvRelation(ProvRelationType.WAS_DERIVED_FROM, "e:z", "e:a"))
    doc.add_relation(ProvRelation(ProvRelationType.USED, "act:a", "e:a"))
    doc.add_relation(ProvRelation(ProvRelationType.WAS_DERIVED_FROM, "e:a", "e:z"))
    d = doc.to_dict()
    rels = d["relations"]
    keys = [(r["relation_type"], r["subject_id"]) for r in rels]
    assert keys == sorted(keys)


# ════════════════════════════════════════════════════════════════
# TEST 7 — Sérialisation stable
# ════════════════════════════════════════════════════════════════

def test_to_dict_identical_two_instances():
    doc1 = _full_doc()
    doc2 = _full_doc()
    assert doc1.to_dict() == doc2.to_dict()


def test_prov_json_identical_two_instances():
    doc1 = _full_doc()
    doc2 = _full_doc()
    assert doc1.prov_json() == doc2.prov_json()


def test_prov_json_str_byte_identical():
    doc1 = _full_doc()
    doc2 = _full_doc()
    assert doc1.prov_json_str() == doc2.prov_json_str()


def test_to_text_starts_with_document():
    doc = _full_doc()
    text = doc.to_text()
    assert text.startswith("document")
    assert text.endswith("endDocument")


def test_to_text_contains_entity_ids():
    doc = _full_doc()
    text = doc.to_text()
    assert "e:001" in text
    assert "e:002" in text


def test_to_text_contains_prov_keywords():
    doc = _full_doc()
    text = doc.to_text()
    assert "entity(" in text
    assert "activity(" in text
    assert "agent(" in text


def test_map_chain_prov_json_deterministic():
    mapper = TerritorialProvMapper(agent_id="eratos:pipeline")
    doc1 = mapper.map_chain(FULL_CHAIN)
    doc2 = mapper.map_chain(FULL_CHAIN)
    assert doc1.prov_json() == doc2.prov_json()
