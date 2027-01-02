"""The library's albums as the iPod would list them, and which may belong together."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from redock.matching.text import album_root, artists, fold
from redock.songs import SHARED_TITLES, Song

Compilation = Literal["yes", "no", "mixed"]


@dataclass(slots=True, kw_only=True)
class Album:
    name: str
    """The spelling most of its songs use."""
    album_artist: str
    spellings: list[str]
    """Every way the name is written, when there is more than one."""
    songs: list[Song]
    compilation: Compilation
    similar: list["Album"] = field(default_factory=list)
    """Albums that may be the same one under another name or album artist."""


def list_albums(songs: Iterable[Song]) -> list[Album]:
    """Library songs by album and album artist, in the order of those names."""
    groups: dict[tuple[str, str], list[Song]] = defaultdict(list)
    for song in songs:
        if song.in_library and song.problem is None and fold(song.album):
            groups[fold(song.album_artist), fold(song.album)].append(song)
    albums = [_album(groups[key]) for key in sorted(groups)]

    families: dict[str, list[Album]] = defaultdict(list)
    for album in albums:
        families[album_root(album.name)].append(album)
    for root, family in families.items():
        if len(family) == 1:
            continue
        names = [_artists(album) for album in family]
        for album, mine in zip(family, names, strict=True):
            album.similar = [
                other
                for other, theirs in zip(family, names, strict=True)
                # Many artists have a "Greatest Hits". Those need an artist in common too.
                if other is not album and (root not in SHARED_TITLES or mine & theirs)
            ]
    return albums


def _album(songs: Sequence[Song]) -> Album:
    names = [name for name, _ in Counter(song.album for song in songs).most_common()]
    flags = {song.compilation for song in songs}
    return Album(
        name=names[0],
        album_artist=Counter(song.album_artist for song in songs).most_common(1)[0][0],
        spellings=names if len(names) > 1 else [],
        songs=list(songs),
        compilation="mixed" if len(flags) > 1 else "yes" if True in flags else "no",
    )


def _artists(album: Album) -> frozenset[str]:
    return artists(album.album_artist).union(*(artists(song.artist) for song in album.songs))
