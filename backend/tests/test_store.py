"""Snapshot persistence: WAL mode, state transitions and event deduplication."""

from pathlib import Path

from app.aw_client import Executor
from app.store import SnapshotStore


def make_store(tmp_path: Path) -> SnapshotStore:
    return SnapshotStore(tmp_path / "mission.db")


def executor(entity_id: str, *, status: str = "online", name: str = "worker") -> Executor:
    return Executor(id=entity_id, name=name, status=status)


def test_database_uses_wal_mode(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        assert store.journal_mode == "wal"


def test_first_snapshot_emits_created_event(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        events = store.apply_snapshot(
            "executors", [executor("e1")], now="2026-01-01T00:00:00.000Z"
        )

    assert [event.event_type for event in events] == ["created"]
    assert events[0].entity == "executors"
    assert events[0].entity_id == "e1"
    assert events[0].payload["status"] == "online"
    assert events[0].created_at == "2026-01-01T00:00:00.000Z"


def test_identical_snapshot_is_deduplicated(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        store.apply_snapshot("executors", [executor("e1")])
        second = store.apply_snapshot("executors", [executor("e1")])

        assert second == []
        assert store.count_events("executors") == 1


def test_status_change_is_recorded(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        store.apply_snapshot("executors", [executor("e1", status="online")])
        events = store.apply_snapshot("executors", [executor("e1", status="busy")])

        assert [event.event_type for event in events] == ["status_changed"]
        snapshot = store.get_snapshot_item("executors", "e1")
        assert snapshot is not None
        assert snapshot["status"] == "busy"
        assert store.count_events("executors") == 2


def test_non_status_change_is_recorded_as_updated(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        store.apply_snapshot("executors", [executor("e1", name="alpha")])
        events = store.apply_snapshot("executors", [executor("e1", name="beta")])

        assert [event.event_type for event in events] == ["updated"]
        snapshot = store.get_snapshot_item("executors", "e1")
        assert snapshot is not None
        assert snapshot["name"] == "beta"


def test_record_event_dedupes_identical_events(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        assert store.record_event("agents", "a1", "created", {"status": "idle"}) is True
        assert store.record_event("agents", "a1", "created", {"status": "idle"}) is False
        assert store.record_event("agents", "a1", "created", {"status": "working"}) is True
        assert store.count_events("agents") == 2


def test_list_events_supports_incremental_reads(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        store.apply_snapshot("executors", [executor("e1")])
        store.apply_snapshot("executors", [executor("e1", status="busy")])

        all_events = store.list_events(entity="executors")
        assert [event.event_type for event in all_events] == ["created", "status_changed"]

        latest = store.list_events(entity="executors", after_id=all_events[0].id)
        assert [event.event_type for event in latest] == ["status_changed"]


def test_snapshot_reads_are_sorted_by_entity_id(tmp_path: Path) -> None:
    with make_store(tmp_path) as store:
        store.apply_snapshot(
            "executors",
            [executor("e2"), executor("e1"), executor("e3")],
        )

        snapshot = store.get_snapshot("executors")

    assert [item["id"] for item in snapshot] == ["e1", "e2", "e3"]
