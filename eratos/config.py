from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

ERATOS_ENV_VAR = "ERATOS_ENV"
ERATOS_STORAGE_ROOT_VAR = "ERATOS_STORAGE_ROOT"
ERATOS_STORAGE_ROOT_DEV_VAR = "ERATOS_STORAGE_ROOT_DEV"
ERATOS_STORAGE_ROOT_PROD_VAR = "ERATOS_STORAGE_ROOT_PROD"
ERATOS_SOURCES_WORKBOOK_VAR = "ERATOS_SOURCES_WORKBOOK"

ERATOS_ENV_DEV = "dev"
ERATOS_ENV_PROD = "prod"

_DEFAULT_DEV_STORAGE_ROOT = Path.cwd() / ".eratos_storage"
_DEFAULT_PROD_STORAGE_ROOT = Path("/var/lib/eratos")
_DEFAULT_SOURCES_WORKBOOK = Path.cwd() / "sources_geodata_suisse-2.xlsx"
_FALLBACK_SOURCES_WORKBOOK = Path.home() / "Downloads" / "sources_geodata_suisse-2.xlsx"


def _normalize_environment(value: str | None) -> str:
    env = (value or ERATOS_ENV_DEV).strip().lower()
    return ERATOS_ENV_PROD if env == ERATOS_ENV_PROD else ERATOS_ENV_DEV


def _resolve_path_from_env(env: Mapping[str, str], key: str, fallback: Path) -> Path:
    raw_value = env.get(key)
    if raw_value is None:
        return fallback
    value = raw_value.strip()
    if not value:
        return fallback
    return Path(value).expanduser()


def _resolve_existing_default_path(*candidates: Path) -> Path:
    for candidate in candidates:
        expanded = candidate.expanduser()
        if expanded.exists():
            return expanded
    return candidates[0].expanduser()


def resolve_storage_root(environment: str | None = None, env: Mapping[str, str] | None = None) -> Path:
    values = os.environ if env is None else env
    normalized_env = _normalize_environment(environment or values.get(ERATOS_ENV_VAR))

    shared_root = values.get(ERATOS_STORAGE_ROOT_VAR)
    if shared_root and shared_root.strip():
        return Path(shared_root.strip()).expanduser()

    if normalized_env == ERATOS_ENV_PROD:
        return _resolve_path_from_env(values, ERATOS_STORAGE_ROOT_PROD_VAR, _DEFAULT_PROD_STORAGE_ROOT)
    return _resolve_path_from_env(values, ERATOS_STORAGE_ROOT_DEV_VAR, _DEFAULT_DEV_STORAGE_ROOT)


def resolve_storage_subpath(*parts: str, environment: str | None = None, env: Mapping[str, str] | None = None) -> Path:
    return resolve_storage_root(environment=environment, env=env).joinpath(*parts)


@dataclass(frozen=True)
class StorageConfig:
    environment: str
    root_dir: Path
    ingestion_store_dir: Path
    territorial_object_store_dir: Path
    dataset_store_dir: Path
    event_log_dir: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "StorageConfig":
        values = os.environ if env is None else env
        environment = _normalize_environment(values.get(ERATOS_ENV_VAR))
        root_dir = resolve_storage_root(environment=environment, env=values)

        ingestion_store_dir = _resolve_path_from_env(
            values, "ERATOS_INGESTION_STORE_DIR", root_dir / "brick0" / "ingestion_runs"
        )
        territorial_object_store_dir = _resolve_path_from_env(
            values, "ERATOS_OBJECT_STORE_DIR", root_dir / "brick10" / "objects"
        )
        dataset_store_dir = _resolve_path_from_env(
            values, "ERATOS_DATASET_STORE_DIR", root_dir / "brick13" / "datasets"
        )
        event_log_dir = _resolve_path_from_env(
            values, "ERATOS_EVENT_LOG_DIR", root_dir / "observability" / "events"
        )
        return cls(
            environment=environment,
            root_dir=root_dir,
            ingestion_store_dir=ingestion_store_dir,
            territorial_object_store_dir=territorial_object_store_dir,
            dataset_store_dir=dataset_store_dir,
            event_log_dir=event_log_dir,
        )


@dataclass(frozen=True)
class EratosConfig:
    storage: StorageConfig
    sources_workbook: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "EratosConfig":
        values = os.environ if env is None else env
        storage = StorageConfig.from_env(values)
        default_sources_workbook = _resolve_existing_default_path(
            _DEFAULT_SOURCES_WORKBOOK,
            _FALLBACK_SOURCES_WORKBOOK,
        )
        sources_workbook = _resolve_path_from_env(values, ERATOS_SOURCES_WORKBOOK_VAR, default_sources_workbook)
        return cls(storage=storage, sources_workbook=sources_workbook)


def get_default_sources_workbook() -> str:
    return str(EratosConfig.from_env().sources_workbook)


def get_default_ingestion_store_dir() -> str:
    return str(StorageConfig.from_env().ingestion_store_dir)


def get_default_territorial_object_store_dir() -> str:
    return str(StorageConfig.from_env().territorial_object_store_dir)


def get_default_dataset_store_dir() -> str:
    return str(StorageConfig.from_env().dataset_store_dir)


def get_default_event_log_dir() -> str:
    return str(StorageConfig.from_env().event_log_dir)


def get_default_telemetry_log_path() -> str:
    return str(resolve_storage_subpath("telemetry", "events.jsonl"))
