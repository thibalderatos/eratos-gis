from __future__ import annotations

from datetime import date
from typing import Any, Literal, Optional, Union
from uuid import uuid4

import requests
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from eratos.brick1.nlp import EratosNLPEngine as NLPEng
from eratos.brick0 import (
    Brick0Orchestrator,
    IngestionRunStore,
    LiveSourceIngestionRunner,
    SourceConnector,
    SwissGeoDataFetcher,
    SourceIngestionPlanner,
    SourceIngestionRunner,
    SourceMetadataHarvester,
    SourceRecommendationEngine,
    SwissSourceCatalog,
)
from eratos.brick2.ontology import EratosOntologyEngine as OntologyEng
from eratos.brick3.engine import EratosReasoningEngine
from eratos.brick3.context_loader import TerritorialContextLoader
from eratos.brick4.graph_ml import EratosGraphMLEngine as GraphMLEng
from eratos.brick5.temporal import EratosTemporalEngine
from eratos.brick6 import EratosConstraintEngine, build_regulatory_envelope_dsl
from eratos.brick7 import EratosPortfolioEngine, ProjectScenario
from eratos.brick8 import EratosPayload, EratosReportingEngine
from eratos.brick9.change_alert import (
    ChangeAlertEngine,
    ChangeEvent,
    EventType as ChangeEventType,
    RuleKind,
    WatchedObject,
)
from eratos.brick10 import (
    ObjectQuery,
    PredictionState,
    RegulatoryState,
    SimulationState,
    TerritorialObjectQueryEngine,
    TerritorialObjectStore,
    create_parcel_object,
)
from eratos.brick11 import LineageEdge, LineageEngine, LineageNode
from eratos.brick12 import GeometryEngine, SetbackZone
from eratos.brick13 import CanonicalDataset, DatasetMaterializationEngine
from eratos.brick14 import DependencyRef, IncrementalRecomputeEngine
from eratos.brick15 import FieldBenchmarkEngine, GroundTruthCase, SystemPrediction
from eratos.brick16 import OntologyQueryPlanner, UserIntent
from eratos.brick17 import CapabilityRegistry, QueryCapabilityPlanner, TerritorialQueryIntent
from eratos.brick18 import TerritorialProvMapper
from eratos.config import (
    get_default_telemetry_log_path,
    get_default_dataset_store_dir,
    get_default_ingestion_store_dir,
    get_default_sources_workbook,
    get_default_territorial_object_store_dir,
)
from eratos.telemetry import TelemetryStore

DEFAULT_SOURCES_WORKBOOK = get_default_sources_workbook()
DEFAULT_INGESTION_STORE_DIR = get_default_ingestion_store_dir()
DEFAULT_TERRITORIAL_OBJECT_STORE_DIR = get_default_territorial_object_store_dir()
DEFAULT_DATASET_STORE_DIR = get_default_dataset_store_dir()
DEFAULT_TELEMETRY_LOG_PATH = get_default_telemetry_log_path()


class ReasonRequest(BaseModel):
    parcel_id: str
    metric: Literal["H_max_m", "IUS", "setback_m"]
    facts: dict[str, Any] = Field(default_factory=dict)


class TemporalReasonRequest(BaseModel):
    parcel_id: str
    metric: Literal["H_max_m", "IUS", "setback_m"]
    facts: dict[str, Any] = Field(default_factory=dict)
    deposit_date: Optional[date] = None


class NLPRequest(BaseModel):
    raw_text: str
    source_document: str = "unknown"
    territory: Literal["GE", "VD", "*"] = "GE"


class OntologySourcesRequest(BaseModel):
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK
    limit: int = 200
    include_maps: bool = True
    include_legal: bool = True
    auto_integrate: bool = False


class OntologySPARQLQueryRequest(BaseModel):
    query: str


class CompileRequest(BaseModel):
    parcel_id: str
    facts: dict[str, Any] = Field(default_factory=dict)
    deposit_date: Optional[date] = None
    include_predictions: bool = True
    raw_text: Optional[str] = None
    source_document: str = "unknown"
    territory: Literal["GE", "VD", "*"] = "GE"


class DSLRequest(BaseModel):
    dsl_text: str


class CompileDSLRequest(BaseModel):
    parcel_id: str
    dsl_text: str
    facts: dict[str, Any] = Field(default_factory=dict)
    deposit_date: Optional[date] = None
    include_predictions: bool = True


class ScenarioInput(BaseModel):
    id: str
    label: str
    surface_m2: float
    cout_construction_chf: float
    revenu_projete_chf: float
    risque_reglementaire: float
    confiance_juridique: float
    notes: str = ""


class PortfolioRequest(BaseModel):
    scenarios: list[ScenarioInput]


class ReportRequest(BaseModel):
    parcel_id: str
    parcel_label: str = ""
    reasoning: Optional[dict[str, Any]] = None
    dsl_solution: Optional[dict[str, Any]] = None
    predicted_constraints: Optional[list[dict[str, Any]]] = None
    portfolio: Optional[dict[str, Any]] = None


class OrchestrateDocumentRequest(BaseModel):
    document_id: str
    source_uri: str
    territory: Literal["GE", "VD", "*"] = "GE"
    document_type: str = "PLQ"


class ChangeEventInput(BaseModel):
    event_id: str
    event_type: Literal["new_rule", "rule_modified", "rule_removed", "graph_update", "plq_received", "jurisprudence"]
    rule_id: Optional[str] = None
    rule_kind: Optional[Literal["strict", "defeasible", "defeater", "presumption"]] = None
    affected_cantons: list[str] = Field(default_factory=list)
    affected_zones: list[str] = Field(default_factory=list)
    affected_metrics: list[str] = Field(default_factory=list)
    named_parcels: list[str] = Field(default_factory=list)
    graph_nodes: list[str] = Field(default_factory=list)
    description: str = ""
    source: str = ""


class WatchedObjectInput(BaseModel):
    object_id: str
    object_type: Literal["parcel", "scenario"]
    label: str = ""
    canton: Optional[str] = None
    zone: Optional[str] = None
    metrics_used: list[str] = Field(default_factory=list)
    active_rules: list[str] = Field(default_factory=list)
    graph_nodes: list[str] = Field(default_factory=list)


class ChangeAlertRequest(BaseModel):
    event: ChangeEventInput
    watched_objects: list[WatchedObjectInput]


class FullCompileRequest(BaseModel):
    parcel_id: str
    parcel_label: str = ""
    facts: dict[str, Any] = Field(default_factory=dict)
    deposit_date: Optional[date] = None
    include_predictions: bool = True
    raw_text: Optional[str] = None
    source_document: str = "unknown"
    territory: Literal["GE", "VD", "*"] = "GE"
    dsl_text: Optional[str] = None
    scenarios: list[ScenarioInput] = Field(default_factory=list)
    change_event: Optional[ChangeEventInput] = None


class SourceRecommendRequest(BaseModel):
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK
    territory: str = "GE"
    use_case: Literal[
        "parcel",
        "building",
        "zoning",
        "permits",
        "legal_text",
        "jurisprudence",
        "risk",
        "network",
        "geometry_3d",
        "legal",
        "maps",
    ] = "parcel"
    include_legal: bool = True
    include_maps: bool = True
    limit: int = 20


class SourceIngestPlanRequest(BaseModel):
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK
    territory: str = "GE"
    use_case: Literal[
        "parcel",
        "building",
        "zoning",
        "permits",
        "legal_text",
        "jurisprudence",
        "risk",
        "network",
        "geometry_3d",
        "legal",
        "maps",
    ] = "parcel"
    include_legal: bool = True
    include_maps: bool = True
    max_jobs: int = 20


class SourceRunPlanRequest(SourceIngestPlanRequest):
    pass


class SourceRunLiveRequest(SourceIngestPlanRequest):
    pass


class SourceMetadataProbeRequest(BaseModel):
    name: str
    endpoint: str
    connector_kind: Literal["arcgis", "wfs", "wms", "wmts", "rest"]
    sheet_name: str = "manual"
    source_type: str = ""
    level: str = ""
    compiler_role: str = "support"
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    priority: int = 0


class SourceStoreSaveRequest(SourceRunPlanRequest):
    store_dir: str = DEFAULT_INGESTION_STORE_DIR
    run_id: Optional[str] = None
    stored_at: Optional[str] = None


class SourceStoreListRequest(BaseModel):
    store_dir: str = DEFAULT_INGESTION_STORE_DIR


class TelemetryRecentRequest(BaseModel):
    limit: int = 50
    category: Optional[str] = None


class SourceStoreLoadRequest(BaseModel):
    store_dir: str = DEFAULT_INGESTION_STORE_DIR
    run_id: str


class ReasonFromStoredRunRequest(BaseModel):
    store_dir: str = DEFAULT_INGESTION_STORE_DIR
    run_id: str
    parcel_id: str = "unknown"
    metric: Literal["H_max_m", "IUS", "setback_m"] = "IUS"
    fact_overrides: dict[str, Any] = Field(default_factory=dict)


class CompileFromStoredRunRequest(BaseModel):
    store_dir: str = DEFAULT_INGESTION_STORE_DIR
    run_id: str
    parcel_id: str = "unknown"
    parcel_label: str = ""
    deposit_date: Optional[date] = None
    include_predictions: bool = True
    fact_overrides: dict[str, Any] = Field(default_factory=dict)


class CompileFromStoredRunAndStoreRequest(CompileFromStoredRunRequest):
    object_store_dir: str = DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
    object_id: Optional[str] = None
    territory: Optional[str] = None


class TerritorialObjectLoadRequest(BaseModel):
    object_store_dir: str = DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
    object_id: str


class TerritorialObjectListRequest(BaseModel):
    object_store_dir: str = DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
    territory: Optional[str] = None


class TerritorialObjectQueryRequest(BaseModel):
    object_store_dir: str = DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
    territory: Optional[str] = None
    object_type: Optional[str] = None
    canton: Optional[str] = None
    zone_code: Optional[str] = None
    source_run_id: Optional[str] = None
    simulation_status: Optional[str] = None
    has_predictions: Optional[bool] = None


class DatasetFromSourceRunRequest(BaseModel):
    store_dir: str = DEFAULT_INGESTION_STORE_DIR
    run_id: str
    dataset_store_dir: str = DEFAULT_DATASET_STORE_DIR
    dataset_id: str = "source_run_jobs"
    territory: Optional[str] = None
    record_type: str = "ingestion_job"
    storage_format: Literal["jsonl", "json"] = "jsonl"


class GEBootstrapRequest(BaseModel):
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK
    parcel_id: str
    parcel_label: str = ""
    run_store_dir: str = DEFAULT_INGESTION_STORE_DIR
    dataset_store_dir: str = DEFAULT_DATASET_STORE_DIR
    object_store_dir: str = DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
    run_id: Optional[str] = None
    object_id: Optional[str] = None
    execution_mode: Literal["batch", "live"] = "live"
    max_jobs_per_use_case: int = 3
    max_jobs_total: int = 10
    deposit_date: Optional[date] = None
    include_predictions: bool = True
    fact_overrides: dict[str, Any] = Field(default_factory=dict)


class EgridTerritoryQueryRequest(BaseModel):
    egrid: str
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK
    parcel_id: Optional[str] = None
    parcel_label: str = ""
    include_predictions: bool = False
    fact_overrides: dict[str, Any] = Field(default_factory=dict)
    object_store_dir: Optional[str] = None
    object_id: Optional[str] = None
    store_object: bool = False
    max_jobs_per_use_case: int = 3
    max_jobs_total: int = 10


class TerritoryQueryPlanRequest(BaseModel):
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK
    territory: str = "GE"
    intent: Literal[
        "parcel_lookup",
        "parcel_geometry",
        "zoning_lookup",
        "restriction_lookup",
        "legal_lookup",
        "risk_lookup",
    ]
    max_jobs_per_use_case: int = 3
    max_jobs_total: int = 10


class ParcelFullQueryRequest(BaseModel):
    egrid: str
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK
    intents: list[
        Literal[
            "parcel_geometry",
            "zoning_lookup",
            "restriction_lookup",
            "legal_lookup",
            "risk_lookup",
        ]
    ] = Field(
        default_factory=lambda: [
            "parcel_geometry",
            "zoning_lookup",
            "restriction_lookup",
            "legal_lookup",
            "risk_lookup",
        ]
    )
    max_jobs_per_use_case: int = 3
    max_jobs_total: int = 10
    per_intent_limit: int = 5
    timeout: float = 20.0


class DatasetLoadRequest(BaseModel):
    dataset_store_dir: str = DEFAULT_DATASET_STORE_DIR
    dataset_id: str
    territory: str
    record_type: str
    version_id: Optional[str] = None


class DatasetListVersionsRequest(BaseModel):
    dataset_store_dir: str = DEFAULT_DATASET_STORE_DIR
    dataset_id: str
    territory: str
    record_type: str


class RecomputeDependencyInput(BaseModel):
    kind: Literal["source", "rule", "jurisprudence", "dataset"]
    ref_id: str


class RecomputePlanRequest(BaseModel):
    object_store_dir: str = DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
    changed_dependencies: list[RecomputeDependencyInput] = Field(default_factory=list)


class BenchmarkCaseInput(BaseModel):
    case_id: str
    parcel_id: str
    facts: dict[str, Any] = Field(default_factory=dict)
    metric: Literal["H_max_m", "IUS", "setback_m"] = "IUS"
    expected_items: list[str] = Field(default_factory=list)
    expected_regulatory: dict[str, Any] = Field(default_factory=dict)


class BenchmarkRequest(BaseModel):
    cases: list[BenchmarkCaseInput] = Field(default_factory=list)


class CopilotPlanRequest(BaseModel):
    explicit_kind: Optional[Literal["reasoning", "simulation", "reporting", "object_lookup", "source_lookup"]] = None
    signals: list[str] = Field(default_factory=list)


class CopilotQueryRequest(CopilotPlanRequest):
    parcel_id: str = "unknown"
    facts: dict[str, Any] = Field(default_factory=dict)
    object_store_dir: str = DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
    dataset_store_dir: str = DEFAULT_DATASET_STORE_DIR


class ReasoningStepModel(BaseModel):
    step: int
    rule: str
    source: str
    conclusion: str
    status: str
    certainty: float
    defeated_by: str
    defeat_reason: str


class FinalDecisionModel(BaseModel):
    value: float
    unit: str
    confidence: float
    source: str


class ReasonResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    parcel_id: str
    reasoning_steps: list[ReasoningStepModel]
    final_decision: FinalDecisionModel
    reservations: list[str]


class V1Response(BaseModel):
    api_version: str = "1.0"
    status: Literal["ok", "error"]
    data: Optional[Union[dict[str, Any], list[Any]]] = None
    error: Optional[str] = None
    request_id: str


v1 = APIRouter(prefix="/v1", tags=["v1"])


app = FastAPI(title="Eratos API", version="0.1.0")
brick0_orchestrator = Brick0Orchestrator()
nlp_engine = NLPEng()
ontology_engine = OntologyEng()
engine = EratosReasoningEngine()
graphml_engine = GraphMLEng()
temporal_engine = EratosTemporalEngine()
constraint_engine = EratosConstraintEngine()
portfolio_engine = EratosPortfolioEngine()
reporting_engine = EratosReportingEngine()
change_alert_engine = ChangeAlertEngine()
context_loader = TerritorialContextLoader()
telemetry_store = TelemetryStore(DEFAULT_TELEMETRY_LOG_PATH)
geo_fetcher = SwissGeoDataFetcher()
prov_mapper = TerritorialProvMapper()


def _log_event(category: str, action: str, payload: dict[str, Any]) -> None:
    try:
        telemetry_store.record(category=category, action=action, payload=payload)
    except Exception:
        # Telemetry is best-effort and must not break request handling.
        pass


def _v1_ok(data: Optional[Union[dict[str, Any], list[Any]]]) -> V1Response:
    return V1Response(
        status="ok",
        data=data,
        error=None,
        request_id=str(uuid4()),
    )


def _build_reasoning(parcel_id: str, facts: dict[str, Any], deposit_date: Optional[date]) -> dict[str, Any]:
    return (
        temporal_engine.full_report(
            facts,
            deposit_date=deposit_date,
            parcel_id=parcel_id,
        )
        if deposit_date
        else engine.full_report(facts, parcel_id=parcel_id)
    )


def _build_predictions(parcel_id: str, include_predictions: bool) -> tuple[list[dict[str, Any]], str]:
    predictions: list[dict[str, Any]] = []
    prediction_error = ""
    if include_predictions:
        try:
            predictions = graphml_engine.predict(parcel_id)
        except Exception as exc:
            prediction_error = str(exc)
    return predictions, prediction_error


def _build_portfolio_result(scenarios: list[ScenarioInput]) -> Optional[dict[str, Any]]:
    if not scenarios:
        return None
    scenario_models = [
        ProjectScenario(
            id=item.id,
            label=item.label,
            surface_m2=item.surface_m2,
            cout_construction_chf=item.cout_construction_chf,
            revenu_projete_chf=item.revenu_projete_chf,
            risque_reglementaire=item.risque_reglementaire,
            confiance_juridique=item.confiance_juridique,
            notes=item.notes,
        )
        for item in scenarios
    ]
    return portfolio_engine.rank(scenario_models).to_dict()


def _build_change_assessment(
    change_event: Optional[ChangeEventInput],
    parcel_id: str,
    parcel_label: str,
    facts: dict[str, Any],
    scenarios: list[ScenarioInput],
) -> Optional[dict[str, Any]]:
    if change_event is None:
        return None

    watched_objects = [
        WatchedObject(
            object_id=parcel_id,
            object_type="parcel",
            label=parcel_label or parcel_id,
            canton=facts.get("canton"),
            zone=facts.get("zone"),
            metrics_used=["H_max_m", "IUS", "setback_m"],
            active_rules=[],
            graph_nodes=[parcel_id],
        )
    ]
    watched_objects.extend(
        WatchedObject(
            object_id=item.id,
            object_type="scenario",
            label=item.label,
            canton=facts.get("canton"),
            zone=facts.get("zone"),
            metrics_used=["IUS"],
            active_rules=[],
            graph_nodes=[item.id],
        )
        for item in scenarios
    )

    event = ChangeEvent(
        event_id=change_event.event_id,
        event_type=ChangeEventType(change_event.event_type),
        rule_id=change_event.rule_id,
        rule_kind=RuleKind(change_event.rule_kind) if change_event.rule_kind else None,
        affected_cantons=change_event.affected_cantons,
        affected_zones=change_event.affected_zones,
        affected_metrics=change_event.affected_metrics,
        named_parcels=change_event.named_parcels,
        graph_nodes=change_event.graph_nodes,
        description=change_event.description,
        source=change_event.source,
    )
    return change_alert_engine.assess(event, watched_objects).to_dict()


def _load_source_catalog(workbook_path: str) -> SwissSourceCatalog:
    return SwissSourceCatalog.from_xlsx(workbook_path)


def _load_run_store(store_dir: str) -> IngestionRunStore:
    return IngestionRunStore(store_dir)


def _load_object_store(store_dir: str) -> TerritorialObjectStore:
    return TerritorialObjectStore(store_dir)


def _load_dataset_store(store_dir: str) -> DatasetMaterializationEngine:
    return DatasetMaterializationEngine(store_dir)


def _build_dataset_records_from_run_payload(run_id: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for bucket in ("executed_jobs", "failed_jobs", "skipped_jobs"):
        for job in payload.get(bucket, []):
            records.append(
                {
                    "batch_group": job.get("batch_group", ""),
                    "connector_name": job.get("connector_name", ""),
                    "endpoint": job.get("endpoint", ""),
                    "job_id": job.get("job_id", ""),
                    "score": job.get("score", 0),
                    "source_run_id": run_id,
                    "status": job.get("status", ""),
                }
            )
    return records


def _polygon_area_m2(geom: Optional[dict[str, Any]]) -> float:
    if not geom:
        return 0.0
    rings = geom.get("rings") or []
    if not rings or len(rings[0]) < 3:
        return 0.0
    ring = rings[0]
    area = 0.0
    for idx in range(len(ring) - 1):
        x1, y1 = ring[idx]
        x2, y2 = ring[idx + 1]
        area += (x1 * y2) - (x2 * y1)
    return abs(area) / 2.0


def _build_capability_plan(
    *,
    workbook_path: str,
    territory: str,
    intent: str,
    max_jobs_per_use_case: int,
    max_jobs_total: int,
) -> dict[str, Any]:
    catalog = _load_source_catalog(workbook_path)
    planner = SourceIngestionPlanner(catalog)
    harvester = SourceMetadataHarvester()
    use_cases = ["parcel", "zoning", "legal_text", "jurisprudence", "risk"]
    plan = planner.plan_multi_use_case(
        territory=territory,
        use_cases=use_cases,
        include_legal=True,
        include_maps=True,
        max_jobs_per_use_case=max_jobs_per_use_case,
        max_jobs_total=max_jobs_total,
    )
    harvested = [
        harvester.harvest(job.connector).to_dict()
        for job in sorted(plan.executable_now, key=lambda item: item.job_id)
    ]
    registry = CapabilityRegistry.from_service_metadata(harvested)
    capability_plan = QueryCapabilityPlanner(registry).plan(TerritorialQueryIntent(intent))
    return {
        "use_cases": use_cases,
        "ingestion_plan": plan.to_dict(),
        "harvested": harvested,
        "capability_registry": registry.to_dict(),
        "capability_plan": capability_plan.to_dict(),
        "manual_review": [job.to_dict() for job in plan.manual_review],
    }


def _bbox_from_geom(geom: Optional[dict[str, Any]]) -> Optional[tuple[float, float, float, float]]:
    if not geom:
        return None
    rings = geom.get("rings") or []
    if not rings or not rings[0]:
        return None
    xs = [float(point[0]) for point in rings[0]]
    ys = [float(point[1]) for point in rings[0]]
    return (min(xs), min(ys), max(xs), max(ys))


def _clip_text(value: str, limit: int = 600) -> str:
    return value[:limit]


def _build_parcel_service_request(
    *,
    service: dict[str, Any],
    step: dict[str, Any],
    bbox: Optional[tuple[float, float, float, float]],
    intent: str,
) -> tuple[Optional[str], str]:
    connector_kind = service.get("connector_kind", "")
    endpoint = str(service.get("endpoint", ""))
    if connector_kind == "arcgis":
        recommended_layers = step.get("recommended_layers") or []
        layer = recommended_layers[0] if recommended_layers else None
        target = endpoint.rstrip("/")
        if layer not in (None, "") and not target.endswith(f"/{layer}"):
            target = f"{target}/{layer}"
        params = {
            "f": "json",
            "where": "1=1",
            "outFields": "*",
            "returnGeometry": "true",
            "resultRecordCount": 25,
        }
        if bbox:
            minx, miny, maxx, maxy = bbox
            params.update(
                {
                    "geometry": f"{minx},{miny},{maxx},{maxy}",
                    "geometryType": "esriGeometryEnvelope",
                    "inSR": 2056,
                    "spatialRel": "esriSpatialRelIntersects",
                }
            )
        query = "&".join(f"{key}={value}" for key, value in params.items())
        return f"{target}/query?{query}", ""

    if connector_kind == "wfs":
        recommended_layers = step.get("recommended_layers") or []
        layer = recommended_layers[0] if recommended_layers else None
        if not layer or not bbox:
            return None, "missing layer or bbox for WFS parcel query"
        minx, miny, maxx, maxy = bbox
        query = (
            f"SERVICE=WFS&REQUEST=GetFeature&TYPENAMES={layer}"
            f"&BBOX={minx},{miny},{maxx},{maxy},EPSG:2056&COUNT=25&OUTPUTFORMAT=application/json"
        )
        separator = "&" if "?" in endpoint else "?"
        return f"{endpoint}{separator}{query}", ""

    if connector_kind in {"wms", "wmts"}:
        return None, f"{connector_kind} is capability-visible but not yet parcel-queryable"

    if connector_kind == "rest":
        separator = "&" if "?" in endpoint else "?"
        return f"{endpoint}{separator}intent={intent}", ""

    return None, "unsupported connector kind"


def _execute_capability_steps_for_parcel(
    *,
    capability_registry: dict[str, Any],
    capability_plan: dict[str, Any],
    bbox: Optional[tuple[float, float, float, float]],
    intent: str,
    timeout: float,
    per_intent_limit: int,
) -> dict[str, Any]:
    services = {
        str(service.get("service_id", "")): service
        for service in capability_registry.get("services", [])
    }
    session = requests.Session()
    executed: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for step in capability_plan.get("steps", [])[:per_intent_limit]:
        service = services.get(step.get("service_id", ""))
        if not service:
            failed.append({"service_id": step.get("service_id", ""), "message": "service metadata not found"})
            continue
        request_url, issue = _build_parcel_service_request(
            service=service,
            step=step,
            bbox=bbox,
            intent=intent,
        )
        if not request_url:
            skipped.append(
                {
                    "service_id": step.get("service_id", ""),
                    "connector_kind": service.get("connector_kind", ""),
                    "message": issue,
                }
            )
            continue
        try:
            response = session.get(request_url, timeout=timeout)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            try:
                preview = response.json()
            except ValueError:
                preview = response.text
            executed.append(
                {
                    "service_id": step.get("service_id", ""),
                    "connector_kind": service.get("connector_kind", ""),
                    "request_url": request_url,
                    "http_status": response.status_code,
                    "content_type": content_type,
                    "response_preview": _clip_text(str(preview)),
                }
            )
        except Exception as exc:
            failed.append(
                {
                    "service_id": step.get("service_id", ""),
                    "connector_kind": service.get("connector_kind", ""),
                    "request_url": request_url,
                    "message": str(exc),
                }
            )

    return {
        "intent": intent,
        "executed_count": len(executed),
        "failed_count": len(failed),
        "skipped_count": len(skipped),
        "executed": executed,
        "failed": failed,
        "skipped": skipped,
    }


@app.get("/health")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@v1.get("/health")
def v1_healthcheck() -> V1Response:
    return _v1_ok(healthcheck())


@v1.get("/version")
def v1_version() -> V1Response:
    return _v1_ok(
        {
            "api_version": "1.0",
            "engine_bricks": 16,
            "ontology_concepts": len(ontology_engine.graph._concepts),
        }
    )


@app.post("/events/recent")
def events_recent(payload: TelemetryRecentRequest) -> dict[str, Any]:
    events = telemetry_store.recent(limit=payload.limit, category=payload.category)
    return {
        "count": len(events),
        "limit": payload.limit,
        "category": payload.category,
        "events": events,
    }


@app.get("/events/health")
def events_health() -> dict[str, Any]:
    return telemetry_store.health_summary()


@app.get("/events/health/prometheus", response_class=PlainTextResponse)
def events_health_prometheus() -> str:
    return telemetry_store.health_prometheus_text()


@app.post("/reason", response_model=ReasonResponse)
def reason(payload: ReasonRequest) -> dict[str, Any]:
    return engine.query(payload.metric, payload.facts, parcel_id=payload.parcel_id)


@v1.post("/reason")
def v1_reason(payload: ReasonRequest) -> V1Response:
    return _v1_ok(reason(payload))


@app.post("/reason/temporal")
def reason_temporal(payload: TemporalReasonRequest) -> dict:
    return temporal_engine.query(
        payload.metric,
        payload.facts,
        deposit_date=payload.deposit_date,
        parcel_id=payload.parcel_id,
    )


@v1.post("/reason/temporal")
def v1_reason_temporal(payload: TemporalReasonRequest) -> V1Response:
    return _v1_ok(reason_temporal(payload))


@app.post("/ontology/learn")
def ontology_learn(auto_integrate: bool = False) -> dict:
    result = ontology_engine.learn(auto_integrate=auto_integrate)
    _log_event(
        category="ontology",
        action="learn",
        payload={
            "auto_integrate": auto_integrate,
            "concepts_count": result.get("concepts_count"),
            "proposals_count": len(result.get("proposals", [])),
        },
    )
    return result


@app.post("/ontology/learn/sources")
def ontology_learn_sources(payload: OntologySourcesRequest) -> dict:
    result = ontology_engine.learn_from_sources(
        workbook_path=payload.workbook_path,
        limit=payload.limit,
        include_maps=payload.include_maps,
        include_legal=payload.include_legal,
        auto_integrate=payload.auto_integrate,
    )
    _log_event(
        category="ontology",
        action="learn_sources",
        payload={
            "workbook_path": payload.workbook_path,
            "limit": payload.limit,
            "source_concepts_added": result.get("source_concepts_added", 0),
            "concepts_count_total": result.get("concepts_count_total", result.get("concepts_count")),
        },
    )
    return result


@app.post("/ontology/materialize")
def ontology_materialize() -> dict:
    return ontology_engine.materialize()


@app.post("/ontology/materialize/sources")
def ontology_materialize_sources(payload: OntologySourcesRequest) -> dict:
    return ontology_engine.materialize_from_sources(
        workbook_path=payload.workbook_path,
        limit=payload.limit,
        include_maps=payload.include_maps,
        include_legal=payload.include_legal,
    )


@app.post("/ontology/materialize/sources/semantic")
def ontology_materialize_sources_semantic(payload: OntologySourcesRequest) -> dict:
    return ontology_engine.materialize_semantic_from_sources(
        workbook_path=payload.workbook_path,
        limit=payload.limit,
        include_maps=payload.include_maps,
        include_legal=payload.include_legal,
    )


@app.get("/ontology/export")
def ontology_export() -> dict:
    return ontology_engine.export_json_ld()


@app.get("/ontology/export/turtle")
def ontology_export_turtle() -> dict[str, str]:
    return {"format": "turtle", "content": ontology_engine.export_rdf_turtle()}


@v1.get("/ontology/export/turtle")
def v1_ontology_export_turtle() -> V1Response:
    return _v1_ok(ontology_export_turtle())


@app.post("/ontology/query/sparql")
def ontology_query_sparql(payload: OntologySPARQLQueryRequest) -> dict[str, Any]:
    return ontology_engine.query_sparql(payload.query)


@v1.post("/ontology/query/sparql")
def v1_ontology_query_sparql(payload: OntologySPARQLQueryRequest) -> V1Response:
    return _v1_ok(ontology_query_sparql(payload))


@app.get("/predict/{parcel_id}")
def predict_constraints(parcel_id: str) -> list[dict]:
    return graphml_engine.predict(parcel_id)


@v1.get("/predict/{parcel_id}")
def v1_predict_constraints(parcel_id: str) -> V1Response:
    try:
        return _v1_ok(predict_constraints(parcel_id))
    except ValueError:
        return _v1_ok([])


@app.post("/extract/rules")
def extract_rules(payload: NLPRequest) -> dict:
    return nlp_engine.process(
        payload.raw_text,
        payload.source_document,
        payload.territory,
    )


@app.post("/compile")
def compile_parcel(payload: CompileRequest) -> dict[str, Any]:
    territory = payload.facts.get("canton", payload.territory)
    reasoning = _build_reasoning(payload.parcel_id, payload.facts, payload.deposit_date)

    extracted_rules = None
    if payload.raw_text:
        extracted_rules = nlp_engine.process(
            payload.raw_text,
            payload.source_document,
            territory,
        )

    predictions, prediction_error = _build_predictions(payload.parcel_id, payload.include_predictions)

    result = {
        "parcel_id": payload.parcel_id,
        "territory": territory,
        "deposit_date": payload.deposit_date.isoformat() if payload.deposit_date else None,
        "facts": payload.facts,
        "reasoning_report": reasoning,
        "extracted_rules": extracted_rules,
        "predicted_constraints": predictions,
        "prediction_error": prediction_error,
    }
    _log_event(
        category="compile",
        action="compile_parcel",
        payload={
            "parcel_id": payload.parcel_id,
            "territory": territory,
            "include_predictions": payload.include_predictions,
            "prediction_count": len(predictions),
        },
    )
    return result


@v1.post("/compile")
def v1_compile_parcel(payload: CompileRequest) -> V1Response:
    return _v1_ok(compile_parcel(payload))


@app.post("/solve/dsl")
def solve_dsl(payload: DSLRequest) -> dict[str, Any]:
    return constraint_engine.solve_dsl(payload.dsl_text).to_dict()


@app.post("/compile/dsl")
def compile_dsl(payload: CompileDSLRequest) -> dict[str, Any]:
    reasoning = _build_reasoning(payload.parcel_id, payload.facts, payload.deposit_date)
    predictions, prediction_error = _build_predictions(payload.parcel_id, payload.include_predictions)

    return {
        "parcel_id": payload.parcel_id,
        "facts": payload.facts,
        "deposit_date": payload.deposit_date.isoformat() if payload.deposit_date else None,
        "reasoning_report": reasoning,
        "dsl_solution": constraint_engine.solve_dsl(payload.dsl_text).to_dict(),
        "predicted_constraints": predictions,
        "prediction_error": prediction_error,
    }


@app.post("/portfolio/rank")
def rank_portfolio(payload: PortfolioRequest) -> dict[str, Any]:
    return _build_portfolio_result(payload.scenarios) or {"recommended": None, "ranking": [], "audit_trail": []}


@app.post("/compile/portfolio")
def compile_portfolio(payload: PortfolioRequest) -> dict[str, Any]:
    portfolio_result = _build_portfolio_result(payload.scenarios) or {"recommended": None, "ranking": [], "audit_trail": []}
    return {
        "portfolio": portfolio_result,
        "recommended_scenario": portfolio_result["recommended"],
    }


@app.post("/report")
def generate_report(payload: ReportRequest) -> dict[str, Any]:
    return reporting_engine.generate(
        EratosPayload(
            parcel_id=payload.parcel_id,
            parcel_label=payload.parcel_label,
            reasoning=payload.reasoning,
            dsl_solution=payload.dsl_solution,
            predicted_constraints=payload.predicted_constraints,
            portfolio=payload.portfolio,
        )
    ).to_dict()


@v1.post("/report")
def v1_generate_report(payload: ReportRequest) -> V1Response:
    return _v1_ok(generate_report(payload))


@app.post("/orchestrate/document")
def orchestrate_document(payload: OrchestrateDocumentRequest) -> dict[str, Any]:
    return brick0_orchestrator.orchestrate_document(
        document_id=payload.document_id,
        source_uri=payload.source_uri,
        territory=payload.territory,
    )


@app.get("/sources/catalog")
def sources_catalog(workbook_path: str = DEFAULT_SOURCES_WORKBOOK) -> dict[str, Any]:
    return _load_source_catalog(workbook_path).to_dict()


@app.get("/sources/maps")
def source_maps(workbook_path: str = DEFAULT_SOURCES_WORKBOOK) -> dict[str, Any]:
    catalog = _load_source_catalog(workbook_path)
    connectors = catalog.map_connectors()
    return {
        "workbook_path": workbook_path,
        "count": len(connectors),
        "connectors": [connector.to_dict() for connector in connectors],
    }


@app.get("/sources/legal")
def source_legal(workbook_path: str = DEFAULT_SOURCES_WORKBOOK) -> dict[str, Any]:
    catalog = _load_source_catalog(workbook_path)
    connectors = catalog.legal_connectors()
    return {
        "workbook_path": workbook_path,
        "count": len(connectors),
        "connectors": [connector.to_dict() for connector in connectors],
    }


@app.get("/sources/quality")
def source_quality(workbook_path: str = DEFAULT_SOURCES_WORKBOOK) -> dict[str, Any]:
    catalog = _load_source_catalog(workbook_path)
    return catalog.quality_report()


@app.get("/sources/profile/ge")
def source_profile_ge(
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK,
    max_jobs_per_use_case: int = 3,
    max_jobs_total: int = 10,
) -> dict[str, Any]:
    catalog = _load_source_catalog(workbook_path)
    planner = SourceIngestionPlanner(catalog)
    use_cases = ["parcel", "zoning", "legal_text", "jurisprudence", "risk"]
    plan = planner.plan_multi_use_case(
        territory="GE",
        use_cases=use_cases,
        include_legal=True,
        include_maps=True,
        max_jobs_per_use_case=max_jobs_per_use_case,
        max_jobs_total=max_jobs_total,
    )
    return {
        "workbook_path": workbook_path,
        "territory": "GE",
        "use_cases": use_cases,
        **plan.to_dict(),
    }


@app.post("/sources/metadata/harvest")
def harvest_source_metadata(payload: SourceMetadataProbeRequest) -> dict[str, Any]:
    harvester = SourceMetadataHarvester()
    connector = SourceConnector(
        name=payload.name,
        sheet_name=payload.sheet_name,
        endpoint=payload.endpoint,
        source_type=payload.source_type,
        level=payload.level,
        compiler_role=payload.compiler_role,
        connector_kind=payload.connector_kind,
        tags=payload.tags,
        notes=payload.notes,
        priority=payload.priority,
    )
    return harvester.harvest(connector).to_dict()


@app.get("/sources/profile/ge/metadata")
def source_profile_ge_metadata(
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK,
    max_jobs_per_use_case: int = 3,
    max_jobs_total: int = 10,
) -> dict[str, Any]:
    catalog = _load_source_catalog(workbook_path)
    planner = SourceIngestionPlanner(catalog)
    harvester = SourceMetadataHarvester()
    use_cases = ["parcel", "zoning", "legal_text", "jurisprudence", "risk"]
    plan = planner.plan_multi_use_case(
        territory="GE",
        use_cases=use_cases,
        include_legal=True,
        include_maps=True,
        max_jobs_per_use_case=max_jobs_per_use_case,
        max_jobs_total=max_jobs_total,
    )
    harvested = [
        harvester.harvest(job.connector).to_dict()
        for job in sorted(plan.executable_now, key=lambda item: item.job_id)
    ]
    return {
        "workbook_path": workbook_path,
        "territory": "GE",
        "use_cases": use_cases,
        "total_jobs": len(plan.executable_now) + len(plan.manual_review),
        "harvested_count": len(harvested),
        "harvested": harvested,
        "manual_review": [job.to_dict() for job in plan.manual_review],
    }


@app.post("/territory/query/plan")
def territory_query_plan(payload: TerritoryQueryPlanRequest) -> dict[str, Any]:
    built = _build_capability_plan(
        workbook_path=payload.workbook_path,
        territory=payload.territory,
        intent=payload.intent,
        max_jobs_per_use_case=payload.max_jobs_per_use_case,
        max_jobs_total=payload.max_jobs_total,
    )
    return {
        "workbook_path": payload.workbook_path,
        "territory": payload.territory,
        "intent": payload.intent,
        **built,
    }


@app.post("/sources/recommend")
def recommend_sources(payload: SourceRecommendRequest) -> dict[str, Any]:
    catalog = _load_source_catalog(payload.workbook_path)
    engine = SourceRecommendationEngine(catalog)
    recommendations = engine.recommend(
        territory=payload.territory,
        use_case=payload.use_case,
        include_legal=payload.include_legal,
        include_maps=payload.include_maps,
        limit=payload.limit,
    )
    return {
        "workbook_path": payload.workbook_path,
        "territory": payload.territory,
        "use_case": payload.use_case,
        "count": len(recommendations),
        "recommendations": [item.to_dict() for item in recommendations],
    }


@app.post("/sources/ingest-plan")
def plan_source_ingestion(payload: SourceIngestPlanRequest) -> dict[str, Any]:
    catalog = _load_source_catalog(payload.workbook_path)
    planner = SourceIngestionPlanner(catalog)
    plan = planner.plan(
        territory=payload.territory,
        use_case=payload.use_case,
        include_legal=payload.include_legal,
        include_maps=payload.include_maps,
        max_jobs=payload.max_jobs,
    )
    return {
        "workbook_path": payload.workbook_path,
        "territory": payload.territory,
        "use_case": payload.use_case,
        **plan.to_dict(),
    }


@app.post("/sources/run-plan")
def run_source_ingestion_plan(payload: SourceRunPlanRequest) -> dict[str, Any]:
    catalog = _load_source_catalog(payload.workbook_path)
    planner = SourceIngestionPlanner(catalog)
    runner = SourceIngestionRunner()
    plan = planner.plan(
        territory=payload.territory,
        use_case=payload.use_case,
        include_legal=payload.include_legal,
        include_maps=payload.include_maps,
        max_jobs=payload.max_jobs,
    )
    result = {
        "workbook_path": payload.workbook_path,
        "territory": payload.territory,
        "use_case": payload.use_case,
        "plan": plan.to_dict(),
        "run": runner.run(plan).to_dict(),
    }
    _log_event(
        category="ingestion",
        action="run_plan",
        payload={
            "territory": payload.territory,
            "use_case": payload.use_case,
            "jobs_executable": len(plan.executable_now),
            "jobs_manual_review": len(plan.manual_review),
            "executed_count": result["run"].get("executed_count", 0),
            "skipped_count": result["run"].get("skipped_count", 0),
        },
    )
    return result


@app.post("/sources/run-live")
def run_source_ingestion_live(payload: SourceRunLiveRequest) -> dict[str, Any]:
    catalog = _load_source_catalog(payload.workbook_path)
    planner = SourceIngestionPlanner(catalog)
    live_runner = LiveSourceIngestionRunner()
    plan = planner.plan(
        territory=payload.territory,
        use_case=payload.use_case,
        include_legal=payload.include_legal,
        include_maps=payload.include_maps,
        max_jobs=payload.max_jobs,
    )
    result = {
        "workbook_path": payload.workbook_path,
        "territory": payload.territory,
        "use_case": payload.use_case,
        "plan": plan.to_dict(),
        "live_run": live_runner.run(plan).to_dict(),
    }
    _log_event(
        category="ingestion",
        action="run_live",
        payload={
            "territory": payload.territory,
            "use_case": payload.use_case,
            "jobs_executable": len(plan.executable_now),
            "jobs_manual_review": len(plan.manual_review),
            "executed_count": result["live_run"].get("executed_count", 0),
            "skipped_count": result["live_run"].get("skipped_count", 0),
        },
    )
    return result


@app.post("/sources/profile/ge/run-live")
def run_source_profile_ge_live(
    workbook_path: str = DEFAULT_SOURCES_WORKBOOK,
    max_jobs_per_use_case: int = 3,
    max_jobs_total: int = 10,
) -> dict[str, Any]:
    catalog = _load_source_catalog(workbook_path)
    planner = SourceIngestionPlanner(catalog)
    live_runner = LiveSourceIngestionRunner()
    use_cases = ["parcel", "zoning", "legal_text", "jurisprudence", "risk"]
    plan = planner.plan_multi_use_case(
        territory="GE",
        use_cases=use_cases,
        include_legal=True,
        include_maps=True,
        max_jobs_per_use_case=max_jobs_per_use_case,
        max_jobs_total=max_jobs_total,
    )
    result = {
        "workbook_path": workbook_path,
        "territory": "GE",
        "use_cases": use_cases,
        "plan": plan.to_dict(),
        "live_run": live_runner.run(plan).to_dict(),
    }
    _log_event(
        category="ingestion",
        action="run_live_ge_profile",
        payload={
            "jobs_executable": len(plan.executable_now),
            "jobs_manual_review": len(plan.manual_review),
            "executed_count": result["live_run"].get("executed_count", 0),
            "failed_count": result["live_run"].get("failed_count", 0),
        },
    )
    return result


@app.post("/bootstrap/ge/full")
def bootstrap_ge_full(payload: GEBootstrapRequest) -> dict[str, Any]:
    catalog = _load_source_catalog(payload.workbook_path)
    planner = SourceIngestionPlanner(catalog)
    use_cases = ["parcel", "zoning", "legal_text", "jurisprudence", "risk"]
    plan = planner.plan_multi_use_case(
        territory="GE",
        use_cases=use_cases,
        include_legal=True,
        include_maps=True,
        max_jobs_per_use_case=payload.max_jobs_per_use_case,
        max_jobs_total=payload.max_jobs_total,
    )

    fact_overrides = {"canton": "GE", **payload.fact_overrides}

    if payload.execution_mode == "live":
        run_payload = LiveSourceIngestionRunner().run(plan).to_dict()
    else:
        run_payload = SourceIngestionRunner().run(plan).to_dict()

    run_id = payload.run_id or f"ge-bootstrap-{payload.parcel_id.lower()}"
    stored_run = _load_run_store(payload.run_store_dir).save(
        run_id=run_id,
        payload=run_payload,
    )

    dataset = CanonicalDataset(
        dataset_id="source_run_jobs",
        territory="CH_GE",
        record_type="ingestion_job",
        records=_build_dataset_records_from_run_payload(run_id, stored_run.payload),
        metadata={"source_run_id": run_id, "execution_mode": payload.execution_mode},
    )
    dataset_version = _load_dataset_store(payload.dataset_store_dir).materialize(
        dataset,
        storage_format="jsonl",
        manifest_extra={"source_run_id": run_id, "execution_mode": payload.execution_mode},
    )

    compiled = compile_from_source_run_and_store_object(
        CompileFromStoredRunAndStoreRequest(
            store_dir=payload.run_store_dir,
            run_id=run_id,
            parcel_id=payload.parcel_id,
            parcel_label=payload.parcel_label,
            deposit_date=payload.deposit_date,
            include_predictions=payload.include_predictions,
            fact_overrides=fact_overrides,
            object_store_dir=payload.object_store_dir,
            object_id=payload.object_id,
            territory="CH_GE",
        )
    )

    _log_event(
        category="bootstrap",
        action="ge_full",
        payload={
            "parcel_id": payload.parcel_id,
            "run_id": run_id,
            "execution_mode": payload.execution_mode,
            "jobs_total": len(plan.executable_now) + len(plan.manual_review),
        },
    )

    return {
        "territory": "GE",
        "use_cases": use_cases,
        "plan": plan.to_dict(),
        "stored_run": stored_run.to_dict(),
        "dataset_version": {
            "version_id": dataset_version.version_id,
            "manifest": dataset_version.manifest.to_dict(),
            "manifest_path": str(dataset_version.manifest_path),
            "data_path": str(dataset_version.data_path),
        },
        "compiled_object": {
            "object_id": compiled["stored_object"]["object_id"],
            "stored_path": compiled["stored_path"],
            "final_report_decision": compiled["report"]["executive_summary"]["decision"],
            "context": compiled["context"],
            "reasoning_report": compiled["reasoning_report"],
            "dsl_solution": compiled["dsl_solution"],
            "geometry_envelope": compiled["geometry_envelope"],
            "provenance_trace": compiled["provenance_trace"],
        },
    }


@app.post("/territory/query/parcel")
def territory_query_parcel(payload: EgridTerritoryQueryRequest) -> dict[str, Any]:
    geometry = geo_fetcher.fetch_parcel_geometry(payload.egrid)
    raw_search = geometry.raw.get("search", {})
    attrs = raw_search.get("attrs", {})
    identify_results = geometry.raw.get("identify", {}).get("results", [])
    identify_attrs = identify_results[0].get("attributes", {}) if identify_results else {}

    inferred_facts = {
        "canton": identify_attrs.get("ak", "GE"),
        "area_m2": _polygon_area_m2(geometry.geom),
        "egrid": payload.egrid,
        "zone": payload.fact_overrides.get("zone", "Zone5"),
    }
    facts = {**inferred_facts, **payload.fact_overrides}
    parcel_id = payload.parcel_id or payload.egrid
    capability_bundle = _build_capability_plan(
        workbook_path=payload.workbook_path,
        territory=str(facts.get("canton", "GE")),
        intent="parcel_geometry",
        max_jobs_per_use_case=payload.max_jobs_per_use_case,
        max_jobs_total=payload.max_jobs_total,
    )

    compiled = compile_parcel(
        CompileRequest(
            parcel_id=parcel_id,
            facts=facts,
            include_predictions=payload.include_predictions,
        )
    )

    result: dict[str, Any] = {
        "egrid": payload.egrid,
        "parcel_id": parcel_id,
        "parcel_label": payload.parcel_label or attrs.get("label", payload.egrid),
        "source": {
            "search_label": attrs.get("label", ""),
            "search_detail": attrs.get("detail", ""),
            "canton": identify_attrs.get("ak", ""),
            "number": identify_attrs.get("number", ""),
            "geoportal_url": identify_attrs.get("geoportal_url", ""),
        },
        "capability_plan": capability_bundle["capability_plan"],
        "capability_registry": capability_bundle["capability_registry"],
        "geometry": geometry.model_dump(),
        "facts": facts,
        "compiled": compiled,
    }

    if payload.store_object:
        store_dir = payload.object_store_dir or DEFAULT_TERRITORIAL_OBJECT_STORE_DIR
        object_id = payload.object_id or parcel_id
        object_store = _load_object_store(store_dir)
        report = compiled.get("report")
        if report is None:
            report = reporting_engine.generate(
                EratosPayload(
                    parcel_id=parcel_id,
                    parcel_label=payload.parcel_label or attrs.get("label", payload.egrid),
                    reasoning=(
                        compiled["reasoning_report"].get("queries", {}).get("IUS")
                        or next(iter(compiled["reasoning_report"].get("queries", {}).values()), None)
                    ),
                    dsl_solution=None,
                    predicted_constraints=compiled.get("predicted_constraints"),
                    portfolio=None,
                )
            ).to_dict()
        stored_object = create_parcel_object(
            object_id=object_id,
            territory=f"CH_{facts.get('canton', 'GE')}",
            parcel_id=parcel_id,
            canton_id=str(facts.get("canton", "")),
            egrid=payload.egrid,
            context_facts=facts,
            regulatory=RegulatoryState(
                zone_code=str(facts.get("zone", "")),
                labels={"parcel_label": payload.parcel_label or attrs.get("label", payload.egrid)},
                active_rules=[],
                constraints={
                    "IUS": compiled["reasoning_report"].get("queries", {}).get("IUS", {}).get("final_decision", {}).get("value"),
                    "H_max_m": compiled["reasoning_report"].get("queries", {}).get("H_max_m", {}).get("final_decision", {}).get("value"),
                    "setback_m": compiled["reasoning_report"].get("queries", {}).get("setback_m", {}).get("final_decision", {}).get("value"),
                },
            ),
            prediction=PredictionState(
                model_id="brick4_graph_ml",
                scores={},
                graph_ref=f"parcel://{parcel_id}",
            ),
            simulation=SimulationState(
                scenario_id="territory_query_parcel",
                outcomes={},
                score=0.0,
            ),
            geometry_refs={"parcel_geometry": geometry.geom, "bbox": identify_results[0].get("bbox", []) if identify_results else []},
            source_refs={"egrid": payload.egrid, "geoportal_url": identify_attrs.get("geoportal_url", "")},
            lineage={"territory_query": {"egrid": payload.egrid}},
        )
        stored = object_store.save(stored_object)
        result["stored_object"] = {
            "object_id": stored_object.object_id,
            "stored_path": str(stored),
        }

    _log_event(
        category="territory_query",
        action="parcel_by_egrid",
        payload={
            "egrid": payload.egrid,
            "parcel_id": parcel_id,
            "store_object": payload.store_object,
        },
    )
    return result


@app.post("/territory/query/parcel/full")
def territory_query_parcel_full(payload: ParcelFullQueryRequest) -> dict[str, Any]:
    geometry = geo_fetcher.fetch_parcel_geometry(payload.egrid)
    bbox = _bbox_from_geom(geometry.geom)
    raw_search = geometry.raw.get("search", {})
    attrs = raw_search.get("attrs", {})
    identify_results = geometry.raw.get("identify", {}).get("results", [])
    identify_attrs = identify_results[0].get("attributes", {}) if identify_results else {}
    territory = identify_attrs.get("ak", "GE")

    capability_runs: list[dict[str, Any]] = []
    for intent in payload.intents:
        built = _build_capability_plan(
            workbook_path=payload.workbook_path,
            territory=territory,
            intent=intent,
            max_jobs_per_use_case=payload.max_jobs_per_use_case,
            max_jobs_total=payload.max_jobs_total,
        )
        execution = _execute_capability_steps_for_parcel(
            capability_registry=built["capability_registry"],
            capability_plan=built["capability_plan"],
            bbox=bbox,
            intent=intent,
            timeout=payload.timeout,
            per_intent_limit=payload.per_intent_limit,
        )
        capability_runs.append(
            {
                "intent": intent,
                "capability_plan": built["capability_plan"],
                "capability_registry": built["capability_registry"],
                "execution": execution,
            }
        )

    _log_event(
        category="territory_query",
        action="parcel_full_by_egrid",
        payload={
            "egrid": payload.egrid,
            "territory": territory,
            "intents": list(payload.intents),
        },
    )
    return {
        "egrid": payload.egrid,
        "territory": territory,
        "source": {
            "search_label": attrs.get("label", ""),
            "search_detail": attrs.get("detail", ""),
            "number": identify_attrs.get("number", ""),
            "geoportal_url": identify_attrs.get("geoportal_url", ""),
        },
        "geometry": geometry.model_dump(),
        "bbox_2056": list(bbox) if bbox else None,
        "intent_runs": capability_runs,
    }


@app.post("/sources/store/save")
def save_source_run(payload: SourceStoreSaveRequest) -> dict[str, Any]:
    catalog = _load_source_catalog(payload.workbook_path)
    planner = SourceIngestionPlanner(catalog)
    runner = SourceIngestionRunner()
    plan = planner.plan(
        territory=payload.territory,
        use_case=payload.use_case,
        include_legal=payload.include_legal,
        include_maps=payload.include_maps,
        max_jobs=payload.max_jobs,
    )
    run = runner.run(plan)
    run_id = payload.run_id or f"{payload.territory.lower()}-{payload.use_case}-{len(plan.executable_now) + len(plan.manual_review)}"
    stored = _load_run_store(payload.store_dir).save(
        run_id=run_id,
        payload=run.to_dict(),
        stored_at=payload.stored_at,
    )
    _log_event(
        category="ingestion",
        action="store_save",
        payload={
            "run_id": stored.run_id,
            "store_dir": payload.store_dir,
            "territory": payload.territory,
            "use_case": payload.use_case,
        },
    )
    return stored.to_dict()


@app.post("/sources/store/list")
def list_source_runs(payload: SourceStoreListRequest) -> dict[str, Any]:
    store = _load_run_store(payload.store_dir)
    entries = store.list_runs()
    return {
        "store_dir": payload.store_dir,
        "count": len(entries),
        "runs": [entry.to_dict() for entry in entries],
    }


@app.post("/sources/store/load")
def load_source_run(payload: SourceStoreLoadRequest) -> dict[str, Any]:
    store = _load_run_store(payload.store_dir)
    run = store.load(payload.run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "stored_run_not_found",
                "message": f"Stored ingestion run '{payload.run_id}' was not found.",
            },
        )
    return {
        "store_dir": payload.store_dir,
        "run": run.to_dict(),
    }


@app.post("/reason/from-source-run")
def reason_from_source_run(payload: ReasonFromStoredRunRequest) -> dict[str, Any]:
    store = _load_run_store(payload.store_dir)
    run = store.load(payload.run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "stored_run_not_found",
                "message": f"Stored ingestion run '{payload.run_id}' was not found.",
            },
        )

    context = context_loader.load_from_stored_run(
        run,
        parcel_id=payload.parcel_id,
        overrides=payload.fact_overrides,
    )
    reasoning = engine.query(
        payload.metric,
        context.facts,
        parcel_id=payload.parcel_id,
    )
    return {
        "store_dir": payload.store_dir,
        "run_id": payload.run_id,
        "context": context.to_dict(),
        "reasoning": reasoning,
    }


@app.post("/compile/from-source-run")
def compile_from_source_run(payload: CompileFromStoredRunRequest) -> dict[str, Any]:
    store = _load_run_store(payload.store_dir)
    run = store.load(payload.run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "stored_run_not_found",
                "message": f"Stored ingestion run '{payload.run_id}' was not found.",
            },
        )

    context = context_loader.load_from_stored_run(
        run,
        parcel_id=payload.parcel_id,
        overrides=payload.fact_overrides,
    )
    reasoning_report = _build_reasoning(
        payload.parcel_id,
        context.facts,
        payload.deposit_date,
    )
    dsl_text = build_regulatory_envelope_dsl(context.facts)
    dsl_solution = constraint_engine.solve_dsl(dsl_text).to_dict()
    predictions, prediction_error = _build_predictions(payload.parcel_id, payload.include_predictions)
    report = reporting_engine.generate(
        EratosPayload(
            parcel_id=payload.parcel_id,
            parcel_label=payload.parcel_label,
            reasoning=(
                reasoning_report.get("queries", {}).get("IUS")
                or next(iter(reasoning_report.get("queries", {}).values()), None)
            ),
            dsl_solution=dsl_solution,
            predicted_constraints=predictions,
            portfolio=None,
        )
    ).to_dict()
    result = {
        "store_dir": payload.store_dir,
        "run_id": payload.run_id,
        "context": context.to_dict(),
        "reasoning_report": reasoning_report,
        "dsl_text": dsl_text,
        "dsl_solution": dsl_solution,
        "predicted_constraints": predictions,
        "prediction_error": prediction_error,
        "report": report,
    }
    _log_event(
        category="compile",
        action="compile_from_source_run",
        payload={
            "run_id": payload.run_id,
            "parcel_id": payload.parcel_id,
            "include_predictions": payload.include_predictions,
            "prediction_count": len(predictions),
        },
    )
    return result


@app.post("/compile/from-source-run/store-object")
def compile_from_source_run_and_store_object(payload: CompileFromStoredRunAndStoreRequest) -> dict[str, Any]:
    compiled = compile_from_source_run(payload)

    context = compiled["context"]
    reasoning_report = compiled["reasoning_report"]
    dsl_solution = compiled["dsl_solution"]
    predictions = compiled["predicted_constraints"]

    territory = payload.territory or f"CH_{context['facts'].get('canton', '*')}"
    object_id = payload.object_id or payload.parcel_id

    regulatory_query = reasoning_report.get("queries", {}).get("IUS", {})
    active_rules = [
        step["source"]
        for step in regulatory_query.get("reasoning_steps", [])
        if step.get("status") == "active"
    ]
    defeated_rules = [
        step["source"]
        for step in regulatory_query.get("reasoning_steps", [])
        if step.get("status") != "active"
    ]
    regulatory = RegulatoryState(
        zone_code=str(context["facts"].get("zone", "")),
        labels={"parcel_label": payload.parcel_label or payload.parcel_id},
        active_rules=active_rules + defeated_rules,
        constraints={
            "IUS": regulatory_query.get("final_decision", {}).get("value"),
            "H_max_m": reasoning_report.get("queries", {}).get("H_max_m", {}).get("final_decision", {}).get("value"),
            "setback_m": reasoning_report.get("queries", {}).get("setback_m", {}).get("final_decision", {}).get("value"),
        },
    )
    prediction_state = PredictionState(
        model_id="brick4_graph_ml",
        scores={
            item.get("object_node", f"prediction_{idx}"): float(item.get("confidence_score", 0.0))
            for idx, item in enumerate(predictions)
        },
        graph_ref=f"parcel://{payload.parcel_id}",
        extras={"predictions_count": len(predictions)},
    )
    simulation_state = SimulationState(
        scenario_id="source_run_regulatory_envelope",
        parameters={"dsl_text": compiled["dsl_text"]},
        outcomes=dsl_solution,
    )
    parcel_area = float(context["facts"].get("area_m2", 0) or 0)
    parcel_width = max(1.0, round(parcel_area ** 0.5, 3))
    parcel_height = max(1.0, round(parcel_area / parcel_width, 3))
    parcel_polygon = GeometryEngine.axis_aligned_rectangle(0.0, 0.0, parcel_width, parcel_height)
    setback_distance = float(
        reasoning_report.get("queries", {}).get("setback_m", {}).get("final_decision", {}).get("value", 0.0)
        or 0.0
    )
    build_envelope = GeometryEngine.apply_setback(
        parcel_polygon,
        SetbackZone.uniform(setback_distance),
        parcel_id=payload.parcel_id,
    )
    lineage_engine = LineageEngine()
    lineage_engine.add_node(LineageNode(payload.run_id, "source_run", {"store_dir": payload.store_dir}))
    lineage_engine.add_node(LineageNode(f"context:{payload.parcel_id}", "context", {"confidence": context["confidence"]}))
    lineage_engine.add_node(LineageNode(
        f"reasoning:{payload.parcel_id}",
        "reasoning",
        {"metrics": sorted(reasoning_report.get("queries", {}).keys())},
    ))
    lineage_engine.add_node(LineageNode(
        f"simulation:{payload.parcel_id}",
        "simulation",
        {"status": dsl_solution.get("status", "")},
    ))
    lineage_engine.add_node(LineageNode(
        f"report:{payload.parcel_id}",
        "report",
        {"decision": compiled["report"]["executive_summary"]["decision"]},
    ))
    lineage_engine.add_node(LineageNode(object_id, "territorial_object", {"territory": territory}))
    lineage_engine.add_edge(LineageEdge(payload.run_id, f"context:{payload.parcel_id}", "generated"))
    lineage_engine.add_edge(LineageEdge(f"context:{payload.parcel_id}", f"reasoning:{payload.parcel_id}", "used_by"))
    lineage_engine.add_edge(LineageEdge(f"context:{payload.parcel_id}", f"simulation:{payload.parcel_id}", "used_by"))
    lineage_engine.add_edge(LineageEdge(f"reasoning:{payload.parcel_id}", f"report:{payload.parcel_id}", "derived_from"))
    lineage_engine.add_edge(LineageEdge(f"simulation:{payload.parcel_id}", f"report:{payload.parcel_id}", "derived_from"))
    lineage_engine.add_edge(LineageEdge(f"report:{payload.parcel_id}", object_id, "materialized_as"))
    provenance_graph = lineage_engine.graph.to_dict()
    provenance_trace = lineage_engine.trace_upstream(object_id).to_dict()
    prov_document = prov_mapper.map_chain(
        [
            (payload.run_id, "source_run", f"Source run {payload.run_id}"),
            (f"dataset:{payload.run_id}", "canonical_dataset", f"Dataset from {payload.run_id}"),
            (f"context:{payload.parcel_id}", "territorial_context", f"Context {payload.parcel_id}"),
            (f"reasoning:{payload.parcel_id}", "reasoning_result", f"Reasoning {payload.parcel_id}"),
            (f"simulation:{payload.parcel_id}", "simulation_result", f"Simulation {payload.parcel_id}"),
            (f"report:{payload.parcel_id}", "report", f"Report {payload.parcel_id}"),
            (object_id, "territorial_object", f"Territorial object {object_id}"),
        ]
    )
    prov_json = prov_document.prov_json()
    prov_text = prov_document.to_text()
    obj = create_parcel_object(
        object_id=object_id,
        territory=territory,
        parcel_id=payload.parcel_id,
        context_facts=context["facts"],
        regulatory=regulatory,
        prediction=prediction_state,
        simulation=simulation_state,
        temporal={
            "deposit_date": payload.deposit_date.isoformat() if payload.deposit_date else "",
            "source_run_id": payload.run_id,
        },
        audit_trail=[
            {"action": "context_loaded", "detail": context},
            {"action": "reasoning_compiled", "detail": {"queries": list(reasoning_report.get("queries", {}).keys())}},
            {"action": "dsl_solved", "detail": {"status": dsl_solution.get("status")}},
            {"action": "geometry_envelope_built", "detail": build_envelope.to_dict()},
            {"action": "report_generated", "detail": {"decision": compiled["report"]["executive_summary"]["decision"]}},
        ],
        geometry_refs={
            "parcel_polygon": parcel_polygon.to_dict(),
            "build_envelope": build_envelope.to_dict(),
        },
        source_refs={
            "ingestion_store_dir": payload.store_dir,
            "source_run_id": payload.run_id,
        },
        lineage={
            "pipeline": "source_run->context->reasoning->dsl->report->object",
            "graph": provenance_graph,
            "trace": provenance_trace,
            "prov_json": prov_json,
            "prov_text": prov_text,
        },
    )
    object_store = _load_object_store(payload.object_store_dir)
    stored_path = object_store.save(obj)
    return {
        **compiled,
        "stored_object": obj.to_dict(),
        "stored_path": str(stored_path),
        "provenance_graph": provenance_graph,
        "provenance_trace": provenance_trace,
        "prov_document": prov_document.to_dict(),
        "prov_json": prov_json,
        "prov_text": prov_text,
        "geometry_envelope": build_envelope.to_dict(),
    }


@app.post("/objects/load")
def load_territorial_object(payload: TerritorialObjectLoadRequest) -> dict[str, Any]:
    obj = _load_object_store(payload.object_store_dir).load(payload.object_id)
    return {
        "object_store_dir": payload.object_store_dir,
        "object": obj.to_dict() if obj else None,
    }


@app.post("/objects/list")
def list_territorial_objects(payload: TerritorialObjectListRequest) -> dict[str, Any]:
    rows = _load_object_store(payload.object_store_dir).list_objects(territory=payload.territory)
    return {
        "object_store_dir": payload.object_store_dir,
        "territory": payload.territory,
        "count": len(rows),
        "objects": rows,
    }


@app.post("/objects/query")
def query_territorial_objects(payload: TerritorialObjectQueryRequest) -> dict[str, Any]:
    store = _load_object_store(payload.object_store_dir)
    engine = TerritorialObjectQueryEngine(store)
    query = ObjectQuery(
        territory=payload.territory,
        object_type=payload.object_type,
        canton=payload.canton,
        zone_code=payload.zone_code,
        source_run_id=payload.source_run_id,
        simulation_status=payload.simulation_status,
        has_predictions=payload.has_predictions,
    )
    objects = engine.query(query)
    summary = engine.summarize(query)
    return {
        "object_store_dir": payload.object_store_dir,
        "count": len(objects),
        "summary": summary.to_dict(),
        "objects": [item.to_dict() for item in objects],
    }


@app.post("/datasets/materialize/from-source-run")
def materialize_dataset_from_source_run(payload: DatasetFromSourceRunRequest) -> dict[str, Any]:
    run = _load_run_store(payload.store_dir).load(payload.run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "stored_run_not_found",
                "message": f"Stored ingestion run '{payload.run_id}' was not found.",
            },
        )

    records = []
    for job in run.payload.get("executed_jobs", []):
        records.append(
            {
                "batch_group": job.get("batch_group", ""),
                "connector_name": job.get("connector_name", ""),
                "endpoint": job.get("endpoint", ""),
                "job_id": job.get("job_id", ""),
                "score": job.get("score", 0),
                "source_run_id": payload.run_id,
                "status": job.get("status", ""),
            }
        )
    for job in run.payload.get("skipped_jobs", []):
        records.append(
            {
                "batch_group": job.get("batch_group", ""),
                "connector_name": job.get("connector_name", ""),
                "endpoint": job.get("endpoint", ""),
                "job_id": job.get("job_id", ""),
                "score": job.get("score", 0),
                "source_run_id": payload.run_id,
                "status": job.get("status", ""),
            }
        )

    inferred_territory = payload.territory or f"CH_{payload.run_id.split('-', 1)[0].upper()}" if "-" in payload.run_id else "CH_*"
    dataset = CanonicalDataset(
        dataset_id=payload.dataset_id,
        territory=inferred_territory,
        record_type=payload.record_type,
        records=records,
        metadata={"source_run_id": payload.run_id},
    )
    engine = _load_dataset_store(payload.dataset_store_dir)
    version = engine.materialize(
        dataset,
        storage_format=payload.storage_format,
        manifest_extra={"source_run_id": payload.run_id},
    )
    result = {
        "dataset": {
            "dataset_id": dataset.dataset_id,
            "territory": dataset.territory,
            "record_type": dataset.record_type,
            "row_count": len(dataset.records),
        },
        "version": {
            "version_id": version.version_id,
            "manifest": version.manifest.to_dict(),
            "manifest_path": str(version.manifest_path),
            "data_path": str(version.data_path),
        },
    }
    _log_event(
        category="dataset",
        action="materialize_from_source_run",
        payload={
            "run_id": payload.run_id,
            "dataset_id": dataset.dataset_id,
            "territory": dataset.territory,
            "version_id": version.version_id,
        },
    )
    return result


@app.post("/datasets/load")
def load_dataset(payload: DatasetLoadRequest) -> dict[str, Any]:
    engine = _load_dataset_store(payload.dataset_store_dir)
    dataset = engine.reload(
        payload.dataset_id,
        payload.territory,
        payload.record_type,
        version_id=payload.version_id,
    )
    return {
        "dataset_store_dir": payload.dataset_store_dir,
        "dataset": {
            "dataset_id": dataset.dataset_id,
            "territory": dataset.territory,
            "record_type": dataset.record_type,
            "row_count": len(dataset.records),
            "records": dataset.records,
            "metadata": dataset.metadata,
        },
    }


@app.post("/datasets/versions")
def list_dataset_versions(payload: DatasetListVersionsRequest) -> dict[str, Any]:
    engine = _load_dataset_store(payload.dataset_store_dir)
    versions = engine.list_versions(
        payload.dataset_id,
        payload.territory,
        payload.record_type,
    )
    return {
        "dataset_store_dir": payload.dataset_store_dir,
        "dataset_id": payload.dataset_id,
        "territory": payload.territory,
        "record_type": payload.record_type,
        "count": len(versions),
        "versions": versions,
    }


@app.post("/recompute/plan")
def plan_recompute(payload: RecomputePlanRequest) -> dict[str, Any]:
    store = _load_object_store(payload.object_store_dir)
    engine = IncrementalRecomputeEngine()

    for row in store.list_objects():
        obj = store.load(row["object_id"])
        if obj is None:
            continue
        deps: list[DependencyRef] = []
        source_run_id = str(obj.source_refs.get("source_run_id", ""))
        if source_run_id:
            deps.append(DependencyRef("source", source_run_id))

        pipeline_rules = []
        if obj.regulatory is not None:
            pipeline_rules = obj.regulatory.active_rules
        for rule_source in pipeline_rules:
            deps.append(DependencyRef("rule", str(rule_source)))

        dataset_ref = str(obj.lineage.get("dataset_version_ref", ""))
        if dataset_ref:
            deps.append(DependencyRef("dataset", dataset_ref))

        # Simple jurisprudence heuristic from active rules / audit
        for rule_source in pipeline_rules:
            text = str(rule_source).lower()
            if "ata/" in text or "tf " in text or "jurisprudence" in text:
                deps.append(DependencyRef("jurisprudence", str(rule_source)))

        # Priority heuristic: infeasible / high risk objects first
        priority = 100
        sim_status = ""
        if obj.simulation is not None:
            sim_status = str(obj.simulation.outcomes.get("status", ""))
        if sim_status == "infeasible":
            priority = 10
        elif obj.prediction is not None and obj.prediction.scores:
            priority = 30
        elif obj.regulatory is not None and obj.regulatory.constraints:
            priority = 50

        if deps:
            engine.set_object(obj.object_id, deps, priority=priority)

    changed = [DependencyRef(item.kind, item.ref_id) for item in payload.changed_dependencies]
    plan = engine.plan(changed)
    return {
        "object_store_dir": payload.object_store_dir,
        "changed_dependencies": [item.model_dump() for item in payload.changed_dependencies],
        "plan": plan.to_dict(),
        "count": len(plan.candidates),
    }


@app.post("/benchmark/run")
def run_field_benchmark(payload: BenchmarkRequest) -> dict[str, Any]:
    engine_bench = FieldBenchmarkEngine()
    cases = [
        GroundTruthCase(
            case_id=item.case_id,
            expected_items=frozenset(item.expected_items),
            expected_regulatory=item.expected_regulatory,
            metadata={
                "parcel_id": item.parcel_id,
                "metric": item.metric,
            },
        )
        for item in payload.cases
    ]

    def predict_fn(case: GroundTruthCase) -> SystemPrediction:
        parcel_id = str(case.metadata.get("parcel_id", "unknown"))
        metric = str(case.metadata.get("metric", "IUS"))
        facts = next(item.facts for item in payload.cases if item.case_id == case.case_id)
        result = engine.query(metric, facts, parcel_id=parcel_id)
        final_decision = result.get("final_decision", {})
        predicted_items = {
            step.get("source", "")
            for step in result.get("reasoning_steps", [])
            if step.get("status") == "active" and step.get("source")
        }
        regulatory_output = {
            metric: final_decision.get("value"),
            "source": final_decision.get("source"),
        }
        return SystemPrediction(
            predicted_items=frozenset(predicted_items),
            regulatory_output=regulatory_output,
        )

    report = engine_bench.run(cases, predict_fn)
    return {
        "count": len(cases),
        "report": report.to_dict(),
    }


@app.post("/copilot/plan")
def copilot_plan(payload: CopilotPlanRequest) -> dict[str, Any]:
    planner = OntologyQueryPlanner()
    intent = UserIntent(
        explicit_kind=payload.explicit_kind,
        signals=tuple(payload.signals),
    )
    plan = planner.plan(intent)
    return {
        "intent_kind": plan.intent_kind,
        "plan": plan.to_dict(),
    }


@app.post("/copilot/query")
def copilot_query(payload: CopilotQueryRequest) -> dict[str, Any]:
    planner = OntologyQueryPlanner()
    intent = UserIntent(
        explicit_kind=payload.explicit_kind,
        signals=tuple(payload.signals),
    )
    plan = planner.plan(intent)

    result: dict[str, Any]
    if plan.intent_kind == "reasoning":
        result = engine.full_report(payload.facts, parcel_id=payload.parcel_id)
    elif plan.intent_kind == "simulation":
        dsl_text = build_regulatory_envelope_dsl(payload.facts)
        result = {
            "dsl_text": dsl_text,
            "simulation": constraint_engine.solve_dsl(dsl_text).to_dict(),
        }
    elif plan.intent_kind == "reporting":
        reasoning = engine.query("IUS", payload.facts, parcel_id=payload.parcel_id)
        dsl_text = build_regulatory_envelope_dsl(payload.facts)
        dsl_solution = constraint_engine.solve_dsl(dsl_text).to_dict()
        result = reporting_engine.generate(
            EratosPayload(
                parcel_id=payload.parcel_id,
                reasoning=reasoning,
                dsl_solution=dsl_solution,
                predicted_constraints=[],
                portfolio=None,
            )
        ).to_dict()
    elif plan.intent_kind == "object_lookup":
        query_engine = TerritorialObjectQueryEngine(_load_object_store(payload.object_store_dir))
        objects = query_engine.query(
            ObjectQuery(
                canton=str(payload.facts.get("canton")) if payload.facts.get("canton") else None,
                zone_code=str(payload.facts.get("zone")) if payload.facts.get("zone") else None,
            )
        )
        result = {
            "count": len(objects),
            "objects": [obj.to_dict() for obj in objects],
        }
    else:
        try:
            catalog = _load_source_catalog(DEFAULT_SOURCES_WORKBOOK)
            recommendations = SourceRecommendationEngine(catalog).recommend(
                territory=str(payload.facts.get("canton", "GE")),
                use_case="parcel",
                include_legal=True,
                include_maps=True,
                limit=10,
            )
            result = {
                "count": len(recommendations),
                "sources": [item.to_dict() for item in recommendations],
                "source_error": "",
            }
        except FileNotFoundError:
            result = {
                "count": 0,
                "sources": [],
                "source_error": f"default workbook not found: {DEFAULT_SOURCES_WORKBOOK}",
            }

    return {
        "intent_kind": plan.intent_kind,
        "plan": plan.to_dict(),
        "result": result,
    }


@app.post("/alerts/assess")
def assess_change_alert(payload: ChangeAlertRequest) -> dict[str, Any]:
    event = ChangeEvent(
        event_id=payload.event.event_id,
        event_type=ChangeEventType(payload.event.event_type),
        rule_id=payload.event.rule_id,
        rule_kind=RuleKind(payload.event.rule_kind) if payload.event.rule_kind else None,
        affected_cantons=payload.event.affected_cantons,
        affected_zones=payload.event.affected_zones,
        affected_metrics=payload.event.affected_metrics,
        named_parcels=payload.event.named_parcels,
        graph_nodes=payload.event.graph_nodes,
        description=payload.event.description,
        source=payload.event.source,
    )
    watched = [
        WatchedObject(
            object_id=item.object_id,
            object_type=item.object_type,
            label=item.label,
            canton=item.canton,
            zone=item.zone,
            metrics_used=item.metrics_used,
            active_rules=item.active_rules,
            graph_nodes=item.graph_nodes,
        )
        for item in payload.watched_objects
    ]
    return change_alert_engine.assess(event, watched).to_dict()


@app.post("/compile/full")
def compile_full(payload: FullCompileRequest) -> dict[str, Any]:
    territory = payload.facts.get("canton", payload.territory)
    reasoning_report = _build_reasoning(payload.parcel_id, payload.facts, payload.deposit_date)
    extracted_rules = (
        nlp_engine.process(payload.raw_text, payload.source_document, territory)
        if payload.raw_text
        else None
    )
    dsl_solution = (
        constraint_engine.solve_dsl(payload.dsl_text).to_dict()
        if payload.dsl_text
        else None
    )
    predictions, prediction_error = _build_predictions(payload.parcel_id, payload.include_predictions)
    portfolio_result = _build_portfolio_result(payload.scenarios)
    change_assessment = _build_change_assessment(
        payload.change_event,
        payload.parcel_id,
        payload.parcel_label,
        payload.facts,
        payload.scenarios,
    )
    reporting_input = EratosPayload(
        parcel_id=payload.parcel_id,
        parcel_label=payload.parcel_label,
        reasoning=(reasoning_report.get("queries", {}).get("IUS") or next(iter(reasoning_report.get("queries", {}).values()), None)),
        dsl_solution=dsl_solution,
        predicted_constraints=predictions,
        portfolio=portfolio_result,
    )
    report = reporting_engine.generate(reporting_input).to_dict()

    result = {
        "parcel_id": payload.parcel_id,
        "parcel_label": payload.parcel_label,
        "territory": territory,
        "deposit_date": payload.deposit_date.isoformat() if payload.deposit_date else None,
        "facts": payload.facts,
        "reasoning_report": reasoning_report,
        "extracted_rules": extracted_rules,
        "dsl_solution": dsl_solution,
        "predicted_constraints": predictions,
        "prediction_error": prediction_error,
        "portfolio": portfolio_result,
        "change_alerts": change_assessment,
        "investor_report": report,
    }
    _log_event(
        category="compile",
        action="compile_full",
        payload={
            "parcel_id": payload.parcel_id,
            "territory": territory,
            "include_predictions": payload.include_predictions,
            "prediction_count": len(predictions),
            "portfolio_scenarios": len(payload.scenarios),
            "has_raw_text": bool(payload.raw_text),
        },
    )
    return result


app.include_router(v1)
