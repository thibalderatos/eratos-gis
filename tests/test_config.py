from __future__ import annotations

from pathlib import Path

from eratos.config import (
    EratosConfig,
    StorageConfig,
    _resolve_existing_default_path,
    get_default_event_log_dir,
    get_default_dataset_store_dir,
    get_default_ingestion_store_dir,
    get_default_sources_workbook,
    get_default_territorial_object_store_dir,
    resolve_storage_root,
    resolve_storage_subpath,
)


def test_storage_config_defaults_to_dev_with_standard_subpaths():
    config = StorageConfig.from_env({})
    assert config.environment == "dev"
    assert config.root_dir == Path.cwd() / ".eratos_storage"
    assert config.ingestion_store_dir == config.root_dir / "brick0" / "ingestion_runs"
    assert config.territorial_object_store_dir == config.root_dir / "brick10" / "objects"
    assert config.dataset_store_dir == config.root_dir / "brick13" / "datasets"
    assert config.event_log_dir == config.root_dir / "observability" / "events"


def test_storage_config_prod_defaults_are_deterministic():
    config = StorageConfig.from_env({"ERATOS_ENV": "prod"})
    assert config.environment == "prod"
    assert config.root_dir == Path("/var/lib/eratos")
    assert config.ingestion_store_dir == Path("/var/lib/eratos/brick0/ingestion_runs")
    assert config.territorial_object_store_dir == Path("/var/lib/eratos/brick10/objects")
    assert config.dataset_store_dir == Path("/var/lib/eratos/brick13/datasets")
    assert config.event_log_dir == Path("/var/lib/eratos/observability/events")


def test_root_priority_shared_root_over_env_specific_root():
    config = StorageConfig.from_env(
        {
            "ERATOS_ENV": "prod",
            "ERATOS_STORAGE_ROOT": "/tmp/shared-root",
            "ERATOS_STORAGE_ROOT_PROD": "/tmp/prod-root-ignored",
        }
    )
    assert config.root_dir == Path("/tmp/shared-root")


def test_env_specific_root_is_used_when_shared_root_is_missing():
    dev_config = StorageConfig.from_env({"ERATOS_ENV": "dev", "ERATOS_STORAGE_ROOT_DEV": "/tmp/dev-root"})
    prod_config = StorageConfig.from_env({"ERATOS_ENV": "prod", "ERATOS_STORAGE_ROOT_PROD": "/tmp/prod-root"})
    assert dev_config.root_dir == Path("/tmp/dev-root")
    assert prod_config.root_dir == Path("/tmp/prod-root")


def test_explicit_store_dirs_override_standardized_subpaths():
    config = StorageConfig.from_env(
        {
            "ERATOS_STORAGE_ROOT": "/tmp/eratos",
            "ERATOS_INGESTION_STORE_DIR": "/tmp/custom-runs",
            "ERATOS_OBJECT_STORE_DIR": "/tmp/custom-objects",
            "ERATOS_DATASET_STORE_DIR": "/tmp/custom-datasets",
            "ERATOS_EVENT_LOG_DIR": "/tmp/custom-events",
        }
    )
    assert config.ingestion_store_dir == Path("/tmp/custom-runs")
    assert config.territorial_object_store_dir == Path("/tmp/custom-objects")
    assert config.dataset_store_dir == Path("/tmp/custom-datasets")
    assert config.event_log_dir == Path("/tmp/custom-events")


def test_eratos_config_contains_storage_and_sources_workbook():
    config = EratosConfig.from_env(
        {
            "ERATOS_ENV": "dev",
            "ERATOS_STORAGE_ROOT": "/tmp/storage",
            "ERATOS_SOURCES_WORKBOOK": "/tmp/sources.xlsx",
        }
    )
    assert config.storage.root_dir == Path("/tmp/storage")
    assert config.sources_workbook == Path("/tmp/sources.xlsx")


def test_existing_default_path_prefers_first_existing_candidate(tmp_path):
    first = tmp_path / "missing.xlsx"
    second = tmp_path / "present.xlsx"
    second.write_text("ok", encoding="utf-8")
    assert _resolve_existing_default_path(first, second) == second


def test_existing_default_path_falls_back_to_first_when_none_exist(tmp_path):
    first = tmp_path / "first.xlsx"
    second = tmp_path / "second.xlsx"
    assert _resolve_existing_default_path(first, second) == first


def test_path_helpers_follow_deterministic_environment_rules():
    root = resolve_storage_root(environment="prod", env={"ERATOS_STORAGE_ROOT_PROD": "/srv/eratos"})
    subpath = resolve_storage_subpath("brick13", "datasets", environment="prod", env={"ERATOS_STORAGE_ROOT_PROD": "/srv/eratos"})
    assert root == Path("/srv/eratos")
    assert subpath == Path("/srv/eratos/brick13/datasets")


def test_legacy_helpers_remain_backwards_compatible_with_env_overrides(monkeypatch):
    monkeypatch.setenv("ERATOS_SOURCES_WORKBOOK", "/tmp/legacy_sources.xlsx")
    monkeypatch.setenv("ERATOS_INGESTION_STORE_DIR", "/tmp/legacy_runs")
    monkeypatch.setenv("ERATOS_OBJECT_STORE_DIR", "/tmp/legacy_objects")
    monkeypatch.setenv("ERATOS_DATASET_STORE_DIR", "/tmp/legacy_datasets")
    monkeypatch.setenv("ERATOS_EVENT_LOG_DIR", "/tmp/legacy_events")

    assert get_default_sources_workbook() == "/tmp/legacy_sources.xlsx"
    assert get_default_ingestion_store_dir() == "/tmp/legacy_runs"
    assert get_default_territorial_object_store_dir() == "/tmp/legacy_objects"
    assert get_default_dataset_store_dir() == "/tmp/legacy_datasets"
    assert get_default_event_log_dir() == "/tmp/legacy_events"
