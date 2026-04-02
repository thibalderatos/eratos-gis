import pytest
from pydantic import ValidationError

from eratos.brick0.orchestrator import (
    Brick0Orchestrator,
    EventEnvelope,
    EventType,
    InMemoryEventBus,
    ProcessingOrchestrator,
)


def test_orchestration_chain_emits_expected_event_sequence():
    orchestrator = Brick0Orchestrator()

    result = orchestrator.orchestrate_document(
        document_id="PLQ-001",
        source_uri="https://ge.example/plq-001.pdf",
        territory="GE",
    )

    assert result["status"] == "processed"
    assert [event["event_type"] for event in result["events"]] == [
        "Document_Received",
        "Text_Extracted",
        "Rule_Structured",
        "Graph_Updated",
    ]


def test_graph_updated_contains_impacted_plots():
    orchestrator = Brick0Orchestrator()

    result = orchestrator.orchestrate_document(
        document_id="PLQ-002",
        source_uri="https://ge.example/plq-002.pdf",
        territory="GE",
    )

    final_event = result["final_event"]
    assert final_event["event_type"] == "Graph_Updated"
    assert len(final_event["payload"]["impacted_plot_ids"]) == 2


def test_event_bus_rejects_invalid_payload_contract():
    bus = InMemoryEventBus()
    invalid = EventEnvelope(
        event_type=EventType.DOCUMENT_RECEIVED,
        payload={"document_id": "X", "territory": "GE"},
        producer="test",
    )

    with pytest.raises(ValidationError):
        bus.publish(invalid)


def test_processing_orchestrator_history_is_audit_friendly():
    processing = ProcessingOrchestrator()

    processing.start_chain(
        {
            "document_id": "PLQ-003",
            "source_uri": "https://ge.example/plq-003.pdf",
            "territory": "GE",
            "document_type": "PLQ",
        }
    )

    history = processing.bus.history
    assert len(history) == 4
    assert history[0].producer == "brick0_ingest"
    assert history[-1].event_type == EventType.GRAPH_UPDATED
