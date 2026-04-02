from fastapi.testclient import TestClient

from eratos.api.main import app


ART59_SAMPLE = """
Art. 59 - Indice d'utilisation du sol
1 La surface de plancher ne peut excéder 25% de la surface de la parcelle.
2 Cette surface peut être augmentée à 27.5% lorsque la construction répond au standard HPE.
"""


def test_compile_endpoint_aggregates_temporal_reasoning_nlp_and_predictions():
    client = TestClient(app)

    response = client.post(
        "/compile",
        json={
            "parcel_id": "P_TARGET",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
                "energy_std": "standard",
                "pdcom_densification": False,
                "plq_height_m": None,
                "roof_type": "standard",
            },
            "deposit_date": "2021-06-15",
            "raw_text": ART59_SAMPLE,
            "source_document": "LCI_GE_Art59_sample.txt",
            "territory": "GE",
            "include_predictions": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["parcel_id"] == "P_TARGET"
    assert payload["territory"] == "GE"
    assert payload["reasoning_report"]["queries"]["IUS"]["final_decision"]["value"] == 0.20
    assert payload["extracted_rules"]["rules_extracted"] >= 1
    assert any(item["object_node"] == "ISOS" for item in payload["predicted_constraints"])
    assert payload["prediction_error"] == ""


def test_compile_endpoint_handles_unknown_prediction_parcel_gracefully():
    client = TestClient(app)

    response = client.post(
        "/compile",
        json={
            "parcel_id": "UNKNOWN_PARCEL",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
                "energy_std": "THPE",
                "pdcom_densification": True,
                "plq_height_m": None,
                "roof_type": "standard",
            },
            "include_predictions": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["reasoning_report"]["queries"]["IUS"]["final_decision"]["value"] == 0.48
    assert payload["predicted_constraints"] == []
    assert payload["prediction_error"]
