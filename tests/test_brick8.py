"""Tests Brique 8 — Reporting / Investor Output Layer."""

from __future__ import annotations

import pytest

from eratos.brick8 import (
    Decision,
    EratosPayload,
    EratosReportingEngine,
)


# ════════════════════════════════════════════════════════════════
# PAYLOADS DE TEST
# ════════════════════════════════════════════════════════════════

def _reasoning_ok() -> dict:
    """Reasoning brick3 — cas faisable GE Zone5."""
    return {
        "query": "H_max_m",
        "parcel_id": "CH976380396516",
        "reasoning_steps": [
            {
                "step": 1,
                "rule": "LCI_GE_Z5_height_base",
                "source": "LCI GE Art.26 al.1",
                "conclusion": "H_max_m = 10.0 m",
                "status": "active",
                "certainty": 1.0,
                "defeated_by": "",
                "defeat_reason": "",
            },
            {
                "step": 2,
                "rule": "PLQ_height_override",
                "source": "PLQ approuvé CE GE",
                "conclusion": "H_max_m = 14.0 m",
                "status": "defeated",
                "certainty": 0.92,
                "defeated_by": "ATA_2019_roof_terrace_defeater",
                "defeat_reason": "ATA/2019/00832 — terrasse toiture",
            },
        ],
        "final_decision": {
            "value": 10.0,
            "unit": "m",
            "confidence": 1.0,
            "source": "LCI GE Art.26 al.1",
        },
        "reservations": [
            "[RÉSERVE] Harmonie du quartier (notion vague) — LCI GE Art.15",
        ],
    }


def _dsl_feasible() -> dict:
    return {
        "status": "feasible",
        "values": {"H": 7.0, "D": 6.0, "SBP": 128.0, "plot_area": 320.0, "IUS": 0.4},
        "objective": {"variable": "SBP", "value": 128.0},
        "active_constraints": ["height_limit", "setback_legal", "footprint_ius", "forest_buffer"],
        "violated_constraints": [],
        "audit_trail": [],
    }


def _dsl_infeasible() -> dict:
    return {
        "status": "infeasible",
        "values": {},
        "objective": None,
        "active_constraints": [],
        "violated_constraints": ["height_limit", "forest_buffer"],
        "audit_trail": ["→ INFEASIBLE"],
    }


def _predicted_constraints_ok() -> list[dict]:
    return [
        {"metric": "H_max_m",  "predicted_value": 10.0, "confidence": 0.85, "method": "knn_graph"},
        {"metric": "IUS",      "predicted_value": 0.25, "confidence": 0.78, "method": "knn_graph"},
    ]


def _predicted_constraints_uncertain() -> list[dict]:
    return [
        {"metric": "H_max_m", "predicted_value": 8.0, "confidence": 0.45, "method": "knn_graph"},
        {"metric": "IUS",     "predicted_value": 0.3, "confidence": 0.38, "method": "knn_graph"},
    ]


def _portfolio_ok() -> dict:
    return {
        "recommended": {
            "scenario_id": "SC_A",
            "label": "VEFA Zone5 GE",
            "rank": 1,
            "recommended": True,
            "score_normalized": 0.87,
            "roi_pct": 35.0,
            "marge_chf": 800_000.0,
            "marge_ratio": 0.25,
            "recommendation_reason": "ROI 35.0% | marge 25.0% | faible risque réglementaire",
        },
        "ranking": [],
    }


@pytest.fixture
def engine() -> EratosReportingEngine:
    return EratosReportingEngine()


@pytest.fixture
def full_payload() -> EratosPayload:
    return EratosPayload(
        parcel_id="CH976380396516",
        parcel_label="Parcelle de l'Enfer — VD Zone villa",
        reasoning=_reasoning_ok(),
        dsl_solution=_dsl_feasible(),
        predicted_constraints=_predicted_constraints_ok(),
        portfolio=_portfolio_ok(),
    )


# ════════════════════════════════════════════════════════════════
# TEST 1 — Rapport complet avec entrée consolidée
# ════════════════════════════════════════════════════════════════

def test_rapport_complet_structure(engine, full_payload):
    report = engine.generate(full_payload)
    d = report.to_dict()

    assert d["parcel_id"] == "CH976380396516"
    assert "executive_summary" in d
    assert "risks" in d
    assert "opportunities" in d
    assert "legal" in d
    assert "recommended_action" in d
    assert isinstance(d["audit_trail"], list)


def test_rapport_serialisable(engine, full_payload):
    """to_dict() doit retourner un dict JSON-compatible (pas d'objets Python)."""
    import json
    report = engine.generate(full_payload)
    # Ne doit pas lever d'exception
    serialized = json.dumps(report.to_dict(), ensure_ascii=False)
    assert len(serialized) > 100


# ════════════════════════════════════════════════════════════════
# TEST 2 — Executive summary présent et complet
# ════════════════════════════════════════════════════════════════

def test_executive_summary_present(engine, full_payload):
    report = engine.generate(full_payload)
    es = report.executive_summary

    assert es.headline != ""
    assert es.decision is not None
    assert len(es.summary_lines) >= 1


def test_executive_summary_contient_surface(engine, full_payload):
    report = engine.generate(full_payload)
    es = report.executive_summary

    assert es.constructible_m2 == pytest.approx(128.0, abs=1.0)
    # La surface doit apparaître dans les summary_lines
    surface_lines = [l for l in es.summary_lines if "128" in l or "m²" in l]
    assert len(surface_lines) >= 1


def test_executive_summary_contient_roi(engine, full_payload):
    report = engine.generate(full_payload)
    es = report.executive_summary

    assert es.roi_pct == pytest.approx(35.0, abs=0.1)


# ════════════════════════════════════════════════════════════════
# TEST 3 — Classification GO / REVIEW / NO-GO
# ════════════════════════════════════════════════════════════════

def test_decision_go(engine):
    """Confiance haute, risque bas, DSL feasible → GO."""
    payload = EratosPayload(
        parcel_id="TEST_GO",
        reasoning={
            "reasoning_steps": [],
            "final_decision": {"value": 10.0, "unit": "m", "confidence": 0.95, "source": "LCI"},
            "reservations": [],
        },
        dsl_solution=_dsl_feasible(),
        portfolio=_portfolio_ok(),
    )
    report = engine.generate(payload)
    assert report.executive_summary.decision == Decision.GO


def test_decision_no_go_infeasible(engine):
    """DSL infeasible → NO-GO."""
    payload = EratosPayload(
        parcel_id="TEST_NOGO",
        dsl_solution=_dsl_infeasible(),
    )
    report = engine.generate(payload)
    assert report.executive_summary.decision == Decision.NO_GO


def test_decision_no_go_low_confidence(engine):
    """Confiance juridique très basse → NO-GO."""
    payload = EratosPayload(
        parcel_id="TEST_NOGO_CONF",
        reasoning={
            "reasoning_steps": [],
            "final_decision": {"value": 5.0, "unit": "m", "confidence": 0.20, "source": "?"},
            "reservations": ["doute sérieux", "jurisprudence contradictoire", "recours probable"],
        },
        dsl_solution=_dsl_feasible(),
    )
    report = engine.generate(payload)
    assert report.executive_summary.decision == Decision.NO_GO


def test_decision_review(engine):
    """Confiance moyenne, risque modéré → REVIEW."""
    payload = EratosPayload(
        parcel_id="TEST_REVIEW",
        reasoning={
            "reasoning_steps": [],
            "final_decision": {"value": 10.0, "unit": "m", "confidence": 0.65, "source": "LCI"},
            "reservations": ["notion vague"],
        },
        dsl_solution=_dsl_feasible(),
    )
    report = engine.generate(payload)
    assert report.executive_summary.decision == Decision.REVIEW


def test_decision_in_dict(engine, full_payload):
    report = engine.generate(full_payload)
    d = report.to_dict()
    assert d["executive_summary"]["decision"] in ("GO", "REVIEW", "NO-GO")


# ════════════════════════════════════════════════════════════════
# TEST 4 — Risques extraits depuis contraintes prédites
# ════════════════════════════════════════════════════════════════

def test_risques_depuis_ml_incertain(engine):
    """Prédictions ML avec faible confiance → risques MEDIUM/LOW."""
    payload = EratosPayload(
        parcel_id="TEST_ML_RISK",
        predicted_constraints=_predicted_constraints_uncertain(),
        dsl_solution=_dsl_feasible(),
    )
    report = engine.generate(payload)
    ml_risks = [r for r in report.risks if r.source.startswith("brick4")]
    assert len(ml_risks) >= 1
    severities = {r.severity for r in ml_risks}
    assert severities <= {"HIGH", "MEDIUM", "LOW"}


def test_risque_infeasible_est_high(engine):
    """DSL infeasible → risque HIGH RISK_INFEASIBLE."""
    payload = EratosPayload(
        parcel_id="TEST_INFEAS_RISK",
        dsl_solution=_dsl_infeasible(),
    )
    report = engine.generate(payload)
    codes = [r.code for r in report.risks]
    assert "RISK_INFEASIBLE" in codes
    infeas = next(r for r in report.risks if r.code == "RISK_INFEASIBLE")
    assert infeas.severity == "HIGH"


def test_risques_tries_par_severite(engine, full_payload):
    """Les risques doivent être triés HIGH > MEDIUM > LOW."""
    report = engine.generate(full_payload)
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    severities = [order[r.severity] for r in report.risks]
    assert severities == sorted(severities)


def test_risque_reservation_brick3(engine):
    """Réservations brick3 → risques LOW/MEDIUM extraits."""
    payload = EratosPayload(
        parcel_id="TEST_RES",
        reasoning={
            "reasoning_steps": [],
            "final_decision": {"value": 10.0, "unit": "m", "confidence": 0.80, "source": "LCI"},
            "reservations": ["notion vague — Art.15 LCI GE"],
        },
        dsl_solution=_dsl_feasible(),
    )
    report = engine.generate(payload)
    res_risks = [r for r in report.risks if r.code == "RISK_RESERVATION"]
    assert len(res_risks) >= 1


# ════════════════════════════════════════════════════════════════
# TEST 5 — Opportunités extraites depuis DSL / portfolio
# ════════════════════════════════════════════════════════════════

def test_opportunite_surface_depuis_dsl(engine, full_payload):
    report = engine.generate(full_payload)
    codes = [o.code for o in report.opportunities]
    assert "OPP_SURFACE" in codes
    surf = next(o for o in report.opportunities if o.code == "OPP_SURFACE")
    assert "128" in surf.metric


def test_opportunite_roi_depuis_portfolio(engine, full_payload):
    report = engine.generate(full_payload)
    codes = [o.code for o in report.opportunities]
    assert "OPP_ROI" in codes
    roi_opp = next(o for o in report.opportunities if o.code == "OPP_ROI")
    assert "35" in roi_opp.metric


def test_opportunite_marge(engine, full_payload):
    report = engine.generate(full_payload)
    codes = [o.code for o in report.opportunities]
    assert "OPP_MARGE" in codes


def test_pas_opportunite_surface_si_infeasible(engine):
    """DSL infeasible → pas d'opportunité surface."""
    payload = EratosPayload(
        parcel_id="TEST_NO_OPP",
        dsl_solution=_dsl_infeasible(),
    )
    report = engine.generate(payload)
    codes = [o.code for o in report.opportunities]
    assert "OPP_SURFACE" not in codes


# ════════════════════════════════════════════════════════════════
# TEST 6 — Output déterministe
# ════════════════════════════════════════════════════════════════

def test_output_deterministe(engine, full_payload):
    """Deux appels identiques → même rapport."""
    r1 = engine.generate(full_payload).to_dict()
    r2 = engine.generate(full_payload).to_dict()

    assert r1["executive_summary"]["decision"] == r2["executive_summary"]["decision"]
    assert r1["executive_summary"]["confidence"] == r2["executive_summary"]["confidence"]
    assert [r["code"] for r in r1["risks"]] == [r["code"] for r in r2["risks"]]
    assert [o["code"] for o in r1["opportunities"]] == [o["code"] for o in r2["opportunities"]]
    assert r1["recommended_action"] == r2["recommended_action"]


def test_payload_minimal(engine):
    """Payload minimal (parcel_id seul) ne doit pas planter."""
    payload = EratosPayload(parcel_id="MINIMAL")
    report = engine.generate(payload)
    assert report.parcel_id == "MINIMAL"
    assert report.executive_summary.decision in (Decision.GO, Decision.REVIEW, Decision.NO_GO)
