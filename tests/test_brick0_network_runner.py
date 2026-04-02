from __future__ import annotations

from pathlib import Path

import requests

from eratos.brick0 import SourceIngestionPlanner, SwissSourceCatalog
from eratos.brick0.network_runner import LiveSourceIngestionRunner
from tests.test_brick0_catalog import _build_minimal_xlsx


class FakeResponse:
    def __init__(self, status_code=200, json_payload=None, text="", content_type="application/json"):
        self.status_code = status_code
        self._json_payload = json_payload
        self.text = text
        self.headers = {"content-type": content_type}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        if self._json_payload is None:
            raise ValueError("not json")
        return self._json_payload


class FakeSession:
    def __init__(self, response: FakeResponse | None = None, fail: bool = False):
        self.response = response or FakeResponse(json_payload={"ok": True})
        self.fail = fail
        self.calls: list[str] = []

    def get(self, url: str, timeout: float = 20.0):
        self.calls.append(url)
        if self.fail:
            raise requests.RequestException("network down")
        return self.response


def _plan(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)
    planner = SourceIngestionPlanner(SwissSourceCatalog.from_xlsx(str(workbook)))
    return planner.plan(include_legal=False, max_jobs=5)


def test_live_runner_executes_supported_jobs(tmp_path: Path):
    session = FakeSession()
    runner = LiveSourceIngestionRunner(session=session)

    result = runner.run(_plan(tmp_path))

    assert result.executed_jobs
    assert all(job.status == "executed" for job in result.executed_jobs)
    assert session.calls


def test_live_runner_adds_arcgis_json_param(tmp_path: Path):
    session = FakeSession()
    runner = LiveSourceIngestionRunner(session=session)

    result = runner.run(_plan(tmp_path))

    assert result.executed_jobs
    assert any("f=json" in call for call in session.calls)


def test_live_runner_marks_failures(tmp_path: Path):
    session = FakeSession(fail=True)
    runner = LiveSourceIngestionRunner(session=session)

    result = runner.run(_plan(tmp_path))

    assert result.failed_jobs
    assert all(job.status == "failed" for job in result.failed_jobs)


def test_live_runner_serializes_result(tmp_path: Path):
    session = FakeSession()
    runner = LiveSourceIngestionRunner(session=session)

    payload = runner.run(_plan(tmp_path)).to_dict()

    assert "executed_count" in payload
    assert "failed_count" in payload
    assert "skipped_count" in payload


def test_live_runner_summary_mentions_counts(tmp_path: Path):
    session = FakeSession()
    runner = LiveSourceIngestionRunner(session=session)

    summary = runner.run(_plan(tmp_path)).summary

    assert "live exécuté(s)" in summary
