from __future__ import annotations

from collections import defaultdict
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class EventType(str, Enum):
    DOCUMENT_RECEIVED = "Document_Received"
    TEXT_EXTRACTED = "Text_Extracted"
    RULE_STRUCTURED = "Rule_Structured"
    GRAPH_UPDATED = "Graph_Updated"


class DocumentReceivedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    source_uri: str
    territory: str
    document_type: str = "PLQ"


class TextExtractedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    source_document: str
    territory: str
    raw_text: str
    extracted_by: str = "brick6_vision"


class RuleStructuredPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    territory: str
    rules_count: int = 0
    rule_ids: list[str] = Field(default_factory=list)
    extracted_by: str = "brick1_nlp"


class GraphUpdatedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    territory: str
    impacted_plot_ids: list[str] = Field(default_factory=list)
    node_type: str = "PLQ"
    updated_by: str = "brick2_graph"


PAYLOAD_MODELS: dict[EventType, type[BaseModel]] = {
    EventType.DOCUMENT_RECEIVED: DocumentReceivedPayload,
    EventType.TEXT_EXTRACTED: TextExtractedPayload,
    EventType.RULE_STRUCTURED: RuleStructuredPayload,
    EventType.GRAPH_UPDATED: GraphUpdatedPayload,
}


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: EventType
    payload: dict[str, Any]
    producer: str
    schema_version: str = "1.0"

    def validate_payload(self) -> BaseModel:
        model = PAYLOAD_MODELS[self.event_type]
        return model.model_validate(self.payload)


EventHandler = Callable[[EventEnvelope], list[EventEnvelope]]


class InMemoryEventBus:
    """Minimal pub/sub bus with strict payload validation."""

    def __init__(self):
        self._handlers: dict[EventType, list[EventHandler]] = defaultdict(list)
        self._history: list[EventEnvelope] = []

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, envelope: EventEnvelope) -> list[EventEnvelope]:
        envelope.validate_payload()
        self._history.append(envelope)
        emitted: list[EventEnvelope] = []
        for handler in self._handlers.get(envelope.event_type, []):
            next_events = handler(envelope) or []
            for next_envelope in next_events:
                emitted.extend(self.publish(next_envelope))
            emitted.extend(next_events)
        return emitted

    @property
    def history(self) -> list[EventEnvelope]:
        return list(self._history)


class ProcessingOrchestrator:
    """
    Local event-driven orchestrator for the Eratos chain reaction.

    Chain:
      Document_Received -> Text_Extracted -> Rule_Structured -> Graph_Updated
    """

    def __init__(self, bus: InMemoryEventBus | None = None):
        self.bus = bus or InMemoryEventBus()
        self._register_default_handlers()

    def _register_default_handlers(self) -> None:
        self.bus.subscribe(EventType.DOCUMENT_RECEIVED, self._on_document_received)
        self.bus.subscribe(EventType.TEXT_EXTRACTED, self._on_text_extracted)
        self.bus.subscribe(EventType.RULE_STRUCTURED, self._on_rule_structured)

    def start_chain(self, payload: dict[str, Any], producer: str = "brick0_ingest") -> list[EventEnvelope]:
        envelope = EventEnvelope(
            event_type=EventType.DOCUMENT_RECEIVED,
            payload=payload,
            producer=producer,
        )
        return self.bus.publish(envelope)

    def _on_document_received(self, envelope: EventEnvelope) -> list[EventEnvelope]:
        payload = DocumentReceivedPayload.model_validate(envelope.payload)
        extracted_text = (
            f"PLQ {payload.document_id} for {payload.territory} "
            f"received from {payload.source_uri}"
        )
        return [
            EventEnvelope(
                event_type=EventType.TEXT_EXTRACTED,
                payload={
                    "document_id": payload.document_id,
                    "source_document": payload.source_uri,
                    "territory": payload.territory,
                    "raw_text": extracted_text,
                    "extracted_by": "brick6_vision",
                },
                producer="brick0_orchestrator",
            )
        ]

    def _on_text_extracted(self, envelope: EventEnvelope) -> list[EventEnvelope]:
        payload = TextExtractedPayload.model_validate(envelope.payload)
        synthetic_rule_id = f"{payload.territory}_{payload.document_id}_RULE_1"
        return [
            EventEnvelope(
                event_type=EventType.RULE_STRUCTURED,
                payload={
                    "document_id": payload.document_id,
                    "territory": payload.territory,
                    "rules_count": 1,
                    "rule_ids": [synthetic_rule_id],
                    "extracted_by": "brick1_nlp",
                },
                producer="brick0_orchestrator",
            )
        ]

    def _on_rule_structured(self, envelope: EventEnvelope) -> list[EventEnvelope]:
        payload = RuleStructuredPayload.model_validate(envelope.payload)
        impacted_plot_ids = [
            f"{payload.territory}_PLOT_{payload.document_id}_001",
            f"{payload.territory}_PLOT_{payload.document_id}_002",
        ]
        return [
            EventEnvelope(
                event_type=EventType.GRAPH_UPDATED,
                payload={
                    "document_id": payload.document_id,
                    "territory": payload.territory,
                    "impacted_plot_ids": impacted_plot_ids,
                    "node_type": "PLQ",
                    "updated_by": "brick2_graph",
                },
                producer="brick0_orchestrator",
            )
        ]


class Brick0Orchestrator:
    """Convenience facade with audit-friendly chain execution."""

    def __init__(self):
        self.processing = ProcessingOrchestrator()

    def orchestrate_document(self, document_id: str, source_uri: str, territory: str) -> dict[str, Any]:
        try:
            self.processing.start_chain(
                {
                    "document_id": document_id,
                    "source_uri": source_uri,
                    "territory": territory,
                    "document_type": "PLQ",
                }
            )
        except ValidationError as exc:
            return {
                "status": "rejected",
                "error": str(exc),
                "events": [],
            }

        events = [
            {
                "event_type": item.event_type.value,
                "producer": item.producer,
                "payload": item.payload,
            }
            for item in self.processing.bus.history
        ]
        return {
            "status": "processed",
            "events": events,
            "final_event": events[-1] if events else None,
        }
