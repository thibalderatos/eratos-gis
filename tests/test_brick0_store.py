"""Tests Brique 0 — IngestionRunStore."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eratos.brick0.store import IngestionRunStore, StoredIngestionRun


# ════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════

@pytest.fixture
def store(tmp_path: Path) -> IngestionRunStore:
    return IngestionRunStore(tmp_path / "runs")


def _payload(executed: int = 2, skipped: int = 1) -> dict:
    return {
        "executed_count": executed,
        "skipped_count": skipped,
        "summary": f"{executed} job(s) exécuté(s), {skipped} job(s) en revue manuelle.",
        "groups": {"ogc_services": executed},
        "executed_jobs": [{"job_id": f"j{i}", "status": "executed"} for i in range(executed)],
        "skipped_jobs":  [{"job_id": f"s{i}", "status": "skipped"} for i in range(skipped)],
    }


# ════════════════════════════════════════════════════════════════
# TEST 1 — Save / Load
# ════════════════════════════════════════════════════════════════

def test_save_returns_stored_run(store):
    run = store.save("run-001", _payload(), stored_at="2026-04-02T10:00:00+00:00")
    assert isinstance(run, StoredIngestionRun)
    assert run.run_id == "run-001"
    assert run.date_prefix == "2026-04-02"


def test_load_returns_same_payload(store):
    payload = _payload(executed=3, skipped=2)
    store.save("run-002", payload, stored_at="2026-04-02T11:00:00+00:00")

    loaded = store.load("run-002")
    assert loaded is not None
    assert loaded.run_id == "run-002"
    assert loaded.payload["executed_count"] == 3
    assert loaded.payload["skipped_count"] == 2


def test_load_unknown_id_returns_none(store):
    assert store.load("does-not-exist") is None


def test_save_creates_json_file_on_disk(store, tmp_path):
    store.save("run-003", _payload(), stored_at="2026-04-02T12:00:00+00:00")
    json_path = tmp_path / "runs" / "2026-04-02" / "run-003.json"
    assert json_path.exists()


def test_json_file_is_valid(store, tmp_path):
    store.save("run-004", _payload(), stored_at="2026-04-02T13:00:00+00:00")
    json_path = tmp_path / "runs" / "2026-04-02" / "run-004.json"
    data = json.loads(json_path.read_text())
    assert data["run_id"] == "run-004"
    assert "payload" in data
    assert "stored_at" in data


def test_overwrite_same_run_id_is_idempotent(store):
    store.save("run-dup", _payload(executed=1), stored_at="2026-04-02T14:00:00+00:00")
    store.save("run-dup", _payload(executed=5), stored_at="2026-04-02T14:00:00+00:00")
    loaded = store.load("run-dup")
    assert loaded.payload["executed_count"] == 5   # dernier écrase
    assert store.list_ids().count("run-dup") == 1  # pas de doublon dans l'index


# ════════════════════════════════════════════════════════════════
# TEST 2 — List
# ════════════════════════════════════════════════════════════════

def test_list_runs_empty_store(store):
    assert store.list_runs() == []


def test_list_runs_returns_all_saved(store):
    store.save("r1", _payload(), stored_at="2026-04-01T10:00:00+00:00")
    store.save("r2", _payload(), stored_at="2026-04-02T10:00:00+00:00")
    ids = store.list_ids()
    assert "r1" in ids
    assert "r2" in ids


def test_list_runs_count(store):
    for i in range(4):
        store.save(f"run-{i}", _payload(), stored_at=f"2026-04-0{i+1}T10:00:00+00:00")
    assert len(store.list_runs()) == 4


def test_list_runs_entries_have_counts(store):
    store.save("run-c", _payload(executed=7, skipped=3), stored_at="2026-04-02T15:00:00+00:00")
    entries = store.list_runs()
    entry = next(e for e in entries if e.run_id == "run-c")
    assert entry.executed_count == 7
    assert entry.skipped_count == 3


# ════════════════════════════════════════════════════════════════
# TEST 3 — Lecture par id
# ════════════════════════════════════════════════════════════════

def test_load_by_id_correct_content(store):
    store.save("run-A", _payload(executed=2), stored_at="2026-04-01T08:00:00+00:00")
    store.save("run-B", _payload(executed=9), stored_at="2026-04-02T08:00:00+00:00")

    a = store.load("run-A")
    b = store.load("run-B")
    assert a.payload["executed_count"] == 2
    assert b.payload["executed_count"] == 9


def test_load_preserves_all_payload_fields(store):
    payload = _payload()
    store.save("run-full", payload, stored_at="2026-04-02T16:00:00+00:00")
    loaded = store.load("run-full")
    assert loaded.payload["summary"] == payload["summary"]
    assert loaded.payload["groups"] == payload["groups"]
    assert loaded.payload["executed_jobs"] == payload["executed_jobs"]


# ════════════════════════════════════════════════════════════════
# TEST 4 — Stabilité déterministe
# ════════════════════════════════════════════════════════════════

def test_save_load_is_deterministic(store):
    payload = _payload(executed=4, skipped=1)
    ts = "2026-04-02T17:00:00+00:00"
    store.save("run-det", payload, stored_at=ts)
    r1 = store.load("run-det")
    r2 = store.load("run-det")
    assert r1.to_dict() == r2.to_dict()


def test_list_order_is_stable(store):
    for i in range(3):
        store.save(f"stable-{i}", _payload(), stored_at=f"2026-04-0{i+1}T10:00:00+00:00")
    ids1 = store.list_ids()
    ids2 = store.list_ids()
    assert ids1 == ids2


def test_index_sorted_most_recent_first(store):
    store.save("old", _payload(), stored_at="2026-04-01T10:00:00+00:00")
    store.save("new", _payload(), stored_at="2026-04-03T10:00:00+00:00")
    store.save("mid", _payload(), stored_at="2026-04-02T10:00:00+00:00")
    ids = store.list_ids()
    assert ids.index("new") < ids.index("mid") < ids.index("old")


# ════════════════════════════════════════════════════════════════
# TEST 5 — Contenu JSON correct
# ════════════════════════════════════════════════════════════════

def test_stored_run_to_dict_keys(store):
    run = store.save("run-dict", _payload(), stored_at="2026-04-02T18:00:00+00:00")
    d = run.to_dict()
    for key in ("run_id", "stored_at", "date_prefix", "payload"):
        assert key in d


def test_json_file_has_sorted_keys(store, tmp_path):
    store.save("run-sorted", _payload(), stored_at="2026-04-02T19:00:00+00:00")
    raw = (tmp_path / "runs" / "2026-04-02" / "run-sorted.json").read_text()
    # sort_keys=True : "date_prefix" < "payload" < "run_id" < "stored_at"
    pos_date    = raw.index('"date_prefix"')
    pos_payload = raw.index('"payload"')
    pos_run_id  = raw.index('"run_id"')
    pos_stored  = raw.index('"stored_at"')
    assert pos_date < pos_payload < pos_run_id < pos_stored


def test_index_json_exists_after_save(store, tmp_path):
    store.save("run-idx", _payload(), stored_at="2026-04-02T20:00:00+00:00")
    assert (tmp_path / "runs" / "index.json").exists()


def test_index_json_is_valid_list(store, tmp_path):
    store.save("run-v1", _payload(), stored_at="2026-04-02T21:00:00+00:00")
    store.save("run-v2", _payload(), stored_at="2026-04-02T22:00:00+00:00")
    index = json.loads((tmp_path / "runs" / "index.json").read_text())
    assert isinstance(index, list)
    assert len(index) == 2
    assert all("run_id" in e for e in index)
