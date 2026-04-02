from __future__ import annotations

from fastapi.testclient import TestClient

from eratos.api.main import app


client = TestClient(app)


def _assert_v1_envelope(payload: dict) -> None:
    assert payload["api_version"] == "1.0"
    assert payload["status"] == "ok"
    assert payload["error"] is None
    assert isinstance(payload["request_id"], str)
    assert payload["request_id"]
    assert "data" in payload


def test_v1_health():
    response = client.get("/v1/health")
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert payload["data"]["status"] == "ok"


def test_v1_version():
    response = client.get("/v1/version")
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert payload["data"]["api_version"] == "1.0"
    assert payload["data"]["engine_bricks"] == 16
    assert payload["data"]["ontology_concepts"] >= 1


def test_v1_reason():
    response = client.post(
        "/v1/reason",
        json={
            "parcel_id": "CH976380396516",
            "metric": "IUS",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
                "energy_std": "THPE",
                "pdcom_densification": True,
            },
        },
    )
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert payload["data"]["query"] == "IUS"


def test_v1_reason_temporal():
    response = client.post(
        "/v1/reason/temporal",
        json={
            "parcel_id": "P_TEMP",
            "metric": "IUS",
            "facts": {
                "canton": "GE",
                "zone": "Zone5",
                "area_m2": 820,
            },
            "deposit_date": "2023-02-01",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert payload["data"]["query"] == "IUS"


def test_v1_compile():
    response = client.post(
        "/v1/compile",
        json={
            "parcel_id": "P_COMPILE",
            "facts": {"canton": "GE", "zone": "Zone5", "area_m2": 820},
            "include_predictions": False,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert payload["data"]["parcel_id"] == "P_COMPILE"


def test_v1_ontology_export_turtle():
    response = client.get("/v1/ontology/export/turtle")
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert payload["data"]["format"] == "turtle"
    assert isinstance(payload["data"]["content"], str)


def test_v1_ontology_query_sparql():
    response = client.post(
        "/v1/ontology/query/sparql",
        json={
            "query": """
            PREFIX er: <https://eratos.ai/ontology/>
            SELECT ?s WHERE { ?s a er:Concept . } LIMIT 2
            """
        },
    )
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert "rows" in payload["data"]


def test_v1_predict():
    response = client.get("/v1/predict/PARCEL_UNKNOWN")
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert isinstance(payload["data"], list)


def test_v1_report():
    response = client.post(
        "/v1/report",
        json={
            "parcel_id": "P_REPORT",
            "reasoning": {
                "query": "IUS",
                "parcel_id": "P_REPORT",
                "reasoning_steps": [],
                "final_decision": {"value": 0.25, "unit": "ratio", "confidence": 1.0, "source": "test"},
                "reservations": [],
            },
        },
    )
    assert response.status_code == 200
    payload = response.json()
    _assert_v1_envelope(payload)
    assert payload["data"]["executive_summary"]["decision"] in {"GO", "REVIEW", "NO_GO"}


def test_legacy_endpoints_still_work():
    health_response = client.get("/health")
    reason_response = client.post(
        "/reason",
        json={
            "parcel_id": "P_OLD",
            "metric": "IUS",
            "facts": {"canton": "GE", "zone": "Zone5", "area_m2": 820},
        },
    )
    assert health_response.status_code == 200
    assert reason_response.status_code == 200


def test_v1_request_id_is_unique_per_request():
    first = client.get("/v1/health").json()
    second = client.get("/v1/health").json()
    assert first["request_id"] != second["request_id"]
