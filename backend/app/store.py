"""SQLite persistence for polled snapshots and derived change events.

The store keeps the latest snapshot of every entity per workitem scope and
records an append-only event log. Events are deduplicated by a stable key so
that re-polling unchanged data never emits a second event.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, Self, runtime_checkable

_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    entity     TEXT NOT NULL,
    entity_id  TEXT NOT NULL,
    payload    TEXT NOT NULL,
    status     TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (entity, entity_id)
);

CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    event_key  TEXT NOT NULL UNIQUE,
    entity     TEXT NOT NULL,
    entity_id  TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_entity ON events (entity, id);
"""

CREATED = "created"
UPDATED = "updated"
STATUS_CHANGED = "status_changed"


@runtime_checkable
class SnapshotEntity(Protocol):
    """Minimal contract the store needs from a normalised model."""

    @property
    def entity_id(self) -> str: ...

    def as_dict(self) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class StoredEvent:
    id: int
    event_key: str
    entity: str
    entity_id: str
    event_type: str
    payload: dict[str, Any]
    created_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "eventKey": self.event_key,
            "entity": self.entity,
            "entityId": self.entity_id,
            "eventType": self.event_type,
            "payload": self.payload,
            "createdAt": self.created_at,
        }


def utc_now() -> str:
    return (
        datetime.now(UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _dumps(payload: Mapping[str, Any]) -> str:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _digest(payload_json: str) -> str:
    return hashlib.sha256(payload_json.encode("utf-8")).hexdigest()[:16]


def build_event_key(
    entity: str, entity_id: str, event_type: str, payload_json: str
) -> str:
    return f"{entity}:{entity_id}:{event_type}:{_digest(payload_json)}"


class SnapshotStore:
    """Thin synchronous wrapper around a SQLite database in WAL mode."""

    def __init__(self, path: str | Path) -> None:
        self._path = str(path)
        self._conn = sqlite3.connect(self._path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    @property
    def path(self) -> str:
        return self._path

    @property
    def journal_mode(self) -> str:
        row = self._conn.execute("PRAGMA journal_mode").fetchone()
        return str(row[0]).lower()

    def apply_snapshot(
        self,
        entity: str,
        items: Iterable[SnapshotEntity],
        *,
        now: str | None = None,
    ) -> list[StoredEvent]:
        """Persist a full snapshot and return the newly emitted events."""
        timestamp = now or utc_now()
        emitted: list[StoredEvent] = []
        with self._conn:
            for item in items:
                entity_id = item.entity_id
                payload = item.as_dict()
                payload_json = _dumps(payload)
                status = payload.get("status")
                status_text = status if isinstance(status, str) else None

                row = self._conn.execute(
                    "SELECT payload, status FROM snapshots"
                    " WHERE entity = ? AND entity_id = ?",
                    (entity, entity_id),
                ).fetchone()
                if row is None:
                    event_type = CREATED
                else:
                    if row["payload"] == payload_json:
                        continue
                    event_type = (
                        STATUS_CHANGED if row["status"] != status_text else UPDATED
                    )

                self._conn.execute(
                    "INSERT INTO snapshots (entity, entity_id, payload, status, updated_at)"
                    " VALUES (?, ?, ?, ?, ?)"
                    " ON CONFLICT(entity, entity_id) DO UPDATE SET"
                    " payload = excluded.payload, status = excluded.status,"
                    " updated_at = excluded.updated_at",
                    (entity, entity_id, payload_json, status_text, timestamp),
                )
                event = self._insert_event(
                    entity, entity_id, event_type, payload, payload_json, timestamp
                )
                if event is not None:
                    emitted.append(event)
        return emitted

    def record_event(
        self,
        entity: str,
        entity_id: str,
        event_type: str,
        payload: Mapping[str, Any],
        *,
        event_key: str | None = None,
        now: str | None = None,
    ) -> bool:
        """Append an event; return ``False`` when an identical event already exists."""
        payload_json = _dumps(payload)
        key = event_key or build_event_key(
            entity, entity_id, event_type, payload_json
        )
        timestamp = now or utc_now()
        with self._conn:
            return self._insert_event(
                entity,
                entity_id,
                event_type,
                dict(payload),
                payload_json,
                timestamp,
                event_key=key,
            ) is not None

    def _insert_event(
        self,
        entity: str,
        entity_id: str,
        event_type: str,
        payload: Mapping[str, Any],
        payload_json: str,
        timestamp: str,
        *,
        event_key: str | None = None,
    ) -> StoredEvent | None:
        key = event_key or build_event_key(
            entity, entity_id, event_type, payload_json
        )
        cursor = self._conn.execute(
            "INSERT OR IGNORE INTO events"
            " (event_key, entity, entity_id, event_type, payload, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (key, entity, entity_id, event_type, payload_json, timestamp),
        )
        if cursor.rowcount == 0:
            return None
        return StoredEvent(
            id=int(cursor.lastrowid),
            event_key=key,
            entity=entity,
            entity_id=entity_id,
            event_type=event_type,
            payload=dict(payload),
            created_at=timestamp,
        )

    def get_snapshot(self, entity: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT payload FROM snapshots WHERE entity = ? ORDER BY entity_id",
            (entity,),
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def get_snapshot_item(
        self, entity: str, entity_id: str
    ) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT payload FROM snapshots WHERE entity = ? AND entity_id = ?",
            (entity, entity_id),
        ).fetchone()
        return None if row is None else json.loads(row["payload"])

    def list_events(
        self,
        *,
        limit: int = 100,
        entity: str | None = None,
        after_id: int = 0,
    ) -> list[StoredEvent]:
        sql = (
            "SELECT id, event_key, entity, entity_id, event_type, payload, created_at"
            " FROM events WHERE id > ?"
        )
        params: list[Any] = [after_id]
        if entity is not None:
            sql += " AND entity = ?"
            params.append(entity)
        sql += " ORDER BY id ASC LIMIT ?"
        params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [
            StoredEvent(
                id=int(row["id"]),
                event_key=row["event_key"],
                entity=row["entity"],
                entity_id=row["entity_id"],
                event_type=row["event_type"],
                payload=json.loads(row["payload"]),
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def count_events(self, entity: str | None = None) -> int:
        if entity is None:
            row = self._conn.execute("SELECT COUNT(*) AS n FROM events").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM events WHERE entity = ?", (entity,)
            ).fetchone()
        return int(row["n"])
