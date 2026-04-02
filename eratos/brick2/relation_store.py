"""
ERATOS — Brique 2: OntologyRelationStore

Persistance fichier des OntologyRelation validées entre sessions.
Constitue la mémoire à long terme du moteur d'ontologie.

Architecture:
  StoredRelation          — enveloppe sérialisable d'une OntologyRelation
  OntologyRelationStore   — lecture / écriture / dédup des relations

Format de stockage:
  <store_path>/relations.json
  → liste JSON triée par recorded_at décroissant
  → déduplication par clé composite source_id|target_id|relation_type

Feedback loop:
  EratosOntologyEngine charge ce store au boot → les relations validées
  en session N sont actives en session N+1 sans ré-induction.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


# ════════════════════════════════════════════════════════════════
# STORED RELATION
# ════════════════════════════════════════════════════════════════

@dataclass
class StoredRelation:
    """Enveloppe sérialisable d'une OntologyRelation persistée sur disque."""
    source_id: str
    target_id: str
    relation_type: str       # valeur de RelationType enum (ex. "equivalent_to")
    confidence: float
    evidence: list[str]
    canton_scope: str
    recorded_at: str         # ISO 8601 UTC
    session_id: str = ""     # identifiant de session pour audit

    @property
    def key(self) -> str:
        """Clé de déduplication : source|target|type."""
        return f"{self.source_id}|{self.target_id}|{self.relation_type}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "canton_scope": self.canton_scope,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "recorded_at": self.recorded_at,
            "relation_type": self.relation_type,
            "session_id": self.session_id,
            "source_id": self.source_id,
            "target_id": self.target_id,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> StoredRelation:
        return cls(
            source_id=d["source_id"],
            target_id=d["target_id"],
            relation_type=d["relation_type"],
            confidence=d["confidence"],
            evidence=d.get("evidence", []),
            canton_scope=d.get("canton_scope", "*"),
            recorded_at=d["recorded_at"],
            session_id=d.get("session_id", ""),
        )

    def to_ontology_relation(self):
        """Reconstitue un OntologyRelation depuis ce StoredRelation."""
        from .ontology import OntologyRelation, RelationType
        return OntologyRelation(
            source_id=self.source_id,
            target_id=self.target_id,
            relation_type=RelationType(self.relation_type),
            confidence=self.confidence,
            evidence=self.evidence,
            canton_scope=self.canton_scope,
        )

    @classmethod
    def from_ontology_relation(
        cls,
        rel,
        session_id: str = "",
        recorded_at: Optional[str] = None,
    ) -> StoredRelation:
        """Construit un StoredRelation depuis un OntologyRelation."""
        return cls(
            source_id=rel.source_id,
            target_id=rel.target_id,
            relation_type=rel.relation_type.value,
            confidence=rel.confidence,
            evidence=list(rel.evidence),
            canton_scope=rel.canton_scope,
            recorded_at=recorded_at or datetime.now(timezone.utc).isoformat(),
            session_id=session_id,
        )


# ════════════════════════════════════════════════════════════════
# STORE
# ════════════════════════════════════════════════════════════════

class OntologyRelationStore:
    """
    Persistance fichier des OntologyRelation validées.

    Déduplication par clé source_id|target_id|relation_type :
    une nouvelle écriture de la même clé écrase l'ancienne (last-write wins).

    Tri du fichier : recorded_at décroissant, clé croissante en tiebreak.
    """

    FILENAME = "relations.json"

    def __init__(self, store_path: str | Path) -> None:
        self.store_path = Path(store_path)
        self.store_path.mkdir(parents=True, exist_ok=True)

    @property
    def _file(self) -> Path:
        return self.store_path / self.FILENAME

    # ── API publique ─────────────────────────────────────────────

    def save(
        self,
        relation,
        session_id: str = "",
        recorded_at: Optional[str] = None,
    ) -> StoredRelation:
        """Persiste une OntologyRelation. Idempotent par clé."""
        stored = StoredRelation.from_ontology_relation(relation, session_id, recorded_at)
        self._upsert([stored])
        return stored

    def save_many(
        self,
        relations: list,
        session_id: str = "",
        recorded_at: Optional[str] = None,
    ) -> list[StoredRelation]:
        """Persiste une liste de OntologyRelation en une seule écriture disque."""
        ts = recorded_at or datetime.now(timezone.utc).isoformat()
        stored = [
            StoredRelation.from_ontology_relation(r, session_id, ts)
            for r in relations
        ]
        self._upsert(stored)
        return stored

    def load_all(self) -> list[StoredRelation]:
        """Lit toutes les relations persistées."""
        return self._read()

    def load_as_relations(self) -> list:
        """Lit les relations et les reconstitue en OntologyRelation."""
        return [s.to_ontology_relation() for s in self._read()]

    def count(self) -> int:
        """Nombre de relations uniques dans le store."""
        return len(self._read())

    # ── Interne ─────────────────────────────────────────────────

    def _read(self) -> list[StoredRelation]:
        if not self._file.exists():
            return []
        data = json.loads(self._file.read_text(encoding="utf-8"))
        return [StoredRelation.from_dict(d) for d in data]

    def _upsert(self, new_entries: list[StoredRelation]) -> None:
        """Merge + tri stable + écriture atomique."""
        by_key = {s.key: s for s in self._read()}
        for entry in new_entries:
            by_key[entry.key] = entry

        # Tri stable : tiebreak par clé d'abord, puis recorded_at desc
        sorted_entries = sorted(by_key.values(), key=lambda s: s.key)
        sorted_entries.sort(key=lambda s: s.recorded_at, reverse=True)

        self._file.write_text(
            json.dumps(
                [s.to_dict() for s in sorted_entries],
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
