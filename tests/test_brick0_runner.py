"""Tests Brique 0 — SourceIngestionRunner."""

from __future__ import annotations

from pathlib import Path

import json
import pytest

from eratos.brick0 import SourceIngestionPlanner, SwissSourceCatalog
from eratos.brick0.runner import IngestionRunResult, SourceIngestionRunner
from tests.test_brick0_catalog import _build_minimal_xlsx


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

@pytest.fixture
def plan(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))
    return planner.plan(max_jobs=10)


@pytest.fixture
def runner() -> SourceIngestionRunner:
    return SourceIngestionRunner()


@pytest.fixture
def result(runner, plan):
    return runner.run(plan)


# ════════════════════════════════════════════════════════════════
# TEST 1 — Exécution des jobs exécutables
# ════════════════════════════════════════════════════════════════

def test_executable_now_jobs_are_executed(runner, plan):
    result = runner.run(plan)
    executed_ids = {j.job_id for j in result.executed_jobs}
    plan_ids = {j.job_id for j in plan.executable_now}
    assert executed_ids == plan_ids


def test_executed_jobs_have_status_executed(result):
    assert all(j.status == "executed" for j in result.executed_jobs)


def test_executed_jobs_have_endpoint(result):
    assert all(j.endpoint for j in result.executed_jobs)


def test_executed_jobs_have_nonempty_message(result):
    assert all(j.message for j in result.executed_jobs)


# ════════════════════════════════════════════════════════════════
# TEST 2 — Skip des jobs manual_review
# ════════════════════════════════════════════════════════════════

def test_manual_review_jobs_are_skipped(runner, plan):
    result = runner.run(plan)
    skipped_ids = {j.job_id for j in result.skipped_jobs}
    manual_ids  = {j.job_id for j in plan.manual_review}
    assert skipped_ids == manual_ids


def test_skipped_jobs_have_status_skipped(result):
    assert all(j.status == "skipped" for j in result.skipped_jobs)


def test_skipped_jobs_have_message(result):
    assert all(j.message for j in result.skipped_jobs)


def test_no_crossover_between_executed_and_skipped(result):
    executed_ids = {j.job_id for j in result.executed_jobs}
    skipped_ids  = {j.job_id for j in result.skipped_jobs}
    assert executed_ids.isdisjoint(skipped_ids)


# ════════════════════════════════════════════════════════════════
# TEST 3 — Résumé global correct
# ════════════════════════════════════════════════════════════════

def test_summary_is_string(result):
    assert isinstance(result.summary, str)
    assert len(result.summary) > 0


def test_summary_mentions_executed_count(runner, plan):
    result = runner.run(plan)
    assert str(len(plan.executable_now)) in result.summary


def test_summary_mentions_skipped_count(runner, plan):
    result = runner.run(plan)
    assert str(len(plan.manual_review)) in result.summary


def test_to_dict_counts_match(result):
    d = result.to_dict()
    assert d["executed_count"] == len(result.executed_jobs)
    assert d["skipped_count"]  == len(result.skipped_jobs)


def test_to_dict_total_is_consistent(runner, plan):
    result = runner.run(plan)
    d = result.to_dict()
    assert d["executed_count"] + d["skipped_count"] == len(plan.executable_now) + len(plan.manual_review)


# ════════════════════════════════════════════════════════════════
# TEST 4 — Ordre stable
# ════════════════════════════════════════════════════════════════

def test_executed_order_is_stable(runner, plan):
    r1 = runner.run(plan)
    r2 = runner.run(plan)
    assert [j.job_id for j in r1.executed_jobs] == [j.job_id for j in r2.executed_jobs]


def test_skipped_order_is_stable(runner, plan):
    r1 = runner.run(plan)
    r2 = runner.run(plan)
    assert [j.job_id for j in r1.skipped_jobs] == [j.job_id for j in r2.skipped_jobs]


def test_groups_keys_are_sorted(result):
    keys = list(result.groups().keys())
    assert keys == sorted(keys)


def test_executed_sorted_by_batch_group_then_job_id(result):
    jobs = result.executed_jobs
    sort_keys = [(j.batch_group, j.job_id) for j in jobs]
    assert sort_keys == sorted(sort_keys)


# ════════════════════════════════════════════════════════════════
# TEST 5 — Sérialisation correcte
# ════════════════════════════════════════════════════════════════

def test_to_dict_is_json_serializable(result):
    serialized = json.dumps(result.to_dict(), ensure_ascii=False)
    assert len(serialized) > 10


def test_to_dict_top_level_keys(result):
    d = result.to_dict()
    assert "executed_count" in d
    assert "skipped_count"  in d
    assert "summary"        in d
    assert "groups"         in d
    assert "executed_jobs"  in d
    assert "skipped_jobs"   in d


def test_executed_job_dict_fields(result):
    if not result.executed_jobs:
        pytest.skip("Pas de job exécuté dans ce plan minimal")
    d = result.executed_jobs[0].to_dict()
    for key in ("job_id", "execution_mode", "status", "batch_group",
                "connector_name", "endpoint", "score", "message"):
        assert key in d, f"Clé manquante : {key}"


def test_skipped_job_dict_fields(result):
    if not result.skipped_jobs:
        pytest.skip("Pas de job skippé dans ce plan minimal")
    d = result.skipped_jobs[0].to_dict()
    for key in ("job_id", "execution_mode", "status", "batch_group",
                "connector_name", "endpoint", "score", "message"):
        assert key in d, f"Clé manquante : {key}"
