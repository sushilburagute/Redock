"""Finds a song that sounds the same, with the same rules as the owner's `add_music.py`."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from redock.matching.duplicates import SAME_RECORDING, SIMILAR
from redock.matching.fingerprint import MIN_VOTES, Fingerprint

MIN_LENGTH = 60
"""Values needed to compare by sound: about 10 seconds. Shorter songs compare by tags."""
MAX_HITS = 60
"""A value found in more places than this is silence or a drone, and says nothing."""
TRIED = 20
LENGTH_TOLERANCE_MS = 2_000


@dataclass(frozen=True, slots=True)
class Sound:
    title: str
    artist: str
    duration_ms: int
    fingerprint: Fingerprint


class Matcher:
    """Compares songs with those that are `known` or have been accepted since.

    Every song is indexed once, up front. Ones not yet accepted are left out of results.
    """

    def __init__(self, songs: Sequence[Sound], known: int) -> None:
        self._songs = songs
        self._active = np.arange(len(songs)) < known
        lengths = [len(song.fingerprint) for song in songs]
        values = np.concatenate(
            [np.empty(0, np.uint32), *(song.fingerprint for song in songs)]
        ).astype(np.uint32)
        owners = np.repeat(np.arange(len(songs)), lengths)
        places = np.concatenate([np.empty(0, np.int64), *(np.arange(n) for n in lengths)])
        # Stable, so that equally good matches are tried in the order the songs were given.
        order = np.argsort(values, kind="stable")
        self._values, self._owners = values[order], owners[order]
        self._places = places[order].astype(np.int64)
        self._count()

    def _count(self) -> None:
        active = self._active[self._owners]
        self._active_before = np.concatenate([[0], np.cumsum(active)])

    def accept(self, index: int) -> None:
        self._active[index] = True
        self._count()

    def find(self, song: Sound) -> tuple[Literal["duplicate", "similar"], int] | None:
        """The best match and its index, or None."""
        mine = song.fingerprint
        if len(mine) < MIN_LENGTH:
            return self._find_by_tags(song)
        best: tuple[float, int] | None = None
        for index, shift in self._alignments(mine):
            theirs = self._songs[index].fingerprint
            start, end = max(0, -shift), min(len(mine), len(theirs) - shift)
            if end - start < MIN_LENGTH:
                continue
            different = mine[start:end] ^ theirs[start + shift : end + shift]
            share = float(np.bitwise_count(different).sum()) / (32 * (end - start))
            if share < SIMILAR and (best is None or share < best[0]):
                best = share, index
        if best is None:
            return None
        share, index = best
        same = share < SAME_RECORDING and self._close(song, self._songs[index])
        return ("duplicate" if same else "similar"), index

    def _alignments(self, mine: Fingerprint) -> list[tuple[int, int]]:
        """Which songs to compare, and how far to move them, most promising first."""
        low = np.searchsorted(self._values, mine, "left")
        high = np.searchsorted(self._values, mine, "right")
        hits = self._active_before[high] - self._active_before[low]
        owners, shifts = [], []
        for place in np.flatnonzero((hits > 0) & (hits <= MAX_HITS)):
            found = slice(low[place], high[place])
            active = self._active[self._owners[found]]
            owners.append(self._owners[found][active])
            shifts.append(self._places[found][active] - place)
        if not owners:
            return []
        pairs = np.stack([np.concatenate(owners), np.concatenate(shifts)], axis=1)
        unique, first, votes = np.unique(pairs, axis=0, return_index=True, return_counts=True)
        order = np.lexsort((first, -votes))[:TRIED]
        return [(int(unique[i][0]), int(unique[i][1])) for i in order if votes[i] >= MIN_VOTES]

    def _find_by_tags(self, song: Sound) -> tuple[Literal["duplicate"], int] | None:
        wanted = _plain(song.title), _plain(song.artist)
        for index in map(int, np.flatnonzero(self._active)):
            other = self._songs[index]
            if (_plain(other.title), _plain(other.artist)) == wanted and self._close(
                song, other
            ):
                return "duplicate", index
        return None

    @staticmethod
    def _close(one: Sound, other: Sound) -> bool:
        return abs(one.duration_ms - other.duration_ms) < LENGTH_TOLERANCE_MS


def _plain(text: str) -> str:
    # Like the script, this also drops Hindi vowel signs.
    return re.sub(r"[\W_]+", "", text.lower())
