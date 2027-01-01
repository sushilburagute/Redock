"""Groups songs that may be copies of each other.

Limits match the owner's `add_music.py`: under 1% different is the same recording, under
12% is similar. Different versions of a song are never called the same recording.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from redock.matching.fingerprint import Fingerprint, similar_pairs
from redock.matching.text import artists, base_title, version

SAME_RECORDING = 0.01
SIMILAR = 0.12
LENGTH_TOLERANCE_MS = 3_000

GroupKind = Literal["same_recording", "similar_audio", "same_title"]


@dataclass(frozen=True, slots=True)
class Candidate:
    id: int
    title: str
    artist: str
    duration_ms: int
    audio_hash: str


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    kind: GroupKind
    song_ids: tuple[int, ...]


def find_duplicates(
    songs: Iterable[Candidate], fingerprints: Mapping[int, Fingerprint]
) -> list[DuplicateGroup]:
    by_id = {song.id: song for song in songs}
    same: list[tuple[int, int]] = []
    similar: list[tuple[int, int]] = []

    by_hash: dict[str, list[int]] = defaultdict(list)
    for song in by_id.values():
        if song.audio_hash:
            by_hash[song.audio_hash].append(song.id)
    # Identical audio is the same recording whatever its tags claim.
    for ids in by_hash.values():
        same += [(ids[0], other) for other in ids[1:]]

    usable = {song: value for song, value in fingerprints.items() if song in by_id}
    for a, b, different in similar_pairs(usable, SIMILAR):
        one, two = by_id[a], by_id[b]
        alike = (
            different < SAME_RECORDING
            and abs(one.duration_ms - two.duration_ms) <= LENGTH_TOLERANCE_MS
            and version(one.title) == version(two.title)
        )
        (same if alike else similar).append((a, b))

    titles: list[tuple[int, int]] = []
    by_title: dict[str, list[tuple[int, frozenset[str]]]] = defaultdict(list)
    for song in by_id.values():
        if song.title:
            by_title[base_title(song.title)].append((song.id, artists(song.artist)))
    for named in by_title.values():
        for index, (one_id, one_artists) in enumerate(named):
            titles += [
                (one_id, two_id)
                for two_id, two_artists in named[index + 1 :]
                if one_artists & two_artists
            ]

    groups: list[DuplicateGroup] = []
    # For each closer kind: which group a song is in.
    shown: list[dict[int, int]] = []
    kinds: list[tuple[GroupKind, list[tuple[int, int]]]] = [
        ("same_recording", same),
        ("similar_audio", similar),
        ("same_title", titles),
    ]
    for kind, pairs in kinds:
        # A pair already shown as a closer match isn't repeated as a looser one.
        fresh = [
            (a, b)
            for a, b in pairs
            if not any(a in group_of and group_of[a] == group_of.get(b) for group_of in shown)
        ]
        found = _connected(fresh)
        groups += [DuplicateGroup(kind, tuple(sorted(ids))) for ids in found]
        shown.append({song: number for number, ids in enumerate(found) for song in ids})
    return groups


def _connected(pairs: Iterable[tuple[int, int]]) -> list[set[int]]:
    parent: dict[int, int] = {}

    def find(item: int) -> int:
        parent.setdefault(item, item)
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    for a, b in pairs:
        parent[find(a)] = find(b)
    groups: dict[int, set[int]] = defaultdict(set)
    for item in parent:
        groups[find(item)].add(item)
    return sorted(groups.values(), key=min)
