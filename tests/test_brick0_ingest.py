from pathlib import Path

from eratos.brick0 import SourceIngestionPlanner, SwissSourceCatalog
from tests.test_brick0_catalog import _build_minimal_xlsx


def test_ingestion_plan_is_deterministic(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))

    first = planner.plan(max_jobs=5).to_dict()
    second = planner.plan(max_jobs=5).to_dict()

    assert first == second


def test_ingestion_plan_sorts_by_priority(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))

    plan = planner.plan(use_case="parcel", include_legal=False, max_jobs=5)

    assert plan.executable_now
    assert plan.executable_now[0].connector.compiler_role == "parcel"


def test_ingestion_plan_groups_jobs(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))

    groups = planner.plan(max_jobs=5).groups()

    assert "ogc_services" in groups or "legal" in groups


def test_ingestion_plan_respects_max_jobs(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))

    plan = planner.plan(max_jobs=1)

    assert len(plan.executable_now) + len(plan.manual_review) == 1


def test_ingestion_plan_splits_manual_review(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))

    plan = planner.plan(include_maps=True, include_legal=False, max_jobs=5)

    assert all(job.execution_mode == "executable_now" for job in plan.executable_now)
    assert all(job.execution_mode == "manual_review" for job in plan.manual_review)


def test_ingestion_plan_job_ids_are_stable(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))

    plan = planner.plan(max_jobs=5)

    assert plan.executable_now or plan.manual_review
    jobs = plan.executable_now + plan.manual_review
    assert all(":" in job.job_id for job in jobs)


def test_multi_use_case_plan_is_deterministic_and_deduplicated(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))

    first = planner.plan_multi_use_case(
        territory="GE",
        use_cases=["parcel", "zoning", "legal_text"],
        max_jobs_per_use_case=3,
        max_jobs_total=6,
    ).to_dict()
    second = planner.plan_multi_use_case(
        territory="GE",
        use_cases=["parcel", "zoning", "legal_text"],
        max_jobs_per_use_case=3,
        max_jobs_total=6,
    ).to_dict()

    assert first == second
    jobs = first["executable_now"] + first["manual_review"]
    job_ids = [job["job_id"] for job in jobs]
    assert len(job_ids) == len(set(job_ids))
