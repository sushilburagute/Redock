"""Recognizes songs by sound, with Chromaprint."""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path

import numpy as np
import numpy.typing as npt

Fingerprint = npt.NDArray[np.uint32]

SECONDS = 120
MIN_OVERLAP = 80
"""About 10 seconds. Anything shorter can match by chance."""
MAX_SHARED_BY = 30
"""A value in more songs than this is silence or a drone, and says nothing."""
MIN_VOTES = 3


class FingerprintError(Exception):
    pass


def find_fpcalc() -> Path | None:
    if found := shutil.which("fpcalc"):
        return Path(found)
    # winget's PATH change only reaches programs started after it.
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    return next(packages.glob("AcoustID.Chromaprint_*/*/fpcalc.exe"), None)


def fingerprint(fpcalc: Path, audio: Path) -> Fingerprint:
    result = subprocess.run(
        [fpcalc, "-raw", "-json", "-length", str(SECONDS), audio],
        capture_output=True,
        timeout=120,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    try:
        values = json.loads(result.stdout)["fingerprint"]
    except (ValueError, KeyError) as error:
        raise FingerprintError(f"fpcalc couldn't read {audio.name}") from error
    return np.array(values, dtype=np.uint32)


def to_bytes(value: Fingerprint) -> bytes:
    return value.astype("<u4").tobytes()


def from_bytes(value: bytes) -> Fingerprint:
    return np.frombuffer(value, dtype="<u4").astype(np.uint32)


def difference(a: Fingerprint, b: Fingerprint, offset: int) -> float:
    """Share of bits that differ when `b` is moved `offset` places later than `a`."""
    start_a, start_b = max(0, offset), max(0, -offset)
    length = min(len(a) - start_a, len(b) - start_b)
    if length < min(MIN_OVERLAP, len(a), len(b)) or length <= 0:
        return 1.0
    different = a[start_a : start_a + length] ^ b[start_b : start_b + length]
    return float(np.bitwise_count(different).sum()) / (32 * length)


def similar_pairs(
    songs: Mapping[int, Fingerprint], threshold: float
) -> Iterator[tuple[int, int, float]]:
    """Every pair of songs whose audio differs by less than `threshold`.

    Comparing every song with every other is over a million comparisons. Songs that
    sound alike share exact values, so only pairs with a few in line are compared.
    """
    ids = [song for song, value in songs.items() if len(value)]
    if len(ids) < 2:
        return
    values = np.concatenate([songs[song] for song in ids])
    owner = np.concatenate([np.full(len(songs[s]), i) for i, s in enumerate(ids)])
    place = np.concatenate([np.arange(len(songs[song])) for song in ids])
    order = np.argsort(values, kind="stable")
    values, owner, place = values[order], owner[order], place[order]

    votes: dict[tuple[int, int, int], int] = {}
    edges = np.flatnonzero(np.diff(values)) + 1
    for start, end in zip([0, *edges], [*edges, len(values)], strict=True):
        if end - start < 2:
            continue
        owners, first = np.unique(owner[start:end], return_index=True)
        if not 2 <= len(owners) <= MAX_SHARED_BY:
            continue
        places = place[start:end][first]
        for i in range(len(owners)):
            for j in range(i + 1, len(owners)):
                key = (int(owners[i]), int(owners[j]), int(places[i] - places[j]))
                votes[key] = votes.get(key, 0) + 1

    best: dict[tuple[int, int], float] = {}
    for (i, j, offset), count in votes.items():
        if count >= MIN_VOTES:
            pair = (i, j)
            found = difference(songs[ids[i]], songs[ids[j]], offset)
            best[pair] = min(found, best.get(pair, 1.0))
    for (i, j), found in best.items():
        if found < threshold:
            yield ids[i], ids[j], found
