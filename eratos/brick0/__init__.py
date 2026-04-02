"""Brick 0: fetch + orchestration foundation for Eratos."""

from .catalog import SourceConnector, SwissSourceCatalog
from .fetch import SwissGeoDataFetcher
from .ingest import IngestionBatchPlan, SourceIngestionJob, SourceIngestionPlanner
from .metadata import SourceLayerMetadata, SourceMetadataHarvester, SourceServiceMetadata
from .network_runner import (
    LiveExecutedJob,
    LiveIngestionRunResult,
    LiveSourceIngestionRunner,
)
from .orchestrator import (
    Brick0Orchestrator,
    EventEnvelope,
    EventType,
    InMemoryEventBus,
    ProcessingOrchestrator,
)
from .recommend import SourceRecommendation, SourceRecommendationEngine
from .runner import ExecutedJob, IngestionRunResult, SourceIngestionRunner
from .store import IngestionRunStore, StoredIngestionRun

__all__ = [
    "SwissSourceCatalog",
    "SourceConnector",
    "SourceRecommendation",
    "SourceRecommendationEngine",
    "SwissGeoDataFetcher",
    "SourceIngestionJob",
    "IngestionBatchPlan",
    "SourceIngestionPlanner",
    "SourceLayerMetadata",
    "SourceServiceMetadata",
    "SourceMetadataHarvester",
    "LiveExecutedJob",
    "LiveIngestionRunResult",
    "LiveSourceIngestionRunner",
    "ExecutedJob",
    "IngestionRunResult",
    "SourceIngestionRunner",
    "StoredIngestionRun",
    "IngestionRunStore",
    "EventType",
    "EventEnvelope",
    "InMemoryEventBus",
    "ProcessingOrchestrator",
    "Brick0Orchestrator",
]
