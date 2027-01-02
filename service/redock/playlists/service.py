"""What the owner and Claude can do with playlists, beyond storing them."""

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from redock.batches.propose import Proposals
from redock.batches.store import Batch, Source
from redock.db.database import Database
from redock.library.scan import Library
from redock.platform.drives import drive_root
from redock.playlists.reading import read_playlist, same_path, same_song
from redock.playlists.store import Entry, Playlist, PlaylistStore
from redock.spotify.matching import Match, OwnedSong, SpotifySong, match_songs

MARK = "#REDOCK"


@dataclass(frozen=True, slots=True, kw_only=True)
class Unmatched:
    uri: str
    title: str
    artist: str
    album: str
    duration_ms: int
    track_id: int | None
    """The closest song in the library, when it needs the owner's eye."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Followed:
    """What following a Spotify playlist came to."""

    batch: Batch | None
    """None when Redock's copy already had the same songs."""
    matched: int
    check: int
    missing: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Found:
    """One song of a playlist file, and the library song it seems to be."""

    title: str
    artist: str
    track_id: int | None
    sure: bool
    why: str


class Playlists:
    def __init__(
        self, database: Database, library: Library, store: PlaylistStore, propose: Proposals
    ) -> None:
        self._db = database
        self._library = library
        self._store = store
        self._propose = propose

    def match(self, songs: Sequence[SpotifySong]) -> list[Match]:
        rows = self._db.read().execute(
            "SELECT id, title, artist, album, duration_ms FROM track "
            "WHERE missing_since IS NULL AND supported AND problem IS NULL"
        )
        owned = [
            OwnedSong(
                track_id=row["id"],
                title=row["title"],
                artist=row["artist"],
                album=row["album"],
                duration_ms=row["duration_ms"],
            )
            for row in rows
        ]
        choices = {
            row["uri"]: row["track_id"]
            for row in self._db.read().execute("SELECT uri, track_id FROM spotify_choice")
        }
        return match_songs(songs, owned, choices)

    def find(self, filename: str, text: str) -> tuple[str, list[Found]]:
        """Read a playlist file and find its songs in the library. Nothing is saved."""
        name, listed = read_playlist(filename, text)
        rows = {
            row["id"]: row
            for row in self._db.read().execute(
                "SELECT id, path, title, artist FROM track "
                "WHERE missing_since IS NULL AND supported AND problem IS NULL"
            )
        }
        by_path = same_path(
            [song.path for song in listed], {i: row["path"] for i, row in rows.items()}
        )
        by_name = self.match(
            [
                SpotifySong(
                    uri=f"file:{number}",
                    title=song.title,
                    artist=song.artist,
                    album=song.album,
                    duration_ms=song.duration_ms,
                )
                for number, song in enumerate(listed)
            ]
        )
        found = []
        for song, path_id, match in zip(listed, by_path, by_name, strict=True):
            track_id = path_id or match.track_id
            owned = rows.get(track_id) if track_id else None
            sure = path_id is not None or match.verdict == "matched"
            if owned and not sure and not song.duration_ms:
                # Many files leave lengths out, and then the names have to be enough.
                sure = same_song(song, owned["title"], owned["artist"])
            found.append(
                Found(
                    title=song.title,
                    artist=song.artist,
                    track_id=track_id,
                    sure=sure,
                    why="" if sure else match.why,
                )
            )
        return name, found

    def follow_spotify(
        self,
        source: Source,
        uri: str,
        name: str,
        songs: Sequence[SpotifySong],
        *,
        complete: bool,
    ) -> Followed:
        """Make or update Redock's copy of a Spotify playlist, from songs the owner has.

        Songs the owner added by hand stay, after the ones from Spotify. If Claude couldn't
        read the whole playlist, nothing is taken out.
        """
        if not re.fullmatch(r"spotify:playlist:[A-Za-z0-9]{10,40}", uri):
            raise ValueError("That isn't a Spotify playlist address, like spotify:playlist:….")
        found = self.match(songs)
        existing = self._store.by_spotify(uri)
        matched = [match for match in found if match.verdict == "matched"]
        owned = self._propose.entries([f"m{match.track_id}" for match in matched])
        entries = [
            entry.from_spotify(match.song.uri)
            for entry, match in zip(owned, matched, strict=True)
        ]
        if existing:
            read = {song.uri for song in songs}
            entries += [
                entry
                for entry in existing.songs
                if entry.spotify_uri is None or (not complete and entry.spotify_uri not in read)
            ]
        unmatched = [
            {
                "uri": match.song.uri,
                "position": position,
                "title": match.song.title,
                "artist": match.song.artist,
                "album": match.song.album,
                "duration_ms": match.song.duration_ms,
                "track_id": match.track_id,
            }
            for position, match in enumerate(found)
            if match.verdict != "matched"
        ]
        count = {v: sum(m.verdict == v for m in found) for v in ("matched", "check", "missing")}
        if existing and _same_songs(existing, entries) and existing.name == name:
            self._store.put(existing.id, {**existing.content(), "unmatched": unmatched})
            return Followed(batch=None, **count)
        batch = self._propose.playlist(
            f"{'Update' if existing else 'Add'} the playlist {name}",
            source,
            existing.id if existing else None,
            name,
            entries,
            spotify_uri=uri,
            unmatched=unmatched,
        )
        return Followed(batch=batch, **count)

    def unmatched(self, playlist_id: str) -> list[Unmatched]:
        rows = self._db.read().execute(
            "SELECT uri, title, artist, album, duration_ms, track_id FROM spotify_unmatched "
            "WHERE playlist_id = ? ORDER BY position",
            (playlist_id,),
        )
        return [Unmatched(**dict(row)) for row in rows]

    def answer(self, playlist_id: str, uri: str, track_id: int | None) -> Batch | None:
        """Remember which song this is, and put it in the playlist if the owner has it."""
        playlist = self._store.get(playlist_id)
        row = (
            self._db.read()
            .execute(
                "SELECT position FROM spotify_unmatched WHERE playlist_id = ? AND uri = ?",
                (playlist_id, uri),
            )
            .fetchone()
        )
        if playlist is None or row is None:
            raise ValueError("That song has already been settled.")
        entry = (
            self._propose.entries([f"m{track_id}"])[0].from_spotify(uri)
            if track_id is not None
            else None
        )
        with self._db.write() as db:
            db.execute(
                "INSERT INTO spotify_choice (uri, track_id) VALUES (?, ?) "
                "ON CONFLICT (uri) DO UPDATE SET track_id = excluded.track_id",
                (uri, track_id),
            )
            if entry is None:
                db.execute("UPDATE spotify_unmatched SET track_id = NULL WHERE uri = ?", (uri,))
                return None
        songs = list(playlist.songs)
        songs.insert(min(row["position"], len(songs)), entry)
        left = [item for item in playlist.content()["unmatched"] if item["uri"] != uri]
        return self._propose.playlist(
            f"Add {entry.title} to {playlist.name}",
            "you",
            playlist_id,
            playlist.name,
            songs,
            unmatched=left,
        )

    def export(self, playlist_id: str, folder: Path) -> Path:
        """Write an M3U8 file that other players can open. Never replaces someone else's."""
        playlist, root = self._store.get(playlist_id), self._library.root()
        if playlist is None:
            raise ValueError("That playlist no longer exists.")
        if root is None or not root.online:
            raise ValueError("Connect the drive with your music first.")
        if not folder.is_absolute() or not folder.is_dir():
            raise ValueError("That folder doesn't exist. Choose another one.")
        paths = {
            row["id"]: (root.path / row["path"], row["duration_ms"])
            for row in self._db.read().execute(
                "SELECT id, path, duration_ms FROM track WHERE missing_since IS NULL"
            )
        }
        lines = ["#EXTM3U", MARK, f"#PLAYLIST:{_one_line(playlist.name)}"]
        for song in playlist.songs:
            if song.track_id not in paths:
                continue  # only on the iPod
            path, duration = paths[song.track_id]
            lines.append(
                f"#EXTINF:{round(duration / 1000)},{_one_line(f'{song.artist} - {song.title}')}"
            )
            same_drive = drive_root(path) == drive_root(folder)
            lines.append(os.path.relpath(path, folder) if same_drive else str(path))
        name = (
            re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", playlist.name).strip(" .")[:120] or "Playlist"
        )
        target, number = folder / f"{name}.m3u8", 2
        while target.exists() and not _is_ours(target):
            target = folder / f"{name} ({number}).m3u8"
            number += 1
        partial = target.with_suffix(".m3u8.tmp")
        partial.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\r\n")
        partial.replace(target)
        return target


def _same_songs(playlist: Playlist, entries: Sequence[Entry]) -> bool:
    return [s.track_id for s in playlist.songs] == [e.track_id for e in entries]


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _is_ours(path: Path) -> bool:
    try:
        with open(path, encoding="utf-8") as file:
            return [file.readline().strip(), file.readline().strip()] == ["#EXTM3U", MARK]
    except (OSError, UnicodeDecodeError):
        return False
