"""Pairs each song on the iPod with its master file."""

from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass

from redock.matching.text import fold, words

LENGTH_TOLERANCE_MS = 2_000


@dataclass(frozen=True, slots=True)
class Song:
    id: int
    title: str
    artist: str
    album: str
    duration_ms: int
    size: int


def link(device: Iterable[Song], library: Iterable[Song]) -> dict[int, int]:
    """Map iPod song IDs to library song IDs, one to one.

    Each pass is looser than the last and only sees what earlier passes left. Two songs
    that could equally well be the same one are still paired, because copies of one song
    really do appear twice on both sides. A file of exactly the same size comes first: songs
    are copied to the iPod as they are, so that is nearly proof. Then the closest length.
    """
    links: dict[int, int] = {}
    left_device = {song.id: song for song in device}
    left_library = {song.id: song for song in library}
    passes: list[Callable[[Song], Hashable | None]] = [
        lambda s: (fold(s.title), fold(s.artist), fold(s.album)) if s.title else None,
        lambda s: (fold(s.title), fold(s.artist)) if s.title and s.artist else None,
        lambda s: (words(s.title), words(s.album)) if s.title and s.album else None,
    ]
    for key in passes:
        groups: dict[Hashable, list[Song]] = defaultdict(list)
        for song in left_library.values():
            if (k := key(song)) is not None:
                groups[k].append(song)
        pairs = sorted(
            (d.size != m.size, abs(d.duration_ms - m.duration_ms), d.id, m.id)
            for d in left_device.values()
            if (k := key(d)) is not None
            for m in groups.get(k, ())
            if abs(d.duration_ms - m.duration_ms) <= LENGTH_TOLERANCE_MS
        )
        for _, _, device_id, library_id in pairs:
            if device_id in left_device and library_id in left_library:
                links[device_id] = library_id
                del left_device[device_id], left_library[library_id]
    return links
