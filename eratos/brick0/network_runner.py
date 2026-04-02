from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests

from .ingest import IngestionBatchPlan, SourceIngestionJob


SUPPORTED_CONNECTOR_KINDS = {"arcgis", "wfs", "rest"}


@dataclass
class LiveExecutedJob:
    job_id: str
    status: str
    connector_name: str
    connector_kind: str
    request_url: str
    http_status: Optional[int]
    content_type: str
    response_preview: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "connector_name": self.connector_name,
            "connector_kind": self.connector_kind,
            "request_url": self.request_url,
            "http_status": self.http_status,
            "content_type": self.content_type,
            "response_preview": self.response_preview,
            "message": self.message,
        }


@dataclass
class LiveIngestionRunResult:
    executed_jobs: list[LiveExecutedJob]
    failed_jobs: list[LiveExecutedJob]
    skipped_jobs: list[LiveExecutedJob]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "executed_count": len(self.executed_jobs),
            "failed_count": len(self.failed_jobs),
            "skipped_count": len(self.skipped_jobs),
            "summary": self.summary,
            "executed_jobs": [job.to_dict() for job in self.executed_jobs],
            "failed_jobs": [job.to_dict() for job in self.failed_jobs],
            "skipped_jobs": [job.to_dict() for job in self.skipped_jobs],
        }


class LiveSourceIngestionRunner:
    """
    Exécuteur réseau léger pour les connecteurs prioritaires.

    Il cible les services interrogables immédiatement:
    - ArcGIS REST
    - WFS
    - REST simple
    """

    def __init__(self, timeout: float = 20.0, session: Optional[requests.Session] = None):
        self.timeout = timeout
        self.session = session or requests.Session()

    def run(self, plan: IngestionBatchPlan) -> LiveIngestionRunResult:
        executed_jobs: list[LiveExecutedJob] = []
        failed_jobs: list[LiveExecutedJob] = []
        skipped_jobs: list[LiveExecutedJob] = []

        for job in plan.executable_now:
            if job.connector.connector_kind not in SUPPORTED_CONNECTOR_KINDS:
                skipped_jobs.append(self._skip(job, "unsupported connector kind for live execution"))
                continue

            try:
                executed_jobs.append(self._execute(job))
            except Exception as exc:  # pragma: no cover - exercised via tests with monkeypatch
                failed_jobs.append(self._fail(job, str(exc)))

        for job in plan.manual_review:
            skipped_jobs.append(self._skip(job, "manual review required before live execution"))

        executed_jobs.sort(key=lambda item: item.job_id)
        failed_jobs.sort(key=lambda item: item.job_id)
        skipped_jobs.sort(key=lambda item: item.job_id)

        summary = (
            f"{len(executed_jobs)} job(s) live exécuté(s), "
            f"{len(failed_jobs)} échec(s), "
            f"{len(skipped_jobs)} ignoré(s)."
        )
        return LiveIngestionRunResult(
            executed_jobs=executed_jobs,
            failed_jobs=failed_jobs,
            skipped_jobs=skipped_jobs,
            summary=summary,
        )

    def _execute(self, job: SourceIngestionJob) -> LiveExecutedJob:
        request_url = self._build_request_url(job)
        response = self.session.get(request_url, timeout=self.timeout)
        response.raise_for_status()

        content_type = response.headers.get("content-type", "")
        preview = self._preview_response(response)
        return LiveExecutedJob(
            job_id=job.job_id,
            status="executed",
            connector_name=job.connector.name,
            connector_kind=job.connector.connector_kind,
            request_url=request_url,
            http_status=response.status_code,
            content_type=content_type,
            response_preview=preview,
            message="Live fetch completed successfully.",
        )

    def _skip(self, job: SourceIngestionJob, message: str) -> LiveExecutedJob:
        return LiveExecutedJob(
            job_id=job.job_id,
            status="skipped",
            connector_name=job.connector.name,
            connector_kind=job.connector.connector_kind,
            request_url=job.connector.endpoint,
            http_status=None,
            content_type="",
            response_preview="",
            message=message,
        )

    def _fail(self, job: SourceIngestionJob, message: str) -> LiveExecutedJob:
        return LiveExecutedJob(
            job_id=job.job_id,
            status="failed",
            connector_name=job.connector.name,
            connector_kind=job.connector.connector_kind,
            request_url=self._build_request_url(job),
            http_status=None,
            content_type="",
            response_preview="",
            message=message,
        )

    def _build_request_url(self, job: SourceIngestionJob) -> str:
        connector = job.connector
        parsed = urlparse(connector.endpoint)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))

        if connector.connector_kind == "arcgis":
            query.setdefault("f", "json")
        elif connector.connector_kind == "wfs":
            query.setdefault("SERVICE", "WFS")
            query.setdefault("REQUEST", "GetCapabilities")

        updated_query = urlencode(query)
        return urlunparse(parsed._replace(query=updated_query))

    @staticmethod
    def _preview_response(response: requests.Response) -> str:
        try:
            payload = response.json()
            preview = str(payload)
        except ValueError:
            preview = response.text
        return preview[:240]
