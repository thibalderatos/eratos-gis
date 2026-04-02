"""Eratos Brique 13 — Canonical Dataset Materialization Engine."""

from .materialization import (
    MANIFEST_SCHEMA_VERSION,
    CanonicalDataset,
    DatasetManifest,
    DatasetMaterializationEngine,
    DatasetVersion,
    StorageFormat,
    canonical_dataset_payload,
    compute_logical_checksum,
    dumps_deterministic,
)

__all__ = [
    "MANIFEST_SCHEMA_VERSION",
    "CanonicalDataset",
    "DatasetManifest",
    "DatasetMaterializationEngine",
    "DatasetVersion",
    "StorageFormat",
    "canonical_dataset_payload",
    "compute_logical_checksum",
    "dumps_deterministic",
]
