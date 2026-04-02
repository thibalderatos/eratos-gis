from __future__ import annotations

from typing import Any, Literal

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from eratos.api.v1 import router as v1_router
from eratos.brick3.engine import EratosReasoningEngine


class ReasonRequest(BaseModel):
    parcel_id: str
    metric: Literal["H_max_m", "IUS", "setback_m"]
    facts: dict[str, Any] = Field(default_factory=dict)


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


app = FastAPI(title="Eratos API", version="0.1.0")
app.include_router(v1_router, prefix="/v1")
engine = EratosReasoningEngine()


@app.get("/health")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/reason", response_model=ReasonResponse)
def reason(payload: ReasonRequest) -> dict[str, Any]:
    return engine.query(payload.metric, payload.facts, parcel_id=payload.parcel_id)

