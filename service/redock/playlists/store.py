"""Playlists in Redock's database."""

import json
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from redock.db.database import Database
from redock.engine.contract import DevicePlaylist, DeviceTrack

Content = dict[str, Any]
"""A playlist as a batch keeps it: {"name", "songs": [Entry as a dict]}. {} means none."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    track_id: int | None
    device_track_id: int | None = None
    title: str
    artist: str
    spotify_uri: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.__slots__}

    def from_spotify(self, uri: str) -> "Entry":
        return replace(self, spotify_uri=uri)


@dataclass(frozen=True, slots=True, kw_only=True)
class Playlist:
    id: str
    name: str
    created: int
    spotify_uri: str | None
    device_playlist_id: str | None
    device_songs: list[int]
    songs: tuple[Entry, ...]
    unmatched: list[dict[str, Any]]
    """Songs of the Spotify playlist that aren't in this copy."""

    def content(self) -> Content:
        return {
            "name": self.name,
            "songs": [entry.as_dict() for entry in self.songs],
            "spotify_uri": self.spotify_uri,
            "device_playlist_id": self.device_playlist_id,
            "device_songs": self.device_songs,
            "unmatched": self.unmatched,
        }


def same_content(one: Content, other: Content) -> bool:
    """Whether two versions have the same name and songs. Links to the iPod don't count."""

    def shown(content: Content) -> object:
        return content and (
            content["name"],
            [(s["track_id"], s["device_track_id"], s["title"]) for s in content["songs"]],
        )

    return shown(one) == shown(other)


class PlaylistStore:
    def __init__(self, database: Database) -> None:
        self._db = database

    def all(self) -> list[Playlist]:
        rows = self._db.read().execute(
            "SELECT id FROM playlist ORDER BY name COLLATE NOCASE, id"
        )
        return [found for row in rows.fetchall() if (found := self.get(row["id"]))]

    def get(self, playlist_id: str) -> Playlist | None:
        return self._one("id", playlist_id)

    def by_spotify(self, uri: str) -> Playlist | None:
        return self._one("spotify_uri", uri)

    def _one(self, column: str, value: str) -> Playlist | None:
        db = self._db.read()
        row = db.execute(f"SELECT * FROM playlist WHERE {column} = ?", (value,)).fetchone()
        if row is None:
            return None
        songs = db.execute(
            "SELECT track_id, device_track_id, title, artist, spotify_uri "
            "FROM playlist_song WHERE playlist_id = ? ORDER BY position",
            (row["id"],),
        )
        return Playlist(
            id=row["id"],
            name=row["name"],
            created=row["created"],
            spotify_uri=row["spotify_uri"],
            device_playlist_id=row["device_playlist_id"],
            device_songs=json.loads(row["device_songs"]),
            songs=tuple(Entry(**dict(song)) for song in songs),
            unmatched=[
                dict(song)
                for song in db.execute(
                    "SELECT uri, position, title, artist, album, duration_ms, track_id "
                    "FROM spotify_unmatched WHERE playlist_id = ? ORDER BY position",
                    (row["id"],),
                )
            ],
        )

    def put(self, playlist_id: str, content: Content) -> None:
        """Make a playlist exactly this, creating it or removing it as needed."""
        with self._db.write() as db:
            if not content:
                db.execute("DELETE FROM playlist WHERE id = ?", (playlist_id,))
                return
            db.execute(
                "INSERT INTO playlist (id, name, created, spotify_uri, device_playlist_id, "
                "device_songs) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET name = excluded.name, "
                "spotify_uri = excluded.spotify_uri",
                (
                    playlist_id,
                    content["name"],
                    int(time.time()),
                    content.get("spotify_uri"),
                    content.get("device_playlist_id"),
                    json.dumps(content.get("device_songs", [])),
                ),
            )
            db.execute("DELETE FROM spotify_unmatched WHERE playlist_id = ?", (playlist_id,))
            db.executemany(
                "INSERT OR IGNORE INTO spotify_unmatched (playlist_id, uri, position, title, "
                "artist, album, duration_ms, track_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        playlist_id,
                        *(song[name] for name in ("uri", "position", "title", "artist")),
                        *(song[name] for name in ("album", "duration_ms", "track_id")),
                    )
                    for song in content.get("unmatched", [])
                ],
            )
            db.execute("DELETE FROM playlist_song WHERE playlist_id = ?", (playlist_id,))
            db.executemany(
                "INSERT INTO playlist_song (playlist_id, position, track_id, device_track_id, "
                "title, artist, spotify_uri) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        playlist_id,
                        position,
                        song["track_id"],
                        song["device_track_id"],
                        song["title"],
                        song["artist"],
                        song["spotify_uri"],
                    )
                    for position, song in enumerate(content["songs"])
                ],
            )

    def set_device_copy(
        self, playlist_id: str, device_playlist_id: int | None, songs: Iterable[int]
    ) -> None:
        with self._db.write() as db:
            db.execute(
                "UPDATE playlist SET device_playlist_id = ?, device_songs = ? WHERE id = ?",
                (
                    None if device_playlist_id is None else str(device_playlist_id),
                    json.dumps(list(songs)),
                    playlist_id,
                ),
            )

    def take_in(
        self,
        found: Iterable[DevicePlaylist],
        tracks: Mapping[int, DeviceTrack],
        links: Mapping[int, int],
    ) -> None:
        """Import playlists made on the iPod or by another program. Redock's own are kept.

        One that only changed on the iPod is brought up to date. One that changed on both
        sides keeps Redock's version, and the difference is shown to the owner.
        """
        unfinished = self._db.read().execute(
            "SELECT 1 FROM batch WHERE status IN ('applying', 'undoing', 'needs_recovery')"
        )
        if unfinished.fetchone():
            return  # a playlist that a change was just making would look like a new one
        known = {p.device_playlist_id: p for p in self.all() if p.device_playlist_id}
        leaving = {
            json.loads(row["before"]).get("device_playlist_id")
            for row in self._db.read().execute(
                "SELECT before FROM batch_item JOIN batch ON batch.id = batch_id "
                "WHERE kind = 'playlist' AND after = '{}' AND ipod_state = 'original' "
                "AND selected AND status IN ('waiting_for_ipod', 'partial')"
            )
        }
        on_ipod = [playlist for playlist in found if not playlist.smart]
        for playlist in on_ipod:
            content = {
                "name": playlist.name,
                "songs": [
                    Entry(
                        track_id=links.get(track_id),
                        device_track_id=track_id,
                        title=tracks[track_id].title,
                        artist=tracks[track_id].artist,
                    ).as_dict()
                    for track_id in playlist.track_ids
                    if track_id in tracks
                ],
            }
            mine = known.get(str(playlist.playlist_id))
            if mine is None:
                if str(playlist.playlist_id) in leaving:
                    continue  # deleted in Redock, and the iPod hasn't heard yet
                new_id = f"ipod-{playlist.playlist_id:x}"
                if self.get(new_id) is None:
                    self.put(new_id, content)
                    self.set_device_copy(new_id, playlist.playlist_id, playlist.track_ids)
            elif list(playlist.track_ids) != mine.device_songs:
                redock_changed = [
                    links_back(links, entry) for entry in mine.songs
                ] != mine.device_songs
                if not redock_changed:
                    self.put(mine.id, content)
                    self.set_device_copy(mine.id, playlist.playlist_id, playlist.track_ids)
        present = {str(playlist.playlist_id) for playlist in on_ipod}
        for device_id, mine in known.items():
            if device_id not in present:
                # Gone from the iPod, after a restore or another program. Redock keeps it.
                self.set_device_copy(mine.id, None, ())


def links_back(links: Mapping[int, int], entry: Entry) -> int | None:
    """The iPod's song for an entry. `links` maps iPod songs to library songs."""
    if entry.track_id is None:
        return entry.device_track_id
    return next((d for d, track in links.items() if track == entry.track_id), None)
