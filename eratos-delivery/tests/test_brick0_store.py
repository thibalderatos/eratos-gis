"""Tests — IngestionRunStore (delivery)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eratos.brick0 import IngestionRunStore, StoredIngestionRun


@pytest.fixture
def store(tmp_path: Path) -> IngestionRunStore:
    return IngestionRunStore(tmp_path / "runs")


def _payload(executed: int = 2, skipped: int = 1) -> dict:
    return {
        "executed_count": executed,
        "skipped_count": skipped,
        "summary": f"{executed} ok, {skipped} skip",
    }


def test_save_returns_stored_run(store):
    run = store.save("run-001", _payload(), stored_at="2026-04-02T10:00:00+00:00")
    assert isinstance(run, StoredIngestionRun)
    assert run.run_id == "run-001"
    assert run.date_prefix == "2026-04-02"


def test_load_roundtrip(store):
    payload = _payload(executed=3, skipped=2)
    store.save("run-002", payload, stored_at="2026-04-02T11:00:00+00:00")
    loaded = store.load("run-002")
    assert loaded is not None
    assert loaded.payload["executed_count"] == 3


def test_load_unknown_returns_none(store):
    assert store.load("missing") is None


def test_overwrite_same_run_id(store):
    store.save("run-dup", _payload(executed=1), stored_at="2026-04-02T14:00:00+00:00")
    store.save("run-dup", _payload(executed=5), stored_at="2026-04-02T14:00:00+00:00")
    assert store.load("run-dup").payload["executed_count"] == 5
    assert store.list_ids().count("run-dup") == 1


def test_list_runs_sorted(store):
    store.save("a", _payload(), stored_at="2026-04-02T15:00:00+00:00")
    store.save("b", _payload(), stored_at="2026-04-02T16:00:00+00:00")
    ids = [e.run_id for e in store.list_runs()]
    assert set(ids) == {"a", "b"}
