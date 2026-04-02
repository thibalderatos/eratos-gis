"""
ERATOS — Brique 0: IngestionRunStore

Persistance locale des résultats de plans et runs d'ingestion.
Stockage JSON dans un répertoire local, index stable par date + run_id.

Architecture:
  StoredIngestionRun  — enveloppe d'un run sérialisé avec métadonnées
  IngestionRunStore   — lecture / écriture / liste des runs persistés

Format de stockage:
  <store_dir>/<YYYY-MM-DD>/<run_id>.json

Index:
  <store_dir>/index.json — liste de toutes les entrées, triée date+id décroissant
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


# ════════════════════════════════════════════════════════════════
# TYPES
# ════════════════════════════════════════════════════════════════

@dataclass
class StoredIngestionRun:
    """Enveloppe d'un run persisté avec métadonnées."""
    run_id: str
    stored_at: str          # ISO 8601 UTC
    date_prefix: str        # YYYY-MM-DD — utilisé comme répertoire
    payload: dict[str, Any] # contenu brut du run (to_dict() du IngestionRunResult)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "stored_at": self.stored_at,
            "date_prefix": self.date_prefix,
            "payload": self.payload,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "StoredIngestionRun":
        return cls(
            run_id=d["run_id"],
            stored_at=d["stored_at"],
            date_prefix=d["date_prefix"],
            payload=d["payload"],
        )


@dataclass
class RunIndexEntry:
    """Entrée légère dans l'index."""
    run_id: str
    stored_at: str
    date_prefix: str
    executed_count: int
    skipped_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "stored_at": self.stored_at,
            "date_prefix": self.date_prefix,
            "executed_count": self.executed_count,
            "skipped_count": self.skipped_count,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RunIndexEntry":
        return cls(
            run_id=d["run_id"],
            stored_at=d["stored_at"],
            date_prefix=d["date_prefix"],
            executed_count=d.get("executed_count", 0),
            skipped_count=d.get("skipped_count", 0),
        )


# ════════════════════════════════════════════════════════════════
# STORE
# ════════════════════════════════════════════════════════════════

class IngestionRunStore:
    """
    Persistance locale des runs d'ingestion.

    Structure sur disque :
      store_dir/
        index.json                  ← index global (RunIndexEntry[])
        2026-04-02/
          my-run-id.json            ← StoredIngestionRun complet

    Toutes les opérations sont déterministes et idempotentes :
    sauvegarder deux fois le même run_id écrase silencieusement.
    """

    INDEX_FILE = "index.json"

    def __init__(self, store_dir: str | Path):
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)

    # ── Sauvegarde ───────────────────────────────────────────────

    def save(
        self,
        run_id: str,
        payload: dict[str, Any],
        stored_at: Optional[str] = None,
    ) -> StoredIngestionRun:
        """
        Persiste un run. `payload` est typiquement `IngestionRunResult.to_dict()`.
        `stored_at` peut être injecté (tests) ou généré automatiquement.
        """
        if stored_at is None:
            stored_at = datetime.now(timezone.utc).isoformat()

        date_prefix = stored_at[:10]   # YYYY-MM-DD

        run = StoredIngestionRun(
            run_id=run_id,
            stored_at=stored_at,
            date_prefix=date_prefix,
            payload=payload,
        )

        # Écrire le fichier JSON du run
        day_dir = self.store_dir / date_prefix
        day_dir.mkdir(parents=True, exist_ok=True)
        run_path = day_dir / f"{run_id}.json"
        run_path.write_text(
            json.dumps(run.to_dict(), indent=2, sort_keys=True, ensure_ascii=False),
            encoding="utf-8",
        )

        # Mettre à jour l'index
        self._update_index(run, payload)

        return run

    # ── Lecture par id ───────────────────────────────────────────

    def load(self, run_id: str) -> Optional[StoredIngestionRun]:
        """Relit un run par son run_id. Retourne None si introuvable."""
        # Chercher dans l'index pour trouver le date_prefix
        for entry in self._read_index():
            if entry.run_id == run_id:
                run_path = self.store_dir / entry.date_prefix / f"{run_id}.json"
                if run_path.exists():
                    data = json.loads(run_path.read_text(encoding="utf-8"))
                    return StoredIngestionRun.from_dict(data)
        return None

    # ── Listing ──────────────────────────────────────────────────

    def list_runs(self) -> list[RunIndexEntry]:
        """Liste tous les runs, triés par date+id décroissant (plus récent en premier)."""
        return self._read_index()

    def list_ids(self) -> list[str]:
        """Liste les run_ids uniquement."""
        return [e.run_id for e in self._read_index()]

    # ── Index interne ────────────────────────────────────────────

    def _index_path(self) -> Path:
        return self.store_dir / self.INDEX_FILE

    def _read_index(self) -> list[RunIndexEntry]:
        path = self._index_path()
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return [RunIndexEntry.from_dict(e) for e in data]

    def _update_index(self, run: StoredIngestionRun, payload: dict[str, Any]) -> None:
        entries = {e.run_id: e for e in self._read_index()}
        entries[run.run_id] = RunIndexEntry(
            run_id=run.run_id,
            stored_at=run.stored_at,
            date_prefix=run.date_prefix,
            executed_count=payload.get("executed_count", 0),
            skipped_count=payload.get("skipped_count", 0),
        )
        # Tri déterministe : stored_at décroissant, puis run_id croissant
        sorted_entries = sorted(
            entries.values(),
            key=lambda e: (e.stored_at, e.run_id),
            reverse=True,
        )
        # run_id doit rester croissant à stored_at égal → tri secondaire stable
        sorted_entries.sort(key=lambda e: e.run_id)
        sorted_entries.sort(key=lambda e: e.stored_at, reverse=True)
        self._index_path().write_text(
            json.dumps(
                [e.to_dict() for e in sorted_entries],
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
