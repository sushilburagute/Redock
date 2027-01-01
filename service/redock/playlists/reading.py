"""Reads playlist files from other programs. The text comes from anywhere, so nothing in it
is trusted: paths are only compared with the library's own, and never opened."""

import csv
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from redock.matching.text import artists, base_title, version

MAX_SONGS = 10_000
_NUMBER = re.compile(r"^\s*\d{1,3}\s*[-.]?\s+")
_COLUMNS = {
    "title": ("track name", "title", "name", "song", "track"),
    "artist": ("artist name(s)", "artist name", "artist", "artists"),
    "album": ("album name", "album"),
    "length": ("duration (ms)", "track duration (ms)", "duration_ms", "time", "duration"),
    "path": ("location", "path", "file"),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class ListedSong:
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int = 0
    path: str = ""


def read_playlist(filename: str, text: str) -> tuple[str, list[ListedSong]]:
    """The playlist's name and its songs, in order."""
    name, _, kind = filename.replace("\\", "/").split("/")[-1].rpartition(".")
    text = text.removeprefix("\ufeff")
    match kind.casefold():
        case "m3u" | "m3u8":
            inside, songs = _m3u(text)
        case "pls":
            inside, songs = "", _pls(text)
        case "csv" | "txt" | "tsv":
            inside, songs = "", _table(text)
        case _:
            raise ValueError("Choose an M3U8, M3U, PLS, CSV or TXT playlist file.")
    if not songs:
        raise ValueError("There are no songs in that file.")
    if len(songs) > MAX_SONGS:
        raise ValueError(f"That playlist has more than {MAX_SONGS:,} songs.")
    return inside or name or "Playlist", [_named(song) for song in songs]


def same_song(song: ListedSong, title: str, artist: str) -> bool:
    """Whether the names alone say it's the same recording."""

    def performance(text: str) -> frozenset[str]:
        return version(text) - {"remastered"}

    return (
        base_title(song.title) == base_title(title)
        and performance(song.title) == performance(title)
        and bool(artists(song.artist) & artists(artist))
    )


def same_path(wanted: Sequence[str], library: Mapping[int, str]) -> list[int | None]:
    """The library file each path means, even if the music has moved to another drive.

    Compares from the file name back towards the drive. A file name that several songs
    share needs as many folders as it takes to tell them apart.
    """
    by_name: dict[str, list[tuple[int, list[str]]]] = defaultdict(list)
    for track_id, path in library.items():
        parts = _parts(path)
        by_name[parts[0]].append((track_id, parts))

    def find(path: str) -> int | None:
        parts = _parts(path)
        if not path or not parts:
            return None
        scored = sorted(
            ((_shared(parts, known), track_id) for track_id, known in by_name[parts[0]]),
            reverse=True,
        )
        if not scored or (len(scored) > 1 and scored[0][0] == scored[1][0]):
            return None
        # "01 Intro.mp3" alone proves little, unless the file gives no folder to check.
        if scored[0][0] == 1 and len([p for p in parts if p not in ("", ".", "..")]) > 1:
            return None
        return scored[0][1]

    return [find(path) for path in wanted]


def _parts(path: str) -> list[str]:
    plain = unicodedata.normalize("NFC", path.replace("\\", "/")).casefold()
    return plain.split("/")[::-1]


def _shared(one: list[str], other: list[str]) -> int:
    count = 0
    for a, b in zip(one, other, strict=False):
        if a != b:
            break
        count += 1
    return count


def _m3u(text: str) -> tuple[str, list[ListedSong]]:
    name, details, songs = "", ListedSong(), []
    for line in map(str.strip, text.splitlines()):
        if line.startswith("#PLAYLIST:"):
            name = line.removeprefix("#PLAYLIST:").strip()
        elif line.startswith("#EXTINF:"):
            length, _, shown = line.removeprefix("#EXTINF:").partition(",")
            artist, dash, title = shown.partition(" - ")
            details = ListedSong(
                title=title if dash else shown,
                artist=artist if dash else "",
                duration_ms=_milliseconds(length.split(" ")[0], seconds=True),
            )
        elif line and not line.startswith("#"):
            songs.append(replace(details, path=line))
            details = ListedSong()
    return name, songs


def _pls(text: str) -> list[ListedSong]:
    found: dict[int, dict[str, str]] = defaultdict(dict)
    for line in text.splitlines():
        if entry := re.match(r"\s*(File|Title|Length)(\d{1,6})\s*=(.*)", line, re.I):
            found[int(entry[2])][entry[1].casefold()] = entry[3].strip()
    songs = []
    for _, entry_of in sorted(found.items()):
        artist, dash, title = entry_of.get("title", "").partition(" - ")
        songs.append(
            ListedSong(
                title=title if dash else artist,
                artist=artist if dash else "",
                duration_ms=_milliseconds(entry_of.get("length", ""), seconds=True),
                path=entry_of.get("file", ""),
            )
        )
    return songs


def _table(text: str) -> list[ListedSong]:
    """A table with a heading row: Spotify exports as CSV, and iTunes as tabs."""
    lines = text.splitlines()
    if not lines:
        return []
    tabs = "\t" in lines[0]
    semicolons = lines[0].count(";") > lines[0].count(",")
    try:
        rows = list(csv.reader(lines, delimiter="\t" if tabs else ";" if semicolons else ","))
    except csv.Error as error:
        raise ValueError("That file couldn't be read as a list of songs.") from error
    heads = [head.strip().casefold() for head in rows[0]]
    at = {
        field: next((heads.index(name) for name in names if name in heads), None)
        for field, names in _COLUMNS.items()
    }
    if at["title"] is None:
        raise ValueError("That file has no column for song titles, such as “Track name”.")
    length = at["length"]
    seconds = length is not None and "ms" not in heads[length]

    def cell(row: list[str], field: str) -> str:
        place = at[field]
        return row[place].strip() if place is not None and place < len(row) else ""

    return [
        ListedSong(
            title=cell(row, "title"),
            artist=cell(row, "artist"),
            album=cell(row, "album"),
            duration_ms=_milliseconds(cell(row, "length"), seconds=seconds),
            path=cell(row, "path"),
        )
        for row in rows[1:]
        if cell(row, "title")
    ]


def _milliseconds(text: str, *, seconds: bool) -> int:
    """From 185, 185.2, 3:05 or 185000. 0 when it isn't known."""
    try:
        total = 0.0
        for part in text.split(":"):
            total = total * 60 + float(part)
        return max(0, int(total * (1000 if seconds or ":" in text else 1)))
    except (ValueError, OverflowError):
        return 0


def _named(song: ListedSong) -> ListedSong:
    """A plain list of files still says something: "Artist/Album/01 Title.mp3"."""
    if song.title:
        return song
    parts = song.path.replace("\\", "/").split("/")
    stem = _NUMBER.sub("", parts[-1].rpartition(".")[0] or parts[-1])
    folder = parts[-3] if len(parts) > 2 else ""
    return replace(song, title=stem, artist=song.artist or folder)
