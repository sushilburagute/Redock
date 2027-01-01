import numpy as np
import pytest

from redock.matching.duplicates import Candidate, find_duplicates
from redock.matching.fingerprint import Fingerprint, similar_pairs
from redock.matching.linking import Song, link
from redock.matching.text import artists, base_title, fold, version, words


def noisy(source: Fingerprint, share: float, seed: int) -> Fingerprint:
    """The same fingerprint with a share of its bits flipped."""
    rng = np.random.default_rng(seed)
    flips = rng.random((len(source), 32)) < share
    return source ^ np.packbits(flips, axis=1).view(np.uint32).ravel()


def sound(seed: int, length: int = 900) -> Fingerprint:
    return np.random.default_rng(seed).integers(0, 2**32, length, dtype=np.uint32)


def test_fold_ignores_accents_but_keeps_hindi_vowels() -> None:
    assert fold("  Beyoncé’s   Halo ") == "beyonce's halo"
    assert fold("दिल") != fold("दल")
    assert words("दिल से") == "दिल से"
    assert words("Don't Stop!") == "dont stop"


@pytest.mark.parametrize(
    ("title", "base", "found"),
    [
        ("Forever (Live)", "forever", {"live"}),
        ("Live Forever", "live forever", set()),
        ("Halo - Remastered 2011", "halo", {"remastered"}),
        ("Halo [2011 Remaster]", "halo", {"remastered"}),
        ('Tum Hi Ho (From "Aashiqui 2")', "tum hi ho", set()),
        ("Song (feat. Someone)", "song", set()),
        ("Song ft. Someone", "song", set()),
        ("(Untitled)", "untitled", set()),
        ("Shine On (Pt. 2)", "shine on pt 2", set()),
        ("Shine On - Part 2", "shine on part 2", set()),
        ("Song (Original Motion Picture Soundtrack)", "song", set()),
        ("Kesariya (Lo-Fi Mix)", "kesariya", {"lofi", "mix"}),
    ],
)
def test_titles(title: str, base: str, found: set[str]) -> None:
    assert base_title(title) == base
    assert version(title) == found


def test_artists_split_on_every_separator() -> None:
    assert artists("A. R. Rahman, Shreya Ghoshal & KK feat. X") == {
        "a r rahman",
        "shreya ghoshal",
        "kk",
        "x",
    }


def test_linking_is_one_to_one_and_prefers_the_closest() -> None:
    device = [
        Song(1, "Halo", "B", "One", 200_000, 10),
        Song(2, "Halo", "B", "Two", 200_500, 20),
        Song(3, "Halo", "B", "Live", 300_000, 30),
        Song(4, "", "", "", 1000, 5),
    ]
    library = [
        Song(11, "HALO ", "b", "Two", 200_400, 20),
        Song(12, "Halo", "B", "One", 200_100, 10),
        Song(13, "Halo", "B", "Live", 310_000, 30),
        Song(14, "", "", "", 1000, 5),
    ]
    assert link(device, library) == {1: 12, 2: 11}


def test_a_file_of_the_same_size_wins_over_a_closer_length() -> None:
    device = [Song(1, "Chump", "G", "Dookie", 174_100, 5_000)]
    library = [
        Song(11, "Chump", "G", "Dookie", 174_100, 7_000),
        Song(12, "Chump", "G", "Dookie", 174_140, 5_000),
    ]
    assert link(device, library) == {1: 12}


def test_similar_pairs_finds_shifted_and_noisy_copies() -> None:
    a = sound(1)
    songs = {
        1: a,
        2: noisy(a, 0.004, 5),
        3: np.concatenate([sound(9, 30), noisy(a, 0.06, 6)]),
        4: sound(2),
        5: np.zeros(900, dtype=np.uint32),
        6: np.array([], dtype=np.uint32),
    }
    found = {(a, b): d for a, b, d in similar_pairs(songs, 0.12)}
    assert found[(1, 2)] < 0.01
    assert 0.03 < found[(1, 3)] < 0.12
    assert all(4 not in pair and 5 not in pair and 6 not in pair for pair in found)


def candidate(id: int, title: str, ms: int = 200_000, hash: str = "") -> Candidate:
    return Candidate(id, title, "Artist", ms, hash or f"h{id}")


def test_groups_by_how_alike_the_audio_is() -> None:
    a = sound(1)
    groups = find_duplicates(
        [
            candidate(1, "Song"),
            candidate(2, "Song"),
            candidate(3, "Song (Live)"),
            candidate(4, "Other", hash="same"),
            candidate(5, "Renamed", hash="same"),
            candidate(6, "Quite different"),
        ],
        {1: a, 2: noisy(a, 0.003, 3), 3: sound(4), 6: noisy(a, 0.08, 8)},
    )
    kinds = [(g.kind, g.song_ids) for g in groups]
    assert ("same_recording", (1, 2)) in kinds
    assert ("same_recording", (4, 5)) in kinds
    assert ("similar_audio", (1, 2, 6)) in kinds
    assert ("same_title", (1, 2, 3)) in kinds


@pytest.mark.parametrize("label", ["Live", "Remix", "Acoustic", "Remastered", "Instrumental"])
def test_versions_are_never_the_same_recording(label: str) -> None:
    a = sound(1)
    groups = find_duplicates(
        [candidate(1, "Song"), candidate(2, f"Song ({label})")], {1: a, 2: noisy(a, 0.002, 2)}
    )
    assert [g.kind for g in groups] == ["similar_audio"]


def test_a_different_length_is_not_the_same_recording() -> None:
    a = sound(1)
    groups = find_duplicates(
        [candidate(1, "Song", 200_000), candidate(2, "Song", 215_000)], {1: a, 2: a.copy()}
    )
    assert [g.kind for g in groups] == ["similar_audio"]


def test_a_full_library_is_compared_quickly() -> None:
    songs = {n: sound(n) for n in range(1600)}
    songs[1600] = noisy(songs[3], 0.005, 1)
    assert [(a, b) for a, b, _ in similar_pairs(songs, 0.12)] == [(3, 1600)]
