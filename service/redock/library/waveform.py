"""How loud each song is along its length, worked out once and kept in Redock's folder."""

import array
import contextlib
import shutil
import subprocess
import threading
from pathlib import Path

from redock.db.database import Database
from redock.library.scan import Library
from redock.platform.tools import NO_WINDOW

POINTS = 120
SAMPLES_PER_SECOND = 8000
"""Plenty to see how loud a song is, and quick to work out."""
PIECES = 12
"""Each point is the average of this many peaks, so one loud click doesn't fill it."""
TIMEOUT = 60
AT_ONCE = 2


class Waveforms:
    def __init__(self, database: Database, library: Library, cache: Path) -> None:
        self._db = database
        self._library = library
        self._cache = cache
        self._working = threading.Semaphore(AT_ONCE)

    def levels(self, track_id: int) -> bytes | None:
        """`POINTS` levels from 0 to 255, or None if the song can't be heard."""
        row = (
            self._db.read()
            .execute("SELECT audio_hash FROM track WHERE id = ?", (track_id,))
            .fetchone()
        )
        if row is None or not row["audio_hash"]:
            return None
        # The hash covers the audio only, so editing tags doesn't mean working it out again.
        # It starts with the format and a colon, which Windows doesn't allow in a file name.
        target = self._cache / f"{row['audio_hash'].replace(':', '-')}.levels"
        with contextlib.suppress(FileNotFoundError):
            return target.read_bytes() or None
        path, ffmpeg = self._library.file(track_id), shutil.which("ffmpeg")
        if path is None or ffmpeg is None:
            return None  # either may turn up later, so nothing is remembered
        with self._working:
            samples = _samples(ffmpeg, path)
        if samples is None:
            return None
        levels = measure(samples)
        self._cache.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(f".{threading.get_ident()}.tmp")
        partial.write_bytes(levels)
        try:
            partial.replace(target)
        except PermissionError:
            partial.unlink(missing_ok=True)  # another request just made the same one
        return levels or None


def measure(samples: "array.array[int]") -> bytes:
    """Levels against the song's own loudest point. Empty for silence."""
    size = len(samples) / (POINTS * PIECES)
    peaks = []
    for point in range(POINTS):
        total = 0
        for piece in range(point * PIECES, (point + 1) * PIECES):
            part = samples[int(piece * size) : max(int((piece + 1) * size), 1)]
            total += max(max(part), -min(part)) if part else 0
        peaks.append(total / PIECES)
    loudest = max(peaks)
    return bytes(round(peak / loudest * 255) for peak in peaks) if loudest > 0 else b""


def _samples(ffmpeg: str, path: Path) -> "array.array[int] | None":
    command = [ffmpeg, "-v", "error", "-nostdin", "-threads", "1", "-i", str(path)]
    command += ["-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLES_PER_SECOND), "-f", "s16le", "-"]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=TIMEOUT,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    samples = array.array("h")
    samples.frombytes(done.stdout[: len(done.stdout) // 2 * 2])
    return samples if len(samples) else None
