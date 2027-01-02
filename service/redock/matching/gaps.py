"""Songs of a list that aren't in the library, by artist and album."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from redock.matching.text import artists, fold
from redock.songs import SHARED_TITLES
from redock.spotify.matching import SpotifySong

VARIOUS = "Various artists"


@dataclass(slots=True)
class MissingAlbum:
    name: str
    """Empty for songs whose album isn't known."""
    songs: list[SpotifySong] = field(default_factory=list)

    @property
    def artist(self) -> str:
        """Whoever is on every song. Guests on some of them don't make it another album."""
        names = [song.artist for song in self.songs]
        if len(set(map(fold, names))) == 1:
            return names[0]
        everywhere = frozenset.intersection(*(artists(name) for name in names))
        return min(names, key=len) if everywhere else VARIOUS


def without_repeats(songs: Iterable[SpotifySong]) -> list[SpotifySong]:
    """Each song once, as when the lists of several playlists are put together."""
    first: dict[tuple[str, str, str], SpotifySong] = {}
    for song in songs:
        first.setdefault((fold(song.title), fold(song.artist), fold(song.album)), song)
    return list(first.values())


def by_artist(songs: Sequence[SpotifySong]) -> list[tuple[str, list[MissingAlbum]]]:
    """The most songs first, both among artists and among the albums of one."""
    by_name: dict[str, list[MissingAlbum]] = defaultdict(list)
    for song in songs:
        name = fold(song.album)
        # A soundtrack has a singer per song and is still one album. "Greatest Hits" isn't.
        one_album = bool(name) and name not in SHARED_TITLES
        for album in by_name[name]:
            if one_album or artists(album.songs[0].artist) & artists(song.artist):
                album.songs.append(song)
                break
        else:
            by_name[name].append(MissingAlbum(song.album, [song]))

    groups: dict[str, list[MissingAlbum]] = defaultdict(list)
    for albums in by_name.values():
        for album in albums:
            groups[fold(album.artist)].append(album)
    for albums in groups.values():
        albums.sort(key=lambda album: (-len(album.songs), fold(album.name)))
    return sorted(
        ((albums[0].artist, albums) for albums in groups.values()),
        key=lambda group: (-sum(len(album.songs) for album in group[1]), fold(group[0])),
    )
