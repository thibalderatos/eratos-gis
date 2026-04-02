from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from uuid import uuid4


@dataclass
class TelemetryEvent:
    event_id: str
    timestamp: str
    category: str
    action: str
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "category": self.category,
            "action": self.action,
            "payload": self.payload,
        }


class TelemetryStore:
    def __init__(self, log_path: str):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, category: str, action: str, payload: dict[str, Any]) -> TelemetryEvent:
        event = TelemetryEvent(
            event_id=f"evt_{uuid4().hex[:12]}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            category=category,
            action=action,
            payload=payload,
        )
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event.to_dict(), ensure_ascii=True) + "\n")
        return event

    def recent(self, limit: int = 50, category: str | None = None) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        if not self.log_path.exists():
            return []

        rows = self.log_path.read_text(encoding="utf-8").splitlines()
        events: list[dict[str, Any]] = []
        for line in reversed(rows):
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if category and parsed.get("category") != category:
                continue
            events.append(parsed)
            if len(events) >= limit:
                break
        return events

    def health_summary(self) -> dict[str, Any]:
        if not self.log_path.exists():
            return {
                "log_path": str(self.log_path),
                "events_total": 0,
                "categories": {},
                "last_event_at": None,
            }

        rows = self.log_path.read_text(encoding="utf-8").splitlines()
        events_total = 0
        categories: dict[str, int] = {}
        last_event_at: str | None = None

        for line in rows:
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            events_total += 1
            category = str(parsed.get("category", "unknown"))
            categories[category] = categories.get(category, 0) + 1
            timestamp = parsed.get("timestamp")
            if isinstance(timestamp, str):
                last_event_at = timestamp

        return {
            "log_path": str(self.log_path),
            "events_total": events_total,
            "categories": dict(sorted(categories.items())),
            "last_event_at": last_event_at,
        }

    def prometheus_metrics(self) -> str:
        summary = self.health_summary()
        categories = summary.get("categories", {})
        lines = [
            "# HELP eratos_telemetry_events_total Total telemetry events recorded.",
            "# TYPE eratos_telemetry_events_total gauge",
            f'eratos_telemetry_events_total {int(summary.get("events_total", 0))}',
            "# HELP eratos_telemetry_events_by_category Total telemetry events by category.",
            "# TYPE eratos_telemetry_events_by_category gauge",
        ]
        for category, count in categories.items():
            safe_category = str(category).replace('"', '\\"')
            lines.append(f'eratos_telemetry_events_by_category{{category="{safe_category}"}} {int(count)}')
        return "\n".join(lines) + "\n"

    def health_prometheus_text(self) -> str:
        summary = self.health_summary()
        lines = [
            "# HELP eratos_telemetry_events_total Total telemetry events recorded.",
            "# TYPE eratos_telemetry_events_total gauge",
            f"eratos_telemetry_events_total {summary['events_total']}",
            "# HELP eratos_telemetry_category_events_total Total telemetry events per category.",
            "# TYPE eratos_telemetry_category_events_total gauge",
        ]
        for category, count in summary["categories"].items():
            escaped = category.replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'eratos_telemetry_category_events_total{{category="{escaped}"}} {count}')
        last_event_at = summary["last_event_at"]
        if last_event_at is not None:
            lines.extend(
                [
                    "# HELP eratos_telemetry_last_event_timestamp_seconds Unix timestamp of the last telemetry event.",
                    "# TYPE eratos_telemetry_last_event_timestamp_seconds gauge",
                    f"eratos_telemetry_last_event_timestamp_seconds {datetime.fromisoformat(last_event_at).timestamp():.3f}",
                ]
            )
        return "\n".join(lines) + "\n"
