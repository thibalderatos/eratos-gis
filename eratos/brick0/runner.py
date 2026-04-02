from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .ingest import IngestionBatchPlan, SourceIngestionJob


@dataclass
class ExecutedJob:
    job_id: str
    execution_mode: str
    status: str
    batch_group: str
    connector_name: str
    endpoint: str
    score: int
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "execution_mode": self.execution_mode,
            "status": self.status,
            "batch_group": self.batch_group,
            "connector_name": self.connector_name,
            "endpoint": self.endpoint,
            "score": self.score,
            "message": self.message,
        }


@dataclass
class IngestionRunResult:
    executed_jobs: list[ExecutedJob]
    skipped_jobs: list[ExecutedJob]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "executed_count": len(self.executed_jobs),
            "skipped_count": len(self.skipped_jobs),
            "summary": self.summary,
            "groups": self.groups(),
            "executed_jobs": [job.to_dict() for job in self.executed_jobs],
            "skipped_jobs": [job.to_dict() for job in self.skipped_jobs],
        }

    def groups(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for job in self.executed_jobs + self.skipped_jobs:
            counts[job.batch_group] = counts.get(job.batch_group, 0) + 1
        return dict(sorted(counts.items()))


class SourceIngestionRunner:
    """
    Runner déterministe de jobs d'ingestion.

    Il n'appelle pas encore le réseau en masse: il structure l'exécution de façon
    auditable et marque clairement les jobs exécutés vs mis de côté.
    """

    def run(self, plan: IngestionBatchPlan) -> IngestionRunResult:
        executed = [self._execute(job) for job in plan.executable_now]
        skipped = [self._skip(job) for job in plan.manual_review]

        executed.sort(key=self._sort_key)
        skipped.sort(key=self._sort_key)
        summary = (
            f"{len(executed)} job(s) exécuté(s), "
            f"{len(skipped)} job(s) en revue manuelle."
        )
        return IngestionRunResult(
            executed_jobs=executed,
            skipped_jobs=skipped,
            summary=summary,
        )

    @staticmethod
    def _execute(job: SourceIngestionJob) -> ExecutedJob:
        return ExecutedJob(
            job_id=job.job_id,
            execution_mode=job.execution_mode,
            status="executed",
            batch_group=job.batch_group,
            connector_name=job.connector.name,
            endpoint=job.connector.endpoint,
            score=job.score,
            message=f"Connector {job.connector.connector_kind} ready for ingestion.",
        )

    @staticmethod
    def _skip(job: SourceIngestionJob) -> ExecutedJob:
        return ExecutedJob(
            job_id=job.job_id,
            execution_mode=job.execution_mode,
            status="skipped",
            batch_group=job.batch_group,
            connector_name=job.connector.name,
            endpoint=job.connector.endpoint,
            score=job.score,
            message="Manual review required before execution.",
        )

    @staticmethod
    def _sort_key(job: ExecutedJob) -> tuple[str, str]:
        return (job.batch_group, job.job_id)
