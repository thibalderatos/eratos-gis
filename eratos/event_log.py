from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


def _stable_dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


@dataclass(frozen=True)
class EventRecord:
    event_id: str
    event_type: str
    status: str
    timestamp: str
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "status": self.status,
            "timestamp": self.timestamp,
            "details": dict(sorted(self.details.items())),
        }


class EventLogStore:
    def __init__(self, store_dir: str | Path):
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.store_dir / "events.jsonl"

    def append(
        self,
        *,
        event_type: str,
        status: str,
        details: dict[str, Any] | None = None,
        timestamp: str | None = None,
        event_id: str | None = None,
    ) -> EventRecord:
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        resolved_event_id = event_id or f"{ts}:{event_type}:{status}"
        record = EventRecord(
            event_id=resolved_event_id,
            event_type=event_type,
            status=status,
            timestamp=ts,
            details=details or {},
        )
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(_stable_dumps(record.to_dict()))
            handle.write("\n")
        return record

    def recent(self, limit: int = 20) -> list[EventRecord]:
        if not self.log_path.exists():
            return []
        rows: list[EventRecord] = []
        with self.log_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                rows.append(
                    EventRecord(
                        event_id=payload["event_id"],
                        event_type=payload["event_type"],
                        status=payload["status"],
                        timestamp=payload["timestamp"],
                        details=payload.get("details", {}),
                    )
                )
        rows.sort(key=lambda item: (item.timestamp, item.event_id), reverse=True)
        return rows[:limit]
