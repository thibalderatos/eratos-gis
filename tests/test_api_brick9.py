from fastapi.testclient import TestClient

from eratos.api.main import app


def test_alerts_assess_endpoint_returns_impacted_objects():
    client = TestClient(app)

    response = client.post(
        "/alerts/assess",
        json={
            "event": {
                "event_id": "EVT-001",
                "event_type": "rule_modified",
                "rule_id": "LCI_GE_Z5_height_base",
                "rule_kind": "defeasible",
                "affected_cantons": ["GE"],
                "affected_zones": ["Zone5"],
                "affected_metrics": ["H_max_m"],
                "source": "LCI GE Art.26 al.1",
            },
            "watched_objects": [
                {
                    "object_id": "P1",
                    "object_type": "parcel",
                    "label": "Parcelle 1",
                    "canton": "GE",
                    "zone": "Zone5",
                    "metrics_used": ["H_max_m", "IUS"],
                },
                {
                    "object_id": "P2",
                    "object_type": "parcel",
                    "label": "Parcelle 2",
                    "canton": "VD",
                    "zone": "ZoneVilla",
                    "metrics_used": ["IUS"],
                },
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["impacted_objects"] == ["P1"]
    assert payload["alerts"][0]["severity"] in {"HIGH", "MEDIUM", "LOW"}


def test_compile_full_endpoint_returns_investor_report_and_all_sections():
    client = TestClient(app)

    response = client.post(
        "/compile/full",
        json={
            "parcel_id": "P_TARGET",
            "parcel_label": "Parcelle demo",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
                "energy_std": "THPE",
                "pdcom_densification": True,
                "plq_height_m": None,
                "roof_type": "standard",
            },
            "deposit_date": "2023-03-01",
            "raw_text": "Art. 59\n1 La surface de plancher ne peut excéder 25% de la surface de la parcelle.",
            "source_document": "LCI_GE_sample.txt",
            "dsl_text": "var H [0..7]\nvar D [0..30]\nvar SBP [0..5000]\nvar plot_area [320..320]\nvar IUS [0.4..0.4]\nconstraint height_limit: H <= 7\nconstraint setback_legal: D >= max(4.0, H / 3)\nconstraint footprint_ius: SBP <= IUS * plot_area\nconstraint forest_buffer: D >= 6\nconstraint sbp_positive: SBP >= 0\nmaximize SBP",
            "scenarios": [
                {
                    "id": "SAFE",
                    "label": "Safe",
                    "surface_m2": 850,
                    "cout_construction_chf": 2000000,
                    "revenu_projete_chf": 2800000,
                    "risque_reglementaire": 0.10,
                    "confiance_juridique": 0.90,
                    "notes": "Scenario prudent",
                }
            ],
            "change_event": {
                "event_id": "EVT-002",
                "event_type": "plq_received",
                "rule_id": "PLQ_DEMO",
                "affected_cantons": ["GE"],
                "affected_zones": ["Zone5"],
                "affected_metrics": ["H_max_m", "IUS"],
                "named_parcels": ["P_TARGET"],
                "source": "PLQ demo",
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["reasoning_report"]["queries"]["IUS"]["final_decision"]["value"] == 0.48
    assert payload["dsl_solution"]["status"] == "feasible"
    assert payload["portfolio"]["recommended"]["scenario_id"] == "SAFE"
    assert payload["change_alerts"]["alerts"]
    assert payload["investor_report"]["executive_summary"]["decision"] in {"GO", "REVIEW", "NO-GO"}
