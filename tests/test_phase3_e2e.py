from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app


client = TestClient(app)


def _compile_hmax(parcel_id: str, facts: dict[str, object]) -> tuple[dict[str, object], dict[str, object]]:
    response = client.post(
        "/compile",
        json={
            "parcel_id": parcel_id,
            "facts": facts,
            "include_predictions": False,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    report = payload["reasoning_report"]["queries"]["H_max_m"]
    return payload, report


def test_e2e_ge_zone5_standard() -> None:
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "standard",
        "pdcom_densification": False,
        "plq_height_m": None,
        "roof_type": "standard",
    }

    compile_payload, hmax_report = _compile_hmax("CH-E2E-001", facts)

    assert compile_payload["parcel_id"] == "CH-E2E-001"
    assert hmax_report["query"] == "H_max_m"
    assert hmax_report["final_decision"]["value"] == 10.0

    report_response = client.post(
        "/report",
        json={
            "parcel_id": "CH-E2E-001",
            "reasoning": hmax_report,
            "predicted_constraints": [],
        },
    )
    assert report_response.status_code == 200
    report_payload = report_response.json()
    assert report_payload["executive_summary"]["decision"] in {"GO", "REVIEW", "NO_GO"}


def test_e2e_ge_plq_override() -> None:
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "standard",
        "pdcom_densification": False,
        "plq_height_m": 14.0,
        "roof_type": "standard",
    }

    _, hmax_report = _compile_hmax("CH-E2E-002", facts)

    assert hmax_report["final_decision"]["value"] == 14.0


def test_e2e_gd07_jurisprudence_defeats_plq() -> None:
    facts = {
        "canton": "GE",
        "zone": "Zone5",
        "area_m2": 820,
        "energy_std": "standard",
        "pdcom_densification": False,
        "plq_height_m": 14.0,
        "roof_type": "terrasse",
    }

    _, hmax_report = _compile_hmax("CH-E2E-GD07", facts)

    assert hmax_report["final_decision"]["value"] == 10.0
    assert any(
        step.get("defeated_by") == "ATA_2019_roof_terrace_defeater"
        for step in hmax_report["reasoning_steps"]
    )


def test_e2e_missing_canton_returns_reservations() -> None:
    facts = {
        "zone": "Zone5",
        "area_m2": 820,
    }

    response = client.post(
        "/compile",
        json={
            "parcel_id": "CH-E2E-MISSING-CANTON",
            "facts": facts,
            "include_predictions": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    hmax_report = payload["reasoning_report"]["queries"]["H_max_m"]
    assert hmax_report["reasoning_steps"] == []
    assert hmax_report["reservations"]
    assert "Aucune règle applicable" in hmax_report["reservations"][0]


def test_e2e_unknown_zone_keeps_uncertainty_visible() -> None:
    facts = {
        "canton": "GE",
        "zone": "ZoneUnknown",
        "area_m2": 820,
    }

    response = client.post(
        "/compile",
        json={
            "parcel_id": "CH-E2E-UNKNOWN-ZONE",
            "facts": facts,
            "include_predictions": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    hmax_report = payload["reasoning_report"]["queries"]["H_max_m"]
    assert hmax_report["reasoning_steps"] == []
    assert hmax_report["final_decision"]["confidence"] == 0.0
    assert hmax_report["reservations"]


def test_e2e_ontology_then_reason() -> None:
    ontology_response = client.post("/ontology/learn", params={"auto_integrate": True})
    assert ontology_response.status_code == 200
    ontology_payload = ontology_response.json()
    assert ontology_payload["concepts_count"] >= 1

    response = client.post(
        "/reason",
        json={
            "parcel_id": "CH-E2E-ONTOLOGY",
            "metric": "H_max_m",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["final_decision"]["value"] == 10.0
    assert payload["reasoning_steps"]
