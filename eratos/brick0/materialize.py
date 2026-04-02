"""
ERATOS — Brique 0: DatasetMaterializer

Transforme des résultats de jobs d'ingestion en datasets locaux canonisés.

Architecture:
  MaterializedDataset       — snapshot complet d'un dataset source
  DatasetManifestEntry      — entrée légère dans l'index / manifest
  MaterializationManifest   — manifest d'une session de matérialisation
  DatasetMaterializer       — écriture / lecture / liste des datasets

Format de stockage:
  <materialize_dir>/<territory>/<dataset_type>/<dataset_id>.json
  <materialize_dir>/manifests/<run_id>.json
  <materialize_dir>/dataset_index.json

IDs déterministes:
  dataset_id = SHA1(job_id | territory | dataset_type)[:16]
  manifest_id = run_id (passé par l'appelant)
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


# ════════════════════════════════════════════════════════════════
# TYPES
# ════════════════════════════════════════════════════════════════

@dataclass
class MaterializedDataset:
    """Snapshot complet d'un dataset source persisté localement."""
    dataset_id: str
    territory: str
    dataset_type: str
    source_job_id: str
    materialized_at: str          # ISO 8601 UTC
    content: dict[str, Any]       # payload brut du job

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "territory": self.territory,
            "dataset_type": self.dataset_type,
            "source_job_id": self.source_job_id,
            "materialized_at": self.materialized_at,
            "content": self.content,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MaterializedDataset:
        return cls(
            dataset_id=d["dataset_id"],
            territory=d["territory"],
            dataset_type=d["dataset_type"],
            source_job_id=d["source_job_id"],
            materialized_at=d["materialized_at"],
            content=d["content"],
        )


@dataclass
class DatasetManifestEntry:
    """Entrée légère dans l'index global et dans les manifests."""
    dataset_id: str
    territory: str
    dataset_type: str
    source_job_id: str
    materialized_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "territory": self.territory,
            "dataset_type": self.dataset_type,
            "source_job_id": self.source_job_id,
            "materialized_at": self.materialized_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> DatasetManifestEntry:
        return cls(
            dataset_id=d["dataset_id"],
            territory=d["territory"],
            dataset_type=d["dataset_type"],
            source_job_id=d["source_job_id"],
            materialized_at=d["materialized_at"],
        )


@dataclass
class MaterializationManifest:
    """Manifest d'une session de matérialisation (1 run_id → N datasets)."""
    manifest_id: str
    run_id: str
    created_at: str
    entries: list[DatasetManifestEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest_id": self.manifest_id,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "entry_count": len(self.entries),
            "entries": [e.to_dict() for e in self.entries],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MaterializationManifest:
        return cls(
            manifest_id=d["manifest_id"],
            run_id=d["run_id"],
            created_at=d["created_at"],
            entries=[DatasetManifestEntry.from_dict(e) for e in d.get("entries", [])],
        )


# ════════════════════════════════════════════════════════════════
# MATERIALIZER
# ════════════════════════════════════════════════════════════════

class DatasetMaterializer:
    """
    Écrit, lit et liste des datasets matérialisés localement.

    Structure sur disque:
      <materialize_dir>/
        dataset_index.json            ← index global de toutes les entrées
        manifests/
          <run_id>.json               ← MaterializationManifest
        <territory>/
          <dataset_type>/
            <dataset_id>.json         ← MaterializedDataset complet
    """

    _DATASET_INDEX = "dataset_index.json"
    _MANIFESTS_DIR = "manifests"

    def __init__(self, materialize_dir: str | Path) -> None:
        self.materialize_dir = Path(materialize_dir)
        self.materialize_dir.mkdir(parents=True, exist_ok=True)
        (self.materialize_dir / self._MANIFESTS_DIR).mkdir(exist_ok=True)

    # ── API publique ─────────────────────────────────────────────

    def materialize(
        self,
        jobs: list[dict[str, Any]],
        run_id: str,
        territory: str = "",
        dataset_type: str = "",
        materialized_at: Optional[str] = None,
    ) -> MaterializationManifest:
        """
        Matérialise une liste de jobs en datasets locaux.

        Paramètres:
          jobs           — liste de dicts (ex: job.to_dict())
          run_id         — identifiant du run source (stable si réutilisé)
          territory      — ex. "GE", "VD", "" pour global
          dataset_type   — ex. "wfs", "arcgis", "legal"
          materialized_at — timestamp ISO 8601 ; auto si None

        Retourne le manifest de cette session.
        """
        if materialized_at is None:
            materialized_at = datetime.now(timezone.utc).isoformat()

        entries: list[DatasetManifestEntry] = []

        for job in jobs:
            job_id = job.get("job_id", "unknown")
            dataset_id = self._make_dataset_id(job_id, territory, dataset_type)

            dataset = MaterializedDataset(
                dataset_id=dataset_id,
                territory=territory,
                dataset_type=dataset_type,
                source_job_id=job_id,
                materialized_at=materialized_at,
                content=job,
            )

            path = self._dataset_path(dataset_id, territory, dataset_type)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(dataset.to_dict(), indent=2, sort_keys=True, ensure_ascii=False),
                encoding="utf-8",
            )

            entries.append(DatasetManifestEntry(
                dataset_id=dataset_id,
                territory=territory,
                dataset_type=dataset_type,
                source_job_id=job_id,
                materialized_at=materialized_at,
            ))

        manifest = MaterializationManifest(
            manifest_id=run_id,
            run_id=run_id,
            created_at=materialized_at,
            entries=entries,
        )

        manifest_path = self.materialize_dir / self._MANIFESTS_DIR / f"{run_id}.json"
        manifest_path.write_text(
            json.dumps(manifest.to_dict(), indent=2, sort_keys=True, ensure_ascii=False),
            encoding="utf-8",
        )

        self._update_index(entries)
        return manifest

    def load_dataset(
        self,
        dataset_id: str,
        territory: str = "",
        dataset_type: str = "",
    ) -> Optional[MaterializedDataset]:
        """Relit un dataset depuis le disque. Retourne None si absent."""
        path = self._dataset_path(dataset_id, territory, dataset_type)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return MaterializedDataset.from_dict(data)

    def load_manifest(self, run_id: str) -> Optional[MaterializationManifest]:
        """Relit un manifest depuis le disque. Retourne None si absent."""
        path = self.materialize_dir / self._MANIFESTS_DIR / f"{run_id}.json"
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return MaterializationManifest.from_dict(data)

    def list_datasets(
        self,
        territory: str = "",
        dataset_type: str = "",
    ) -> list[DatasetManifestEntry]:
        """
        Liste les datasets matérialisés, optionnellement filtrés.
        Ordre : materialized_at décroissant, dataset_id croissant en tiebreak.
        """
        entries = self._read_index()
        if territory:
            entries = [e for e in entries if e.territory == territory]
        if dataset_type:
            entries = [e for e in entries if e.dataset_type == dataset_type]
        return entries

    # ── Chemins déterministes ────────────────────────────────────

    def _dataset_path(
        self, dataset_id: str, territory: str, dataset_type: str
    ) -> Path:
        t = territory or "_global"
        dt = dataset_type or "_unknown"
        return self.materialize_dir / t / dt / f"{dataset_id}.json"

    @staticmethod
    def _make_dataset_id(job_id: str, territory: str, dataset_type: str) -> str:
        """ID stable : SHA1(job_id|territory|dataset_type)[:16]."""
        key = f"{job_id}|{territory}|{dataset_type}"
        return hashlib.sha1(key.encode()).hexdigest()[:16]

    # ── Index global ─────────────────────────────────────────────

    def _index_path(self) -> Path:
        return self.materialize_dir / self._DATASET_INDEX

    def _read_index(self) -> list[DatasetManifestEntry]:
        path = self._index_path()
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return [DatasetManifestEntry.from_dict(e) for e in data]

    def _update_index(self, new_entries: list[DatasetManifestEntry]) -> None:
        """Merge les nouvelles entrées dans l'index global (idempotent par dataset_id)."""
        by_id = {e.dataset_id: e for e in self._read_index()}
        for entry in new_entries:
            by_id[entry.dataset_id] = entry

        # Tri stable : materialized_at décroissant, dataset_id croissant en tiebreak
        sorted_entries = sorted(by_id.values(), key=lambda e: e.dataset_id)
        sorted_entries.sort(key=lambda e: e.materialized_at, reverse=True)

        self._index_path().write_text(
            json.dumps(
                [e.to_dict() for e in sorted_entries],
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
