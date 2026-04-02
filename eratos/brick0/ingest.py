from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .catalog import SourceConnector, SwissSourceCatalog
from .recommend import SourceRecommendation, SourceRecommendationEngine


MANUAL_REVIEW_KINDS = {"wms", "wmts", "tiles_3d"}


@dataclass
class SourceIngestionJob:
    job_id: str
    connector: SourceConnector
    score: int
    reasons: list[str] = field(default_factory=list)
    execution_mode: str = "executable_now"
    batch_group: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "score": self.score,
            "reasons": self.reasons,
            "execution_mode": self.execution_mode,
            "batch_group": self.batch_group,
            "connector": self.connector.to_dict(),
        }


@dataclass
class IngestionBatchPlan:
    executable_now: list[SourceIngestionJob]
    manual_review: list[SourceIngestionJob]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_jobs": len(self.executable_now) + len(self.manual_review),
            "executable_now_count": len(self.executable_now),
            "manual_review_count": len(self.manual_review),
            "groups": self.groups(),
            "executable_now": [job.to_dict() for job in self.executable_now],
            "manual_review": [job.to_dict() for job in self.manual_review],
        }

    def groups(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for job in self.executable_now + self.manual_review:
            counts[job.batch_group] = counts.get(job.batch_group, 0) + 1
        return dict(sorted(counts.items()))


class SourceIngestionPlanner:
    def __init__(self, catalog: SwissSourceCatalog):
        self.catalog = catalog
        self.recommendation_engine = SourceRecommendationEngine(catalog)

    def plan(
        self,
        *,
        territory: str = "",
        use_case: str = "parcel",
        include_legal: bool = True,
        include_maps: bool = True,
        max_jobs: int = 20,
    ) -> IngestionBatchPlan:
        recommendations = self.recommendation_engine.recommend(
            territory=territory,
            use_case=use_case,
            include_legal=include_legal,
            include_maps=include_maps,
            limit=max_jobs,
        )

        executable_now: list[SourceIngestionJob] = []
        manual_review: list[SourceIngestionJob] = []

        for recommendation in recommendations:
            job = self._build_job(recommendation)
            if job.execution_mode == "manual_review":
                manual_review.append(job)
            else:
                executable_now.append(job)

        executable_now.sort(key=self._sort_key)
        manual_review.sort(key=self._sort_key)
        return IngestionBatchPlan(executable_now=executable_now, manual_review=manual_review)

    def plan_multi_use_case(
        self,
        *,
        territory: str = "",
        use_cases: list[str],
        include_legal: bool = True,
        include_maps: bool = True,
        max_jobs_per_use_case: int = 5,
        max_jobs_total: int | None = None,
    ) -> IngestionBatchPlan:
        deduped: dict[tuple[str, str], SourceRecommendation] = {}

        for use_case in use_cases:
            recommendations = self.recommendation_engine.recommend(
                territory=territory,
                use_case=use_case,
                include_legal=include_legal,
                include_maps=include_maps,
                limit=max_jobs_per_use_case,
            )
            for recommendation in recommendations:
                key = (
                    recommendation.connector.name,
                    recommendation.connector.endpoint,
                )
                existing = deduped.get(key)
                if existing is None or recommendation.score > existing.score:
                    deduped[key] = SourceRecommendation(
                        connector=recommendation.connector,
                        score=recommendation.score,
                        reasons=sorted(set(recommendation.reasons + [f"use_case={use_case}"])),
                    )
                else:
                    existing.reasons = sorted(set(existing.reasons + [f"use_case={use_case}"]))

        recommendations = sorted(
            deduped.values(),
            key=lambda item: (-item.score, -item.connector.priority, item.connector.name),
        )
        if max_jobs_total is not None:
            recommendations = recommendations[:max_jobs_total]

        executable_now: list[SourceIngestionJob] = []
        manual_review: list[SourceIngestionJob] = []
        for recommendation in recommendations:
            job = self._build_job(recommendation)
            if job.execution_mode == "manual_review":
                manual_review.append(job)
            else:
                executable_now.append(job)

        executable_now.sort(key=self._sort_key)
        manual_review.sort(key=self._sort_key)
        return IngestionBatchPlan(executable_now=executable_now, manual_review=manual_review)

    def _build_job(self, recommendation: SourceRecommendation) -> SourceIngestionJob:
        connector = recommendation.connector
        execution_mode = (
            "manual_review"
            if connector.connector_kind in MANUAL_REVIEW_KINDS
            else "executable_now"
        )
        batch_group = self._batch_group(connector)
        return SourceIngestionJob(
            job_id=self._job_id(connector),
            connector=connector,
            score=recommendation.score,
            reasons=recommendation.reasons,
            execution_mode=execution_mode,
            batch_group=batch_group,
        )

    @staticmethod
    def _job_id(connector: SourceConnector) -> str:
        slug = connector.name.lower()
        cleaned = "".join(char if char.isalnum() else "-" for char in slug).strip("-")
        compact = "-".join(part for part in cleaned.split("-") if part)[:48]
        return f"{connector.connector_kind}:{compact}"

    @staticmethod
    def _batch_group(connector: SourceConnector) -> str:
        if connector.connector_kind == "legal_corpus":
            return "legal"
        if connector.connector_kind in {"arcgis", "wfs", "wms", "wmts"}:
            return "ogc_services"
        if connector.connector_kind in {"stac", "tiles_3d"}:
            return "imagery_3d"
        return "rest_catalogs"

    @staticmethod
    def _sort_key(job: SourceIngestionJob) -> tuple[int, str, str]:
        return (-job.score, job.batch_group, job.job_id)
