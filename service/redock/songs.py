"""One list of every song, wherever it is: in the library, on the iPod, or both."""

import sqlite3
import threading
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel

from redock.db.database import Database
from redock.matching.text import fold

TagField = Literal[
    "title", "artist", "album", "album_artist", "genre", "year", "track_number", "artwork"
]
ProblemKind = Literal[
    "missing_title",
    "missing_artist",
    "missing_album",
    "missing_album_artist",
    "missing_genre",
    "missing_year",
    "missing_track_number",
    "missing_artwork",
    "split_album",
    "artist_spelling",
    "spacing",
]
SHARED_TITLES = frozenset(
    "greatest hits|the greatest hits|best of|the best of|the very best of|hits|singles|single|"
    "live|unplugged|mtv unplugged|acoustic|demos|covers|remixes|collection|the collection|"
    "essentials|unknown album|unknown".split("|")
)
COMPARED_FIELDS = (
    "title",
    "artist",
    "album",
    "album_artist",
    "genre",
    "year",
    "track_number",
    "disc_number",
)


class Song(BaseModel):
    """A song. `id` starts with `m` for a master file, or `i` if it's only on the iPod."""

    id: str
    in_library: bool
    on_ipod: bool
    title: str
    artist: str
    album: str
    album_artist: str
    composer: str
    genre: str
    year: int
    track_number: int
    disc_number: int
    compilation: bool
    duration_ms: int
    bitrate_kbps: int
    size: int
    format: str
    kind: str
    plays: int
    rating: int
    last_played: int
    """Unix time, as of the last read of the iPod. 0 if it was never played."""
    skips: int
    added: int
    """When the library got it, in Unix time. 0 for songs only on the iPod."""
    has_artwork: bool
    cover: str
    """The same for every song with the same picture. Empty for songs only on the iPod."""
    path: str
    problem: str | None
    missing: list[TagField]


class FieldDifference(BaseModel):
    field: str
    library: str
    ipod: str


class SongDifference(BaseModel):
    song_id: str
    fields: list[FieldDifference]


class Comparison(BaseModel):
    """How the library and the iPod differ, as of the last scan and the last read."""

    matched: int
    only_in_library: list[str]
    only_on_ipod: list[str]
    different: list[SongDifference]


class TagProblem(BaseModel):
    kind: ProblemKind
    subject: str
    """What the songs have in common: an album or artist name. Empty for missing tags."""
    values: list[str]
    """The competing spellings or album artists, most used first."""
    song_ids: list[str]


_LIBRARY = """
    SELECT 'm' || t.id AS id, 1 AS in_library, d.track_id IS NOT NULL AS on_ipod,
        t.title, t.artist, t.album, t.album_artist, t.composer, t.genre, t.year,
        t.track_number, t.disc_number, t.compilation, t.duration_ms, t.bitrate_kbps, t.size,
        t.format, 'music' AS kind,
        coalesce(d.plays, 0) AS plays, coalesce(d.rating, 0) AS rating,
        coalesce(d.last_played, 0) AS last_played, coalesce(d.skips, 0) AS skips,
        CASE WHEN t.added > 0 THEN t.added ELSE t.mtime_ns / 1000000000 END AS added,
        t.artwork_hash <> '' AS has_artwork, t.artwork_hash AS cover,
        t.path, t.problem, t.supported
    FROM track t
    LEFT JOIN track_link l ON l.track_id = t.id AND l.device_id = :device
    LEFT JOIN device_track d ON d.device_id = l.device_id AND d.track_id = l.device_track_id
    WHERE t.missing_since IS NULL
"""
_IPOD_ONLY = """
    SELECT 'i' || d.track_id AS id, 0 AS in_library, 1 AS on_ipod,
        d.title, d.artist, d.album, d.album_artist, d.composer, d.genre, d.year,
        d.track_number, d.disc_number, d.compilation, d.duration_ms, d.bitrate_kbps, d.size,
        '' AS format, d.kind, d.plays, d.rating,
        d.last_played, d.skips, 0 AS added, d.has_artwork, '' AS cover, d.location AS path,
        NULL AS problem, 1 AS supported
    FROM device_track d
    LEFT JOIN track_link l ON l.device_id = d.device_id AND l.device_track_id = d.track_id
    WHERE d.device_id = :device AND l.track_id IS NULL
"""


class Songs:
    def __init__(self, database: Database) -> None:
        self._db = database
        self._listing = threading.Lock()
        self._listed: tuple[int, list[Song]] | None = None

    def device_id(self) -> str:
        """The iPod that was read last. Redock is made for one."""
        row = (
            self._db.read()
            .execute("SELECT id FROM device ORDER BY last_read DESC LIMIT 1")
            .fetchone()
        )
        return "" if row is None else str(row["id"])

    def links(self) -> dict[int, int]:
        """Each linked iPod song and its library song."""
        rows = self._db.read().execute(
            "SELECT device_track_id, track_id FROM track_link WHERE device_id = ?",
            (self.device_id(),),
        )
        return {row["device_track_id"]: row["track_id"] for row in rows}

    def all(self) -> list[Song]:
        """Every song. Made again only after something was written, since most of what the
        interface and Claude ask for starts from this list. Treat the songs as read-only."""
        # Whoever asks at the same time waits for the one list, instead of each making it.
        with self._listing:
            # Read first: a write in between then only means making the list once more.
            revision = self._db.revision
            if self._listed is None or self._listed[0] != revision:
                rows = self._db.read().execute(
                    f"{_LIBRARY} UNION ALL {_IPOD_ONLY}", {"device": self.device_id()}
                )
                self._listed = revision, [_song(row) for row in rows]
            return list(self._listed[1])

    def compare(self) -> Comparison:
        device = self.device_id()
        songs = self.all()
        different: list[SongDifference] = []
        if device:
            columns = ", ".join(f"t.{f} AS m_{f}, d.{f} AS d_{f}" for f in COMPARED_FIELDS)
            rows = self._db.read().execute(
                f"SELECT t.id, {columns} FROM track_link l "
                "JOIN track t ON t.id = l.track_id AND t.missing_since IS NULL "
                "JOIN device_track d "
                "ON d.device_id = l.device_id AND d.track_id = l.device_track_id "
                "WHERE l.device_id = ? ORDER BY t.id",
                (device,),
            )
            for row in rows:
                fields = [
                    FieldDifference(
                        field=f, library=str(row[f"m_{f}"] or ""), ipod=str(row[f"d_{f}"] or "")
                    )
                    for f in COMPARED_FIELDS
                    if (row[f"m_{f}"] or "") != (row[f"d_{f}"] or "")
                ]
                if fields:
                    different.append(SongDifference(song_id=f"m{row['id']}", fields=fields))
        return Comparison(
            matched=sum(s.in_library and s.on_ipod for s in songs),
            only_in_library=[s.id for s in songs if not s.on_ipod],
            only_on_ipod=[s.id for s in songs if not s.in_library],
            different=different,
        )


def _song(row: sqlite3.Row) -> Song:
    values = dict(row)
    # A file Redock can't read has no tags to be missing.
    checked = values.pop("supported") and values["problem"] is None and row["kind"] == "music"
    return Song(**values, missing=_missing(row) if checked else [])


def _missing(row: sqlite3.Row) -> list[TagField]:
    fields: list[TagField] = [
        "title",
        "artist",
        "album",
        "album_artist",
        "genre",
        "year",
        "track_number",
    ]
    missing: list[TagField] = [f for f in fields if not row[f]]
    if not row["has_artwork"]:
        missing.append("artwork")
    return missing


def search(songs: Iterable[Song], query: str) -> list[Song]:
    """Songs containing every word of the query somewhere in their names."""
    wanted = fold(query).split()
    if not wanted:
        return list(songs)  # also those without any names
    return [
        song
        for song in songs
        if (text := fold(f"{song.title} {song.artist} {song.album} {song.album_artist}"))
        and all(word in text for word in wanted)
    ]


def tag_problems(songs: Sequence[Song]) -> list[TagProblem]:
    """Problems in the master library. The iPod gets its tags from there."""
    library = [song for song in songs if song.in_library and song.problem is None]
    problems: list[TagProblem] = []

    missing: dict[str, list[str]] = defaultdict(list)
    for song in library:
        for name in song.missing:
            missing[name].append(song.id)
    kinds: list[tuple[TagField, ProblemKind]] = [
        ("title", "missing_title"),
        ("artist", "missing_artist"),
        ("album", "missing_album"),
        ("album_artist", "missing_album_artist"),
        ("genre", "missing_genre"),
        ("year", "missing_year"),
        ("track_number", "missing_track_number"),
        ("artwork", "missing_artwork"),
    ]
    for name, kind in kinds:
        if missing[name]:
            problems.append(
                TagProblem(kind=kind, subject="", values=[], song_ids=missing[name])
            )

    # One album title with several album artists shows on the iPod as several albums.
    albums: dict[str, list[Song]] = defaultdict(list)
    for song in library:
        if song.album:
            albums[fold(song.album)].append(song)
    for group in albums.values():
        names = _most_used(song.album_artist or song.artist for song in group)
        if len(names) > 1 and _is_one_album(group):
            problems.append(
                TagProblem(
                    kind="split_album",
                    subject=group[0].album,
                    values=names,
                    song_ids=[song.id for song in group],
                )
            )

    spellings: dict[str, list[Song]] = defaultdict(list)
    for song in library:
        if song.artist:
            spellings[fold(song.artist)].append(song)
    for group in spellings.values():
        names = _most_used(song.artist for song in group)
        if len(names) > 1:
            problems.append(
                TagProblem(
                    kind="artist_spelling",
                    subject=names[0],
                    values=names,
                    song_ids=[song.id for song in group],
                )
            )

    untidy = [
        song.id
        for song in library
        if any(
            text != " ".join(text.split())
            for text in (song.title, song.artist, song.album, song.album_artist, song.genre)
        )
    ]
    if untidy:
        problems.append(TagProblem(kind="spacing", subject="", values=[], song_ids=untidy))
    return problems


def _is_one_album(songs: Sequence[Song]) -> bool:
    """Whether songs with one album title really belong together.

    Nearly always. The exceptions are titles that many artists use, which only count when
    two of the artists share a cover.
    """
    if fold(songs[0].album) not in SHARED_TITLES:
        return True
    artists_by_cover: dict[str, set[str]] = defaultdict(set)
    for song in songs:
        artists_by_cover[song.cover].add(song.album_artist or song.artist)
    return any(cover and len(names) > 1 for cover, names in artists_by_cover.items())


def _most_used(names: Iterable[str]) -> list[str]:
    counts: dict[str, int] = defaultdict(int)
    for name in names:
        counts[name] += 1
    return sorted(counts, key=lambda name: (-counts[name], name))
