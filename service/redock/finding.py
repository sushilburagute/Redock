"""Chooses songs by what they have in common, for searching and for editing many at once."""

from collections.abc import Callable, Iterable
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from redock.library.audio import LISTED_ONLY
from redock.matching.text import fold
from redock.songs import Song, TagField, search

Where = Literal["anywhere", "both", "only_library", "only_ipod"]
Sort = Literal[
    "artist",
    "title",
    "most_played",
    "least_played",
    "rating",
    "shortest",
    "longest",
    "newest",
    "oldest",
]
PLACES = {"both": "both", "only_library": "library", "only_ipod": "ipod"}
NAMES = ("artist", "album", "album_artist", "genre")


class SongFilter(BaseModel):
    """Which songs. A song has to fit everything that's given."""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(description="Words in the title, artist or album.")] = ""
    artist: str = ""
    album: str = ""
    album_artist: str = ""
    genre: str = ""
    albums: Annotated[
        list[str],
        Field(max_length=200, description="Any of these albums, by their full names."),
    ] = []
    exact: Annotated[
        bool,
        Field(
            description="artist, album, album_artist and genre have to match in full. "
            "False also finds them as part of a longer name."
        ),
    ] = True
    where: Where = "anywhere"
    missing: Annotated[
        TagField | Literal[""], Field(description="Only songs missing this.")
    ] = ""
    folder: Annotated[
        str,
        Field(description='A folder inside the music folder, like "Loose songs" or "A/B".'),
    ] = ""
    min_seconds: Annotated[float | None, Field(ge=0)] = None
    max_seconds: Annotated[float | None, Field(ge=0)] = None
    added_after: Annotated[date | None, Field(description="On or after this day.")] = None
    added_before: Annotated[date | None, Field(description="On or before this day.")] = None

    def chooses(self) -> bool:
        """Whether it says anything about which songs, instead of meaning all of them."""
        return bool(
            any(fold(getattr(self, name)) for name in ("query", *NAMES))
            or any(map(fold, self.albums))
            or self.where != "anywhere"
            or self.missing
            or _parts(self.folder)
            or self.min_seconds
            or self.max_seconds is not None
            or self.added_after
            or self.added_before
        )

    def find(self, songs: Iterable[Song]) -> list[Song]:
        found = search(songs, self.query)
        for name in NAMES:
            if wanted := fold(getattr(self, name)):
                found = [
                    song
                    for song in found
                    if wanted == (has := fold(getattr(song, name)))
                    or (not self.exact and wanted in has)
                ]
        if self.albums:
            albums = {name for album in self.albums if (name := fold(album))}
            found = [song for song in found if fold(song.album) in albums]
        if self.where != "anywhere":
            found = [song for song in found if place(song) == PLACES[self.where]]
        if self.missing:
            found = [song for song in found if self.missing in song.missing]
        if folder := _parts(self.folder):
            found = [song for song in found if song.in_library and _inside(song.path, folder)]
        if self.min_seconds is not None:
            found = [song for song in found if song.duration_ms >= self.min_seconds * 1000]
        if self.max_seconds is not None:
            found = [song for song in found if song.duration_ms <= self.max_seconds * 1000]
        if self.added_after or self.added_before:
            first, last = self.added_after or date.min, self.added_before or date.max
            found = [song for song in found if (day := added_on(song)) and first <= day <= last]
        return found


def place(song: Song) -> str:
    if song.in_library and song.on_ipod:
        return "both"
    return "library" if song.in_library else "ipod"


def added_on(song: Song) -> date | None:
    """The day the library got it. None for songs only on the iPod."""
    return day(song.added)


def day(unix_seconds: int) -> date | None:
    try:
        return date.fromtimestamp(unix_seconds) if unix_seconds > 0 else None
    except (OSError, OverflowError, ValueError):
        return None  # a file can claim to be from any year


def can_be_edited(song: Song) -> bool:
    return (
        song.kind == "music"
        and song.problem is None
        and song.format not in LISTED_ONLY.values()
    )


def in_order(songs: Iterable[Song], sort: Sort) -> list[Song]:
    by_name = sorted(
        songs,
        key=lambda s: (
            fold(s.album_artist or s.artist),
            fold(s.album),
            s.disc_number,
            s.track_number,
            fold(s.title),
        ),
    )
    keys: dict[str, Callable[[Song], Any]] = {
        "title": lambda s: fold(s.title),
        "most_played": lambda s: -s.plays,
        "least_played": lambda s: s.plays,
        "rating": lambda s: -s.rating,
        "shortest": lambda s: s.duration_ms,
        "longest": lambda s: -s.duration_ms,
        "newest": lambda s: -s.added,
        # Songs only on the iPod have no date, so they go last either way.
        "oldest": lambda s: (s.added == 0, s.added),
    }
    return sorted(by_name, key=keys[sort]) if sort in keys else by_name


def _parts(folder: str) -> list[str]:
    return [name for part in folder.replace("\\", "/").split("/") if (name := fold(part))]


def _inside(path: str, folder: list[str]) -> bool:
    """Whether these folders, one inside the other, are anywhere above the file."""
    above = _parts(path)[:-1]
    return any(
        above[start : start + len(folder)] == folder
        for start in range(len(above) - len(folder) + 1)
    )
