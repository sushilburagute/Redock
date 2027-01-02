"""Turns a wish into a batch that can be reviewed. Nothing here changes a song."""

import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import fields
from typing import Any

from redock.batches.convert import converted_size, why_convert
from redock.batches.images import Images
from redock.batches.store import Batch, BatchStore, Item, Source
from redock.db.database import Database
from redock.engine.contract import TagChanges
from redock.library.scan import Library
from redock.playlists.store import Content, Entry, PlaylistStore, same_content
from redock.songs import COMPARED_FIELDS, Songs

MAX_ITEMS = 500
TAG_FIELDS = tuple(f.name for f in fields(TagChanges))
NUMBER_LIMITS = {"year": 9999, "track_number": 9999, "disc_number": 999}
MAX_TEXT = 1000


class Proposals:
    def __init__(
        self,
        database: Database,
        songs: Songs,
        store: BatchStore,
        images: Images,
        playlists: PlaylistStore,
        library: Library,
    ) -> None:
        self._library = library
        self._playlists = playlists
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
        """Change tags by song ID. `cover` is an image for all of them, or "" for none.

        An edit can also have a `cover` of its own.
        """
        if cover:
            self._images.read(cover)
        items: list[Item] = []
        rows, links = self._tracks(), self._links(self._songs.device_id())
        for song_id, wanted in edits.items():
            if not re.fullmatch(r"[mi][0-9]{1,18}", song_id):
                raise ValueError(f"There is no song with the ID “{song_id[:20]}”.")
            own_cover = wanted.get("cover")
            if own_cover is not None:
                self._images.read(own_cover)
            changes = _clean({k: v for k, v in wanted.items() if k != "cover"})
            number = int(song_id[1:])
            item = (
                self._library_edit(
                    rows.get(number), links.get(number), changes, own_cover or cover
                )
                if song_id.startswith("m")
                else self._ipod_edit(number, changes, own_cover or cover)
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
            if _playable(rows[int(song_id[1:])])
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

    def remove_duplicates(
        self, title: str, source: Source, groups: Sequence[tuple[int, Sequence[int]]]
    ) -> Batch:
        """Keep one library song of each group and move the rest to Redock's trash.

        Playlists get the kept song in their place, and it keeps the highest rating.
        """
        rows, device = self._tracks(), self._songs.device_id()
        links = self._links(device)
        swaps: dict[int, int] = {}
        items: list[Item] = []
        for kept, removed in groups:
            if kept in removed or len(set(removed)) != len(removed):
                raise ValueError("A song can't be both kept and removed.")
            if kept in swaps or any(track_id in swaps for track_id in removed):
                raise ValueError("One of those songs is in two groups. Settle one first.")
            ratings = [0]
            for track_id in (kept, *removed):
                row = rows.get(track_id)
                if row is None:
                    raise ValueError("One of those songs is gone. Scan your library again.")
                if track_id in links:
                    ratings.append(self._device_track(device, links[track_id])["rating"])
            for track_id in removed:
                swaps[track_id] = kept
                row = rows[track_id]
                items.append(
                    self._trash(row, links.get(track_id), {"kept": rows[kept]["path"]})
                )
            if kept in links:
                now = self._device_track(device, links[kept])["rating"]
                if max(ratings) > now:
                    items.append(
                        Item(
                            kind="ipod_edit",
                            track_id=kept,
                            device_track_id=links[kept],
                            title=rows[kept]["title"],
                            artist=rows[kept]["artist"],
                            before={"rating": now},
                            after={"rating": max(ratings)},
                            library_state="none",
                            ipod_state="original",
                        )
                    )
        for playlist in self._playlists.all():
            if not any(song.track_id in swaps for song in playlist.songs):
                continue
            songs = [
                self._entry(rows[swaps[song.track_id]], song.spotify_uri)
                if song.track_id in swaps
                else song
                for song in playlist.songs
            ]
            items.append(
                self._playlist_item(playlist.id, playlist.content(), playlist.name, songs)
            )
        return self._save(title, source, items, "Choose at least one song to remove.")

    def remove_songs(self, title: str, source: Source, track_ids: Sequence[int]) -> Batch:
        """Move library songs to Redock's trash, and off the iPod and out of playlists."""
        rows, links = self._tracks(), self._links(self._songs.device_id())
        gone = dict.fromkeys(track_ids)
        if any(track_id not in rows for track_id in gone):
            raise ValueError("One of those songs is gone. Scan your library again.")
        items = [self._trash(rows[track_id], links.get(track_id), {}) for track_id in gone]
        for playlist in self._playlists.all():
            songs = [song for song in playlist.songs if song.track_id not in gone]
            if len(songs) < len(playlist.songs):
                items.append(
                    self._playlist_item(playlist.id, playlist.content(), playlist.name, songs)
                )
        return self._save(title, source, items, "Choose at least one song to remove.")

    def playlist(
        self,
        title: str,
        source: Source,
        playlist_id: str | None,
        name: str,
        songs: Sequence[Entry],
        *,
        spotify_uri: str | None = None,
        unmatched: list[dict[str, Any]] | None = None,
    ) -> Batch:
        """Create a playlist, or change one. Songs the iPod lacks are added to it too."""
        name = " ".join(name.split())
        if not name or len(name) > 200 or any(ord(c) < 32 for c in name):
            raise ValueError("Give the playlist a name of up to 200 characters.")
        existing = self._playlists.get(playlist_id) if playlist_id else None
        if playlist_id and existing is None:
            raise ValueError("That playlist no longer exists.")
        before = existing.content() if existing else {}
        if spotify_uri is None and existing:
            spotify_uri = existing.spotify_uri
        item = self._playlist_item(
            playlist_id or uuid.uuid4().hex, before, name, songs, spotify_uri=spotify_uri
        )
        if unmatched is not None:
            item.after["unmatched"] = unmatched
        if same_content(item.before, item.after):
            raise ValueError("The playlist is already like that.")
        items = [item]
        device = self._songs.device_id()
        if device:
            rows, links = self._tracks(), self._links(device)
            wanted = dict.fromkeys(s.track_id for s in songs if s.track_id is not None)
            items[:0] = [
                self._add(rows[track_id])
                for track_id in wanted
                if track_id not in links and track_id in rows and _playable(rows[track_id])
            ]
        return self._save(title, source, items, "")

    def delete_playlist(self, title: str, source: Source, playlist_id: str) -> Batch:
        existing = self._playlists.get(playlist_id)
        if existing is None:
            raise ValueError("That playlist no longer exists.")
        item = self._playlist_item(playlist_id, existing.content(), existing.name, None)
        if existing.device_playlist_id is None:
            item.ipod_state = "none"
        return self._save(title, source, [item], "")

    def entries(self, song_ids: Sequence[str]) -> list[Entry]:
        """Playlist entries for song IDs, in order. Repeats are allowed."""
        rows = self._tracks()
        found: list[Entry] = []
        for song_id in song_ids:
            number = int(song_id[1:]) if re.fullmatch(r"[mi][0-9]{1,18}", song_id) else -1
            if song_id[:1] == "m" and number in rows:
                found.append(self._entry(rows[number]))
            elif song_id[:1] == "i":
                row = self._device_track(self._device(), number)
                found.append(
                    Entry(
                        track_id=None,
                        device_track_id=number,
                        title=row["title"],
                        artist=row["artist"],
                    )
                )
            else:
                raise ValueError(f"There is no song with the ID “{song_id[:20]}”.")
        return found

    @staticmethod
    def _entry(row: Mapping[str, Any], spotify_uri: str | None = None) -> Entry:
        return Entry(
            track_id=row["id"],
            title=row["title"],
            artist=row["artist"],
            spotify_uri=spotify_uri,
        )

    def _playlist_item(
        self,
        playlist_id: str,
        before: Content,
        name: str,
        songs: Sequence[Entry] | None,
        *,
        spotify_uri: str | None = None,
    ) -> Item:
        after: Content = {}
        if songs is not None:
            after = {
                **before,
                "name": name,
                "songs": [song.as_dict() for song in songs],
                "spotify_uri": spotify_uri or before.get("spotify_uri"),
            }
        return Item(
            kind="playlist",
            playlist_id=playlist_id,
            title=name,
            artist="",
            before=before,
            after=after,
            library_state="original",
            ipod_state="original" if self._songs.device_id() else "none",
        )

    # --- Items ------------------------------------------------------------------

    def _library_edit(
        self,
        row: dict[str, Any] | None,
        linked: int | None,
        changes: dict[str, Any],
        cover: str | None,
    ) -> Item | None:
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
        return Item(
            kind="edit_song",
            track_id=row["id"],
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
        why = "FLAC" if row["format"] == "flac" else ""
        # Only an M4A has to be looked into. MP3s always play.
        if row["format"] == "m4a" and (path := self._library.file(row["id"])):
            why = why_convert(path)
        return Item(
            kind="ipod_add",
            track_id=row["id"],
            title=row["title"],
            artist=row["artist"],
            path=row["path"],
            size=row["size"],
            mtime_ns=row["mtime_ns"],
            after={"convert": why, "size": converted_size(row["duration_ms"])} if why else {},
            library_state="none",
            ipod_state="original",
        )

    def _trash(
        self, row: dict[str, Any], device_track_id: int | None, after: dict[str, Any]
    ) -> Item:
        return Item(
            kind="trash_song",
            track_id=row["id"],
            device_track_id=device_track_id,
            title=row["title"],
            artist=row["artist"],
            path=row["path"],
            size=row["size"],
            mtime_ns=row["mtime_ns"],
            after=after,
            library_state="original",
            ipod_state="none" if device_track_id is None else "original",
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
            raise ValueError(
                f"A proposal can change at most {MAX_ITEMS} songs, and this is {len(items)}. "
                "Split it up."
            )
        name = " ".join(title.split())[:120]
        if not name:
            raise ValueError("Give the change a name.")
        return self._store.add(name, source, self._songs.device_id(), items)

    def has_device(self) -> bool:
        return bool(self._songs.device_id())

    def save_items(self, title: str, source: Source, items: list[Item]) -> Batch:
        return self._save(title, source, items, "Choose at least one song.")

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


def _playable(row: Mapping[str, Any]) -> bool:
    """Whether the iPod can have it, as it is or as an MP3 made from it."""
    return bool(row["supported"]) and row["problem"] is None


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
