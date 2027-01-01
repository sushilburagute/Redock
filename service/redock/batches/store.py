"""Batches as they are kept in the database."""

import json
import sqlite3
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Literal

from redock.db.database import Database

Source = Literal["you", "claude"]
Side = Literal["none", "original", "changed"]
Target = Literal["original", "changed"]
ItemKind = Literal[
    "edit_song",
    "ipod_edit",
    "ipod_add",
    "ipod_remove",
    "copy_to_library",
    "trash_song",
    "add_song",
    "playlist",
]
BatchStatus = Literal[
    "proposed",
    "rejected",
    "applying",
    "applied",
    "partial",
    "waiting_for_ipod",
    "needs_recovery",
    "undoing",
    "undone",
    "undo_partial",
]
JSON_COLUMNS = frozenset({"before", "after", "ipod_before"})


@dataclass(slots=True, kw_only=True)
class Item:
    kind: ItemKind
    title: str
    artist: str
    library_state: Side
    ipod_state: Side
    id: int = 0
    batch_id: int = 0
    track_id: int | None = None
    device_track_id: int | None = None
    playlist_id: str | None = None
    before: dict[str, Any] = field(default_factory=dict)
    after: dict[str, Any] = field(default_factory=dict)
    selected: bool = True
    message: str = ""
    path: str = ""
    size: int = 0
    mtime_ns: int = 0
    original_sha: str = ""
    changed_sha: str = ""
    ipod_before: dict[str, Any] = field(default_factory=dict)

    @property
    def video(self) -> dict[str, Any] | None:
        """Where a video comes from and how it's filed. None for a song."""
        found: dict[str, Any] | None = self.after.get("video") if self.after else None
        return found

    # A side's records are saved before it is touched and cleared once it is back. So a
    # side that says "original" but has records may have changed just before a crash.

    def library_settled(self, target: Target) -> bool:
        if target == "original" and (self.original_sha or self.changed_sha):
            return False
        return self.library_state in ("none", target)

    def ipod_settled(self, target: Target) -> bool:
        if target == "original" and self.ipod_before:
            return False
        return self.ipod_state in ("none", target)

    def settled(self, target: Target) -> bool:
        return self.library_settled(target) and self.ipod_settled(target)


@dataclass(frozen=True, slots=True, kw_only=True)
class Batch:
    id: int
    title: str
    source: Source
    status: BatchStatus
    target: Target
    message: str
    device_id: str
    created: int
    finished: int | None
    can_undo: bool


class BatchStore:
    def __init__(self, database: Database) -> None:
        self._db = database

    def add(self, title: str, source: Source, device_id: str, items: Iterable[Item]) -> Batch:
        with self._db.write() as db:
            batch_id = db.execute(
                "INSERT INTO batch (title, source, device_id, created) VALUES (?, ?, ?, ?)",
                (title, source, device_id, int(time.time())),
            ).lastrowid
            assert batch_id is not None
            for item in items:
                db.execute(
                    "INSERT INTO batch_item (batch_id, kind, track_id, device_track_id, "
                    "playlist_id, title, artist, before, after, selected, library_state, "
                    "ipod_state, path, size, mtime_ns) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        batch_id,
                        item.kind,
                        item.track_id,
                        item.device_track_id,
                        item.playlist_id,
                        item.title,
                        item.artist,
                        json.dumps(item.before, ensure_ascii=False),
                        json.dumps(item.after, ensure_ascii=False),
                        item.selected,
                        item.library_state,
                        item.ipod_state,
                        item.path,
                        item.size,
                        item.mtime_ns,
                    ),
                )
        batch = self.get(batch_id)
        assert batch is not None
        return batch

    def get(self, batch_id: int) -> Batch | None:
        row = (
            self._db.read().execute("SELECT * FROM batch WHERE id = ?", (batch_id,)).fetchone()
        )
        return _batch(row) if row else None

    def all(self) -> list[Batch]:
        rows = self._db.read().execute("SELECT * FROM batch ORDER BY id DESC")
        return [_batch(row) for row in rows]

    def items(self, batch_id: int, *, selected_only: bool = False) -> list[Item]:
        rows = self._db.read().execute(
            "SELECT * FROM batch_item WHERE batch_id = ? AND selected >= ? ORDER BY id",
            (batch_id, selected_only),
        )
        return [_item(row) for row in rows]

    def save(self, item: Item, *names: str) -> None:
        """Save the named fields of an item before going on."""
        values = [
            json.dumps(getattr(item, name), ensure_ascii=False)
            if name in JSON_COLUMNS
            else getattr(item, name)
            for name in names
        ]
        with self._db.write() as db:
            db.execute(
                f"UPDATE batch_item SET {', '.join(f'{n} = ?' for n in names)} WHERE id = ?",
                (*values, item.id),
            )

    def update(self, batch_id: int, **values: object) -> None:
        with self._db.write() as db:
            db.execute(
                f"UPDATE batch SET {', '.join(f'{name} = ?' for name in values)} WHERE id = ?",
                (*values.values(), batch_id),
            )

    def delete(self, batch_id: int) -> None:
        with self._db.write() as db:
            db.execute("DELETE FROM batch WHERE id = ?", (batch_id,))

    def select(self, batch_id: int, item_ids: list[int] | None, selected: bool) -> None:
        with self._db.write() as db:
            if item_ids is None:
                db.execute(
                    "UPDATE batch_item SET selected = ? WHERE batch_id = ?",
                    (selected, batch_id),
                )
            else:
                db.executemany(
                    "UPDATE batch_item SET selected = ? WHERE batch_id = ? AND id = ?",
                    [(selected, batch_id, item_id) for item_id in item_ids],
                )

    def interrupted(self) -> None:
        """Mark batches that were running when Redock last stopped. Nothing resumes alone."""
        with self._db.write() as db:
            db.execute(
                "UPDATE batch SET status = 'needs_recovery', message = ? "
                "WHERE status IN ('applying', 'undoing')",
                ("Redock stopped in the middle of this. Choose Continue or Undo.",),
            )

    def overlapping(self, batch_id: int) -> list[int]:
        """Other open batches that would change one of the same songs."""
        rows = self._db.read().execute(
            "SELECT DISTINCT other.batch_id FROM batch_item mine "
            "JOIN batch_item other ON other.batch_id <> mine.batch_id AND other.selected AND ("
            "  other.track_id = mine.track_id OR other.device_track_id = mine.device_track_id "
            "  OR other.playlist_id = mine.playlist_id) "
            "JOIN batch ON batch.id = other.batch_id AND batch.status IN "
            "  ('proposed', 'waiting_for_ipod', 'needs_recovery') "
            "WHERE mine.batch_id = ? AND mine.selected ORDER BY other.batch_id",
            (batch_id,),
        )
        return [row["batch_id"] for row in rows]


def _batch(row: sqlite3.Row) -> Batch:
    values = dict(row)
    return Batch(**{**values, "can_undo": bool(values["can_undo"])})


def _item(row: sqlite3.Row) -> Item:
    values = dict(row)
    for name in JSON_COLUMNS:
        values[name] = json.loads(values[name])
    values["selected"] = bool(values["selected"])
    return Item(**values)
