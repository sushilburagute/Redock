"""Turns a wish into a batch that can be reviewed. Nothing here changes a song."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import fields
from typing import Any

from redock.batches.images import Images
from redock.batches.store import Batch, BatchStore, Item, Source
from redock.db.database import Database
from redock.engine.contract import TagChanges
from redock.songs import COMPARED_FIELDS, Songs

MAX_ITEMS = 500
TAG_FIELDS = tuple(f.name for f in fields(TagChanges))
NUMBER_LIMITS = {"year": 9999, "track_number": 9999, "disc_number": 999}
MAX_TEXT = 1000


class Proposals:
    def __init__(self, database: Database, songs: Songs, store: BatchStore, images: Images):
        self._db = database
        self._songs = songs
        self._store = store
        self._images = images

    def edit_songs(
        self,
        title: str,
        source: Source,
        edits: Mapping[str, Mapping[str, Any]],
        cover: str | None = None,
    ) -> Batch:
        """Change tags by song ID. `cover` is an image for all of them, or "" for none."""
        if cover:
            self._images.read(cover)
        items: list[Item] = []
        for song_id, wanted in edits.items():
            if not re.fullmatch(r"[mi][0-9]{1,18}", song_id):
                raise ValueError(f"There is no song with the ID “{song_id[:20]}”.")
            changes = _clean(wanted)
            item = (
                self._library_edit(int(song_id[1:]), changes, cover)
                if song_id.startswith("m")
                else self._ipod_edit(int(song_id[1:]), changes, cover)
            )
            if item:
                items.append(item)
        return self._save(title, source, items, "Those songs already have these tags.")

    def sync(self, title: str, source: Source) -> Batch:
        """Everything that would bring the iPod in line with the library."""
        device = self._device()
        found = self._songs.compare()
        rows = self._tracks()
        items = [
            self._add(rows[int(song_id[1:])])
            for song_id in found.only_in_library
            if rows[int(song_id[1:])]["supported"]
            and rows[int(song_id[1:])]["problem"] is None
            and rows[int(song_id[1:])]["format"] != "flac"
        ]
        links = self._links(device)
        for difference in found.different:
            track_id = int(difference.song_id[1:])
            row = rows[track_id]
            on_ipod = self._device_track(device, links[track_id])
            names = [f.field for f in difference.fields]
            items.append(
                Item(
                    kind="ipod_edit",
                    track_id=track_id,
                    device_track_id=links[track_id],
                    title=row["title"],
                    artist=row["artist"],
                    before={name: on_ipod[name] for name in names},
                    after={name: row[name] for name in names},
                    # Filling a gap in the library from here would lose what the iPod has.
                    selected=all(row[name] or not on_ipod[name] for name in names),
                    library_state="none",
                    ipod_state="original",
                )
            )
        # Songs missing from the library are never assumed to be unwanted.
        items += [
            self._remove(row, selected=False)
            for song_id in found.only_on_ipod
            if (row := self._device_track(device, int(song_id[1:])))["kind"] == "music"
        ]
        return self._save(title, source, items, "The iPod already matches your library.")

    def copy_to_library(self, title: str, source: Source, song_ids: Sequence[str]) -> Batch:
        device = self._device()
        items = []
        for song_id in song_ids:
            row = (
                self._device_track(device, int(song_id[1:]))
                if re.fullmatch(r"i[0-9]{1,18}", song_id)
                else None
            )
            if row is None or row["kind"] != "music":
                raise ValueError("Only songs that are just on the iPod can be copied over.")
            items.append(
                Item(
                    kind="copy_to_library",
                    device_track_id=row["track_id"],
                    title=row["title"],
                    artist=row["artist"],
                    size=row["size"],
                    library_state="original",
                    ipod_state="none",
                )
            )
        return self._save(title, source, items, "Choose at least one song.")

    # --- Items ------------------------------------------------------------------

    def _library_edit(
        self, track_id: int, changes: dict[str, Any], cover: str | None
    ) -> Item | None:
        row = self._tracks().get(track_id)
        if row is None or not row["supported"] or row["problem"]:
            raise ValueError("One of those songs can't be edited. Scan your library again.")
        after = {name: value for name, value in changes.items() if row[name] != value}
        before = {name: row[name] for name in after}
        if "title" in after and not after["title"]:
            raise ValueError(f"“{row['title']}” needs a title.")
        if cover is not None and (cover or row["artwork_hash"]):
            after["cover"], before["cover"] = cover, row["artwork_hash"]
        if not after:
            return None
        device = self._songs.device_id()
        linked = self._links(device).get(track_id)
        return Item(
            kind="edit_song",
            track_id=track_id,
            device_track_id=linked,
            title=row["title"],
            artist=row["artist"],
            before=before,
            after=after,
            library_state="original",
            ipod_state="original" if linked is not None else "none",
            path=row["path"],
            size=row["size"],
            mtime_ns=row["mtime_ns"],
        )

    def _ipod_edit(
        self, device_track_id: int, changes: dict[str, Any], cover: str | None
    ) -> Item | None:
        row = self._device_track(self._device(), device_track_id)
        after = {name: value for name, value in changes.items() if row[name] != value}
        before = {name: row[name] for name in after}
        if cover is not None and (cover or row["has_artwork"]):
            after["cover"], before["cover"] = cover, ""
        if not after:
            return None
        return Item(
            kind="ipod_edit",
            device_track_id=device_track_id,
            title=row["title"],
            artist=row["artist"],
            before=before,
            after=after,
            library_state="none",
            ipod_state="original",
        )

    def _add(self, row: dict[str, Any]) -> Item:
        return Item(
            kind="ipod_add",
            track_id=row["id"],
            title=row["title"],
            artist=row["artist"],
            path=row["path"],
            size=row["size"],
            mtime_ns=row["mtime_ns"],
            library_state="none",
            ipod_state="original",
        )

    def _remove(self, row: dict[str, Any], *, selected: bool) -> Item:
        return Item(
            kind="ipod_remove",
            device_track_id=row["track_id"],
            title=row["title"],
            artist=row["artist"],
            size=row["size"],
            selected=selected,
            # It is copied to the library before it is removed.
            library_state="original",
            ipod_state="original",
        )

    # --- Lookups ----------------------------------------------------------------

    def _save(self, title: str, source: Source, items: list[Item], empty: str) -> Batch:
        if not items:
            raise ValueError(empty)
        if len(items) > MAX_ITEMS and source == "claude":
            raise ValueError(f"A proposal can change at most {MAX_ITEMS} songs. Split it up.")
        name = " ".join(title.split())[:120]
        if not name:
            raise ValueError("Give the change a name.")
        return self._store.add(name, source, self._songs.device_id(), items)

    def _device(self) -> str:
        device = self._songs.device_id()
        if not device:
            raise ValueError("Connect your iPod first, so Redock can compare it.")
        return device

    def _tracks(self) -> dict[int, dict[str, Any]]:
        rows = self._db.read().execute("SELECT * FROM track WHERE missing_since IS NULL")
        return {
            row["id"]: {**dict(row), "compilation": bool(row["compilation"])} for row in rows
        }

    def _links(self, device: str) -> dict[int, int]:
        rows = self._db.read().execute(
            "SELECT track_id, device_track_id FROM track_link WHERE device_id = ?", (device,)
        )
        return {row["track_id"]: row["device_track_id"] for row in rows}

    def _device_track(self, device: str, track_id: int) -> dict[str, Any]:
        row = (
            self._db.read()
            .execute(
                "SELECT * FROM device_track WHERE device_id = ? AND track_id = ?",
                (device, track_id),
            )
            .fetchone()
        )
        if row is None:
            raise ValueError(
                "One of those songs is no longer on the iPod. Read the iPod again."
            )
        return {**dict(row), "compilation": bool(row["compilation"])}


def _clean(wanted: Mapping[str, Any]) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for name, value in wanted.items():
        label = name.replace("_", " ")
        if name not in TAG_FIELDS:
            raise ValueError(f"Redock can't edit “{label}”.")
        if value is None:
            continue
        if name == "compilation":
            if not isinstance(value, bool):
                raise ValueError("Compilation must be yes or no.")
        elif name in NUMBER_LIMITS:
            limit = NUMBER_LIMITS[name]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= limit:
                raise ValueError(f"The {label} must be from 0 to {limit}.")
        else:
            if not isinstance(value, str) or len(value) > MAX_TEXT:
                raise ValueError(f"The {label} must be text of up to {MAX_TEXT} characters.")
            value = " ".join(value.split())
            if any(ord(c) < 32 for c in value):
                raise ValueError(f"The {label} contains a character that can't be stored.")
        changes[name] = value
    return changes


assert set(COMPARED_FIELDS) <= set(TAG_FIELDS)
