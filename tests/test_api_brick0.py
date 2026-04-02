from fastapi.testclient import TestClient

from eratos.api.main import app


def test_orchestrate_document_endpoint_emits_full_chain():
    client = TestClient(app)

    response = client.post(
        "/orchestrate/document",
        json={
            "document_id": "PLQ-API-001",
            "source_uri": "https://ge.example/plq-api-001.pdf",
            "territory": "GE",
            "document_type": "PLQ",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "processed"
    assert payload["final_event"]["event_type"] == "Graph_Updated"
    assert [event["event_type"] for event in payload["events"][-4:]] == [
        "Document_Received",
        "Text_Extracted",
        "Rule_Structured",
        "Graph_Updated",
    ]


def test_orchestrate_document_endpoint_rejects_invalid_payload():
    client = TestClient(app)

    response = client.post(
        "/orchestrate/document",
        json={
            "document_id": "PLQ-API-002",
            "territory": "GE",
        },
    )

    assert response.status_code == 422
