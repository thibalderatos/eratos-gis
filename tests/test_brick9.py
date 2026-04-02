"""Tests Brique 9 — ChangeAlert / Monitoring / Impact Analysis."""

from __future__ import annotations

import pytest

from eratos.brick9 import (
    ChangeAlert,
    ChangeAlertEngine,
    ChangeEvent,
    EventType,
    ImpactAssessment,
    RuleKind,
    Severity,
    WatchedObject,
)


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

@pytest.fixture
def engine() -> ChangeAlertEngine:
    return ChangeAlertEngine()


def _parcel(
    pid: str,
    canton: str = "GE",
    zone: str = "Zone5",
    metrics: list[str] | None = None,
    rules: list[str] | None = None,
    graph_nodes: list[str] | None = None,
    label: str = "",
) -> WatchedObject:
    return WatchedObject(
        object_id=pid,
        object_type="parcel",
        label=label or pid,
        canton=canton,
        zone=zone,
        metrics_used=metrics or ["H_max_m", "IUS"],
        active_rules=rules or [],
        graph_nodes=graph_nodes or [],
    )


# ════════════════════════════════════════════════════════════════
# TEST 1 — Changement de règle → alerte
# ════════════════════════════════════════════════════════════════

def test_rule_modified_direct_match(engine):
    """Règle active sur la parcelle modifiée → alerte HIGH ou MEDIUM."""
    event = ChangeEvent(
        event_id="EVT_001",
        event_type=EventType.RULE_MODIFIED,
        rule_id="LCI_GE_Z5_height_base",
        rule_kind=RuleKind.STRICT,
        affected_cantons=["GE"],
        affected_metrics=["H_max_m"],
    )
    watched = [
        _parcel("CH_A", rules=["LCI_GE_Z5_height_base", "LCI_GE_Art59_IUS_base"]),
        _parcel("CH_B", canton="VD"),   # autre canton → non impacté directement
    ]
    result = engine.assess(event, watched)

    ids = result.impacted_object_ids
    assert "CH_A" in ids

    alert_a = next(a for a in result.alerts if a.object_id == "CH_A")
    assert alert_a.severity == Severity.HIGH   # règle STRICT


def test_rule_modified_canton_metric_match(engine):
    """Même canton + même métrique sans règle directe → MEDIUM."""
    event = ChangeEvent(
        event_id="EVT_002",
        event_type=EventType.RULE_MODIFIED,
        rule_id="LCI_GE_NEW_RULE",
        rule_kind=RuleKind.DEFEASIBLE,
        affected_cantons=["GE"],
        affected_metrics=["IUS"],
    )
    watched = [_parcel("CH_C", rules=[])]   # règle non active mais même canton + métrique
    result = engine.assess(event, watched)

    assert "CH_C" in result.impacted_object_ids
    alert = next(a for a in result.alerts if a.object_id == "CH_C")
    assert alert.severity in (Severity.HIGH, Severity.MEDIUM)


def test_new_rule_different_canton_no_alert(engine):
    """Règle dans un autre canton → pas d'alerte."""
    event = ChangeEvent(
        event_id="EVT_003",
        event_type=EventType.NEW_RULE,
        rule_id="LATC_VD_NEW",
        rule_kind=RuleKind.DEFEASIBLE,
        affected_cantons=["VD"],
        affected_metrics=["IUS"],
    )
    watched = [_parcel("CH_GE", canton="GE")]
    result = engine.assess(event, watched)

    assert "CH_GE" not in result.impacted_object_ids


def test_rule_removed_defeater_is_high(engine):
    """Règle DEFEATER supprimée sur parcelle active → HIGH."""
    event = ChangeEvent(
        event_id="EVT_004",
        event_type=EventType.RULE_REMOVED,
        rule_id="ATA_2019_roof_terrace_defeater",
        rule_kind=RuleKind.DEFEATER,
        affected_cantons=["GE"],
        affected_metrics=["H_max_m"],
    )
    watched = [_parcel("CH_D", rules=["ATA_2019_roof_terrace_defeater"])]
    result = engine.assess(event, watched)

    alert = next(a for a in result.alerts if a.object_id == "CH_D")
    assert alert.severity == Severity.HIGH


# ════════════════════════════════════════════════════════════════
# TEST 2 — Graph update → parcelles impactées
# ════════════════════════════════════════════════════════════════

def test_graph_update_shared_node_high(engine):
    """Nœud graphe partagé → HIGH."""
    event = ChangeEvent(
        event_id="EVT_005",
        event_type=EventType.GRAPH_UPDATE,
        graph_nodes=["zone:Zone5", "commune:Carouge"],
        affected_cantons=["GE"],
    )
    watched = [
        _parcel("CH_E", graph_nodes=["zone:Zone5", "canton:GE"]),   # nœud partagé
        _parcel("CH_F", graph_nodes=["zone:Zone4B"]),                # pas de nœud partagé
        _parcel("CH_G", canton="GE", graph_nodes=[]),                # canton uniquement
    ]
    result = engine.assess(event, watched)

    alert_e = next(a for a in result.alerts if a.object_id == "CH_E")
    assert alert_e.severity == Severity.HIGH

    # CH_F hors canton GE par défaut mais pas de nœud partagé → LOW (même canton GE)
    # CH_G canton GE, pas de nœud partagé → LOW
    impacted = result.impacted_object_ids
    assert "CH_E" in impacted


def test_graph_update_canton_only_low(engine):
    """Même canton sans nœud partagé → LOW."""
    event = ChangeEvent(
        event_id="EVT_006",
        event_type=EventType.GRAPH_UPDATE,
        graph_nodes=["commune:Meyrin"],
        affected_cantons=["GE"],
    )
    watched = [_parcel("CH_H", canton="GE", graph_nodes=["commune:Carouge"])]
    result = engine.assess(event, watched)

    assert "CH_H" in result.impacted_object_ids
    alert = next(a for a in result.alerts if a.object_id == "CH_H")
    assert alert.severity == Severity.LOW


def test_graph_update_no_match(engine):
    """Canton différent, pas de nœud partagé → aucune alerte."""
    event = ChangeEvent(
        event_id="EVT_007",
        event_type=EventType.GRAPH_UPDATE,
        graph_nodes=["commune:Lausanne"],
        affected_cantons=["VD"],
    )
    watched = [_parcel("CH_I", canton="GE", graph_nodes=["commune:Carouge"])]
    result = engine.assess(event, watched)

    assert "CH_I" not in result.impacted_object_ids


# ════════════════════════════════════════════════════════════════
# TEST 3 — PLQ event → alertes sur plusieurs parcelles
# ════════════════════════════════════════════════════════════════

def test_plq_direct_parcel_high(engine):
    """Parcelle nommée dans le PLQ → HIGH."""
    event = ChangeEvent(
        event_id="EVT_PLQ_001",
        event_type=EventType.PLQ_RECEIVED,
        rule_id="PLQ_CAROUGE_2025",
        source="PLQ Carouge approuvé CE 2025",
        affected_cantons=["GE"],
        affected_zones=["Zone5"],
        named_parcels=["CH_J", "CH_K"],
    )
    watched = [
        _parcel("CH_J"),
        _parcel("CH_K"),
        _parcel("CH_L", zone="Zone5"),    # même zone → MEDIUM
        _parcel("CH_M", canton="GE", zone="Zone4B"),  # même canton → LOW
    ]
    result = engine.assess(event, watched)

    assert "CH_J" in result.impacted_object_ids
    assert "CH_K" in result.impacted_object_ids
    assert "CH_L" in result.impacted_object_ids

    alert_j = next(a for a in result.alerts if a.object_id == "CH_J")
    alert_l = next(a for a in result.alerts if a.object_id == "CH_L")

    assert alert_j.severity == Severity.HIGH
    assert alert_l.severity == Severity.MEDIUM


def test_plq_zone_match_medium(engine):
    """PLQ sur zone → MEDIUM pour parcelles de même zone non nommées."""
    event = ChangeEvent(
        event_id="EVT_PLQ_002",
        event_type=EventType.PLQ_RECEIVED,
        rule_id="PLQ_LANCY",
        affected_cantons=["GE"],
        affected_zones=["Zone4B"],
        named_parcels=[],
    )
    watched = [
        _parcel("CH_N", zone="Zone4B"),
        _parcel("CH_O", zone="Zone5"),   # zone différente → LOW (même canton)
    ]
    result = engine.assess(event, watched)

    alert_n = next(a for a in result.alerts if a.object_id == "CH_N")
    assert alert_n.severity == Severity.MEDIUM

    alert_o = next(a for a in result.alerts if a.object_id == "CH_O")
    assert alert_o.severity == Severity.LOW


def test_plq_multiple_parcels_all_impacted(engine):
    """PLQ nommant 3 parcelles → 3 alertes HIGH."""
    event = ChangeEvent(
        event_id="EVT_PLQ_003",
        event_type=EventType.PLQ_RECEIVED,
        rule_id="PLQ_MULTI",
        affected_cantons=["GE"],
        affected_zones=[],
        named_parcels=["P1", "P2", "P3"],
    )
    watched = [_parcel(f"P{i}") for i in range(1, 4)]
    result = engine.assess(event, watched)

    assert len(result.impacted_object_ids) == 3
    high_alerts = result.by_severity(Severity.HIGH)
    assert len(high_alerts) == 3


# ════════════════════════════════════════════════════════════════
# TEST 4 — Déduplication
# ════════════════════════════════════════════════════════════════

def test_deduplication_same_alert_twice(engine):
    """Deux événements produisant la même alerte (même clé) → une seule alerte."""
    event = ChangeEvent(
        event_id="EVT_DUP",
        event_type=EventType.RULE_MODIFIED,
        rule_id="LCI_GE_Z5_height_base",
        rule_kind=RuleKind.STRICT,
        affected_cantons=["GE"],
        affected_metrics=["H_max_m"],
    )
    watched = [_parcel("CH_DUP", rules=["LCI_GE_Z5_height_base"])]

    # Deux événements identiques → batch
    result = engine.assess_batch([event, event], watched)
    dup_alerts = [a for a in result.alerts if a.object_id == "CH_DUP"]
    assert len(dup_alerts) == 1


def test_deduplication_keeps_highest_severity(engine):
    """En cas de doublon (même alert_id), garder le plus sévère."""
    from eratos.brick9.change_alert import ImpactAnalyzer, ChangeAlert, EventType

    alert_medium = ChangeAlert(
        alert_id="abc123",
        event_id="E1",
        object_id="OBJ",
        object_label="OBJ",
        severity=Severity.MEDIUM,
        reason="medium",
        rule_id="R",
        event_type=EventType.RULE_MODIFIED,
    )
    alert_high = ChangeAlert(
        alert_id="abc123",   # même ID
        event_id="E1",
        object_id="OBJ",
        object_label="OBJ",
        severity=Severity.HIGH,
        reason="high",
        rule_id="R",
        event_type=EventType.RULE_MODIFIED,
    )
    deduped = ImpactAnalyzer._deduplicate([alert_medium, alert_high])
    assert len(deduped) == 1
    assert deduped[0].severity == Severity.HIGH


def test_no_duplicate_objects_in_impacted_list(engine):
    """impacted_object_ids ne contient pas de doublons."""
    event = ChangeEvent(
        event_id="EVT_NODUP",
        event_type=EventType.PLQ_RECEIVED,
        rule_id="PLQ_X",
        affected_cantons=["GE"],
        affected_zones=["Zone5"],
        named_parcels=["CH_Z"],
    )
    watched = [_parcel("CH_Z", zone="Zone5")]   # nommé ET même zone → 1 seule alerte
    result = engine.assess(event, watched)

    assert result.impacted_object_ids.count("CH_Z") == 1


# ════════════════════════════════════════════════════════════════
# TEST 5 — Tri par sévérité
# ════════════════════════════════════════════════════════════════

def test_alerts_sorted_high_first(engine):
    """Les alertes doivent être triées HIGH > MEDIUM > LOW."""
    event = ChangeEvent(
        event_id="EVT_SORT",
        event_type=EventType.PLQ_RECEIVED,
        rule_id="PLQ_SORT",
        affected_cantons=["GE"],
        affected_zones=["Zone5"],
        named_parcels=["CH_HIGH"],
    )
    watched = [
        _parcel("CH_HIGH", zone="Zone5"),          # HIGH (nommée) + MEDIUM (zone) → HIGH
        _parcel("CH_MED", zone="Zone5"),            # MEDIUM (zone)
        _parcel("CH_LOW", zone="Zone4B"),           # LOW (canton seul)
    ]
    result = engine.assess(event, watched)

    sev_order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
    severities = [sev_order[a.severity] for a in result.alerts]
    assert severities == sorted(severities)


def test_by_severity_filter(engine):
    """ImpactAssessment.by_severity() filtre correctement."""
    event = ChangeEvent(
        event_id="EVT_FILTER",
        event_type=EventType.PLQ_RECEIVED,
        rule_id="PLQ_F",
        affected_cantons=["GE"],
        affected_zones=["Zone5"],
        named_parcels=["CH_HIGH2"],
    )
    watched = [
        _parcel("CH_HIGH2"),
        _parcel("CH_LOW2", zone="Zone4B"),
    ]
    result = engine.assess(event, watched)

    highs = result.by_severity(Severity.HIGH)
    lows  = result.by_severity(Severity.LOW)

    assert all(a.severity == Severity.HIGH for a in highs)
    assert all(a.severity == Severity.LOW  for a in lows)


# ════════════════════════════════════════════════════════════════
# TEST 6 — Output déterministe
# ════════════════════════════════════════════════════════════════

def test_output_deterministe_same_input(engine):
    """Deux appels identiques → même résultat."""
    event = ChangeEvent(
        event_id="EVT_DET",
        event_type=EventType.RULE_MODIFIED,
        rule_id="LCI_GE_Z5_height_base",
        rule_kind=RuleKind.STRICT,
        affected_cantons=["GE"],
        affected_metrics=["H_max_m"],
    )
    watched = [
        _parcel("CH_X", rules=["LCI_GE_Z5_height_base"]),
        _parcel("CH_Y", canton="GE"),
    ]
    r1 = engine.assess(event, watched)
    r2 = engine.assess(event, watched)

    assert r1.impacted_object_ids == r2.impacted_object_ids
    assert [a.alert_id for a in r1.alerts] == [a.alert_id for a in r2.alerts]
    assert [a.severity.value for a in r1.alerts] == [a.severity.value for a in r2.alerts]
    assert r1.summary == r2.summary


def test_alert_id_is_deterministic():
    """alert_id = hash(event_id, object_id, rule_id) — stable entre appels."""
    from eratos.brick9.change_alert import ImpactAnalyzer
    id1 = ImpactAnalyzer._make_id("EVT_1", "CH_A", "RULE_X")
    id2 = ImpactAnalyzer._make_id("EVT_1", "CH_A", "RULE_X")
    assert id1 == id2
    assert len(id1) == 12


def test_batch_deterministe(engine):
    """assess_batch avec même liste d'événements → même résultat."""
    events = [
        ChangeEvent("E1", EventType.RULE_MODIFIED, rule_id="R1",
                    rule_kind=RuleKind.STRICT, affected_cantons=["GE"],
                    affected_metrics=["H_max_m"]),
        ChangeEvent("E2", EventType.PLQ_RECEIVED, rule_id="PLQ1",
                    affected_cantons=["GE"], affected_zones=["Zone5"],
                    named_parcels=["CH_BATCH"]),
    ]
    watched = [
        _parcel("CH_BATCH", rules=["R1"]),
        _parcel("CH_OTHER", canton="GE"),
    ]
    r1 = engine.assess_batch(events, watched)
    r2 = engine.assess_batch(events, watched)

    assert r1.impacted_object_ids == r2.impacted_object_ids
    assert r1.summary == r2.summary
