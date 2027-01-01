"""Decides which library song a Spotify song is, and admits when it isn't sure."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from redock.matching.text import artists, base_title, version, words

SAME_LENGTH_MS = 3_000
Verdict = Literal["matched", "check", "missing"]


@dataclass(frozen=True, slots=True, kw_only=True)
class SpotifySong:
    uri: str
    title: str
    artist: str
    album: str = ""
    duration_ms: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class OwnedSong:
    track_id: int
    title: str
    artist: str
    album: str
    duration_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Match:
    song: SpotifySong
    verdict: Verdict
    track_id: int | None = None
    why: str = ""
    """What to look at, when the verdict is "check"."""


def match_songs(
    wanted: Iterable[SpotifySong],
    owned: Sequence[OwnedSong],
    choices: Mapping[str, int | None],
) -> list[Match]:
    """`choices` holds the owner's earlier answers by URI, which always win."""
    by_title: dict[str, list[OwnedSong]] = defaultdict(list)
    for song in owned:
        if song.title:
            by_title[base_title(song.title)].append(song)
    have = {song.track_id for song in owned}

    def decide(song: SpotifySong) -> Match:
        if song.uri in choices:
            chosen = choices[song.uri]
            if chosen is None:
                return Match(song=song, verdict="missing")
            if chosen in have:
                return Match(song=song, verdict="matched", track_id=chosen)
        names = artists(song.artist)
        same_name = by_title.get(base_title(song.title), [])
        by_artist = [one for one in same_name if artists(one.artist) & names]

        def closeness(one: OwnedSong) -> tuple[bool, bool, int]:
            return (
                _version(one.title) != _version(song.title),
                words(one.album) != words(song.album),
                abs(one.duration_ms - song.duration_ms),
            )

        for one in sorted(by_artist, key=closeness):
            if _version(one.title) == _version(song.title) and _same_length(one, song):
                return Match(song=song, verdict="matched", track_id=one.track_id)
        if by_artist:
            best = min(by_artist, key=closeness)
            if _version(best.title) != _version(song.title):
                why = "You have another version of this song."
            elif not song.duration_ms:
                why = "Spotify's length for this song isn't known."
            else:
                why = "Your copy has a different length."
            return Match(song=song, verdict="check", track_id=best.track_id, why=why)
        # Film songs are often credited to the composer on one side and the singer on the other.
        close = [one for one in same_name if _same_length(one, song)]
        if close:
            best = min(close, key=closeness)
            why = "The name and length match, but the artist doesn't."
            return Match(song=song, verdict="check", track_id=best.track_id, why=why)
        return Match(song=song, verdict="missing")

    return [decide(song) for song in wanted]


def _version(title: str) -> frozenset[str]:
    # A remaster is the same performance, so for a playlist it is the same song.
    return version(title) - {"remastered"}


def _same_length(one: OwnedSong, song: SpotifySong) -> bool:
    return song.duration_ms > 0 and abs(one.duration_ms - song.duration_ms) <= SAME_LENGTH_MS
