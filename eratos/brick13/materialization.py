"""Canonical dataset materialization — versioned JSON/JSONL on disk, deterministic checksums."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Mapping

MANIFEST_SCHEMA_VERSION = 1

StorageFormat = Literal["jsonl", "json"]


def _slug_segment(s: str) -> str:
    if not s:
        return "_"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)


def _deep_sort_dict(d: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in sorted(d.keys()):
        v = d[k]
        if isinstance(v, dict):
            out[str(k)] = _deep_sort_dict(v)
        elif isinstance(v, list):
            out[str(k)] = [_canonicalize_json(x) for x in v]
        else:
            out[str(k)] = v
    return out


def _canonicalize_json(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, dict):
        return _deep_sort_dict(obj)
    if isinstance(obj, list):
        return [_canonicalize_json(x) for x in obj]
    raise TypeError(f"JSON-incompatible type for canonical dataset: {type(obj)!r}")


def dumps_deterministic(data: Any) -> str:
    """Stable JSON: sorted keys at every object level, compact separators."""
    canonical = _canonicalize_json(data)
    return json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sorted_canonical_records(records: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    canon = [_deep_sort_dict(dict(r)) for r in records]
    canon.sort(key=lambda r: dumps_deterministic(r))
    return canon


def compute_logical_checksum(records: list[Mapping[str, Any]], storage_format: StorageFormat) -> str:
    """
    Deterministic logical checksum of record *content* (order-independent).
    JSONL: SHA-256 of UTF-8 newline-joined canonical lines, sorted by line.
    JSON: SHA-256 of UTF-8 deterministic array JSON of sorted canonical records.
    """
    canon = _sorted_canonical_records(records)
    if storage_format == "jsonl":
        body = "\n".join(dumps_deterministic(r) for r in canon)
    else:
        body = dumps_deterministic(canon)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def canonical_dataset_payload(records: list[Mapping[str, Any]], storage_format: StorageFormat) -> str:
    """Exact on-disk body for the data file (must match checksum input)."""
    canon = _sorted_canonical_records(records)
    if storage_format == "jsonl":
        return "\n".join(dumps_deterministic(r) for r in canon)
    return dumps_deterministic(canon)


@dataclass
class CanonicalDataset:
    """In-memory canonical view of a partitioned dataset."""

    dataset_id: str
    territory: str
    record_type: str
    records: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.records = [dict(r) for r in self.records]
        self.metadata = dict(self.metadata)


@dataclass(frozen=True)
class DatasetManifest:
    """Versioned on-disk manifest for one materialized slice (dataset × territory × type × version)."""

    dataset_id: str
    territory: str
    record_type: str
    dataset_version: str
    storage_format: StorageFormat
    logical_checksum: str
    row_count: int
    data_filename: str
    created_at: str
    manifest_schema_version: int = MANIFEST_SCHEMA_VERSION
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        base = {
            "created_at": self.created_at,
            "data_filename": self.data_filename,
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "logical_checksum": self.logical_checksum,
            "manifest_schema_version": self.manifest_schema_version,
            "record_type": self.record_type,
            "row_count": self.row_count,
            "storage_format": self.storage_format,
            "territory": self.territory,
        }
        if self.extra:
            base["extra"] = _deep_sort_dict(self.extra)
        return _deep_sort_dict(base)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> DatasetManifest:
        extra_raw = d.get("extra")
        extra = dict(extra_raw) if isinstance(extra_raw, dict) else {}
        fmt = str(d.get("storage_format", "jsonl"))
        if fmt not in ("jsonl", "json"):
            fmt = "jsonl"
        return cls(
            manifest_schema_version=int(d.get("manifest_schema_version", MANIFEST_SCHEMA_VERSION)),
            dataset_id=str(d["dataset_id"]),
            territory=str(d["territory"]),
            record_type=str(d["record_type"]),
            dataset_version=str(d["dataset_version"]),
            storage_format=fmt,  # type: ignore[arg-type]
            logical_checksum=str(d["logical_checksum"]),
            row_count=int(d["row_count"]),
            data_filename=str(d.get("data_filename", "data.jsonl" if fmt == "jsonl" else "data.json")),
            created_at=str(d.get("created_at", "")),
            extra=extra,
        )


@dataclass(frozen=True)
class DatasetVersion:
    """Resolved materialized version: manifest + paths."""

    version_id: str
    manifest: DatasetManifest
    partition_dir: Path
    manifest_path: Path
    data_path: Path


class DatasetMaterializationEngine:
    """
    Persists canonical datasets under:
      <root>/<dataset_slug>/<territory_slug>/<record_type_slug>/vNNNNNN/manifest.json
      <root>/.../vNNNNNN/data.jsonl | data.json
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)

    @property
    def root(self) -> Path:
        return self._root

    def partition_path(self, dataset_id: str, territory: str, record_type: str) -> Path:
        return self._root / _slug_segment(dataset_id) / _slug_segment(territory) / _slug_segment(record_type)

    def _next_version_id(self, partition: Path) -> str:
        if not partition.is_dir():
            return f"{1:06d}"
        best = 0
        for p in partition.iterdir():
            if not p.is_dir():
                continue
            m = re.fullmatch(r"v(\d{6})", p.name)
            if m:
                best = max(best, int(m.group(1)))
        return f"{best + 1:06d}"

    def _version_dir(self, dataset_id: str, territory: str, record_type: str, version_id: str) -> Path:
        return self.partition_path(dataset_id, territory, record_type) / f"v{version_id}"

    def list_versions(self, dataset_id: str, territory: str, record_type: str) -> list[str]:
        """Return sorted version ids (e.g. '000001') for the partition."""
        partition = self.partition_path(dataset_id, territory, record_type)
        if not partition.is_dir():
            return []
        out: list[int] = []
        for p in partition.iterdir():
            if not p.is_dir():
                continue
            m = re.fullmatch(r"v(\d{6})", p.name)
            if m:
                out.append(int(m.group(1)))
        return [f"{n:06d}" for n in sorted(out)]

    def materialize(
        self,
        dataset: CanonicalDataset,
        *,
        storage_format: StorageFormat = "jsonl",
        created_at: str | None = None,
        manifest_extra: Mapping[str, Any] | None = None,
    ) -> DatasetVersion:
        """Write data + versioned manifest; returns the new DatasetVersion."""
        if not isinstance(dataset, CanonicalDataset):
            raise TypeError("materialize() expects a CanonicalDataset")
        partition = self.partition_path(dataset.dataset_id, dataset.territory, dataset.record_type)
        version_id = self._next_version_id(partition)
        vdir = partition / f"v{version_id}"
        vdir.mkdir(parents=True, exist_ok=False)

        data_filename = "data.jsonl" if storage_format == "jsonl" else "data.json"
        payload = canonical_dataset_payload(dataset.records, storage_format)
        checksum = compute_logical_checksum(dataset.records, storage_format)
        if hashlib.sha256(payload.encode("utf-8")).hexdigest() != checksum:
            raise RuntimeError("internal: checksum mismatch vs payload")

        data_path = vdir / data_filename
        data_path.write_text(payload, encoding="utf-8")

        ts = created_at if created_at is not None else datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        extra = dict(manifest_extra or {})
        manifest = DatasetManifest(
            dataset_id=dataset.dataset_id,
            territory=dataset.territory,
            record_type=dataset.record_type,
            dataset_version=version_id,
            storage_format=storage_format,
            logical_checksum=checksum,
            row_count=len(dataset.records),
            data_filename=data_filename,
            created_at=ts,
            extra=extra,
        )
        manifest_path = vdir / "manifest.json"
        manifest_path.write_text(dumps_deterministic(manifest.to_dict()) + "\n", encoding="utf-8")

        return DatasetVersion(
            version_id=version_id,
            manifest=manifest,
            partition_dir=partition,
            manifest_path=manifest_path,
            data_path=data_path,
        )

    def load_manifest(
        self,
        dataset_id: str,
        territory: str,
        record_type: str,
        version_id: str,
    ) -> DatasetManifest:
        mpath = self._version_dir(dataset_id, territory, record_type, version_id) / "manifest.json"
        if not mpath.is_file():
            raise FileNotFoundError(str(mpath))
        raw = json.loads(mpath.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("manifest must be a JSON object")
        return DatasetManifest.from_dict(raw)

    def reload(
        self,
        dataset_id: str,
        territory: str,
        record_type: str,
        *,
        version_id: str | None = None,
    ) -> CanonicalDataset:
        """
        Load records from disk. If version_id is None, loads the latest version in the partition.
        Verifies logical checksum against file content.
        """
        versions = self.list_versions(dataset_id, territory, record_type)
        if not versions:
            raise FileNotFoundError(f"no versions for {dataset_id!r} / {territory!r} / {record_type!r}")
        vid = version_id if version_id is not None else versions[-1]
        if vid not in versions:
            raise FileNotFoundError(f"unknown version {vid!r}; known: {versions!r}")

        manifest = self.load_manifest(dataset_id, territory, record_type, vid)
        vdir = self._version_dir(dataset_id, territory, record_type, vid)
        data_path = vdir / manifest.data_filename
        if not data_path.is_file():
            raise FileNotFoundError(str(data_path))

        text = data_path.read_text(encoding="utf-8")
        observed = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if observed != manifest.logical_checksum:
            raise ValueError(
                f"checksum mismatch for {data_path}: manifest={manifest.logical_checksum!r} file={observed!r}"
            )

        if manifest.storage_format == "jsonl":
            lines = text.split("\n") if text else []
            records = [json.loads(line) for line in lines if line.strip()]
        else:
            loaded = json.loads(text)
            if not isinstance(loaded, list):
                raise ValueError("JSON dataset must be a top-level array")
            records = [dict(x) if isinstance(x, dict) else x for x in loaded]  # type: ignore[list-item]

        if not all(isinstance(r, dict) for r in records):
            raise ValueError("dataset records must be JSON objects")

        return CanonicalDataset(
            dataset_id=dataset_id,
            territory=territory,
            record_type=record_type,
            records=[dict(r) for r in records],
            metadata={"loaded_version": vid, "loaded_checksum": manifest.logical_checksum},
        )
