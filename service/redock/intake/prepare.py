"""Makes the checked file that will go into the library. The original is only ever read."""

import re
import secrets
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from typing import Any

from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.mp3 import MP3, BitrateMode
from mutagen.mp4 import MP4

from redock.engine.contract import TagChanges
from redock.engine.edits import changed_fields
from redock.intake.model import Candidate, IntakeError, PreparedFile
from redock.library.audio import UnreadableAudioError, read_audio
from redock.library.tags import CoverChange, TagWriteError, write_edited_copy

LENGTH_TOLERANCE_MS = 500
TIMEOUT = 900
DEMUXERS = {".mp3": "mp3", ".m4a": "mov", ".flac": "flac"}
KEPT = (
    "title artist album album_artist composer genre year track_number disc_number compilation"
).split()
DAMAGED = "This song stops early or is damaged. Download it again."


def prepare(source: Path, target: Path, candidate: Candidate, *, ffmpeg: Path) -> PreparedFile:
    """Write a new, checked file at `target`: an MP3 if `candidate.convert`, else a copy.

    `target` must not exist. If anything goes wrong, IntakeError is raised and nothing is
    left there.
    """
    source, target = source.absolute(), target.absolute()
    if target.exists():
        raise IntakeError("A file with this song's new name already exists. Move it away.")
    try:
        _check_unchanged(source, candidate)
        target.parent.mkdir(parents=True, exist_ok=True)
        if candidate.convert:
            return _convert(source, target, candidate, ffmpeg)
        edited = write_edited_copy(source, target, candidate.tags)
        with _removed_on_failure(target):
            _check_copy(ffmpeg, target)
            _check_unchanged(source, candidate)
        return PreparedFile(edited.audio_hash, edited.sha256, edited.size)
    except (TagWriteError, UnreadableAudioError) as error:
        raise IntakeError(str(error)) from error
    except (OSError, MutagenError, subprocess.SubprocessError) as error:
        raise IntakeError(
            "Redock couldn't read this song or save the new file. Check that FFmpeg is "
            "installed, and that the drive is connected and has free space."
        ) from error


class _removed_on_failure:  # noqa: N801 - reads as a phrase
    """Delete a file Redock has just made, if what follows fails."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def __enter__(self) -> None: ...

    def __exit__(self, kind: type[BaseException] | None, *_: object) -> None:
        if kind is not None:
            with suppress(OSError):
                self._path.unlink(missing_ok=True)


def _check_unchanged(source: Path, candidate: Candidate) -> None:
    try:
        stat = source.stat()
    except FileNotFoundError:
        raise IntakeError(
            "This song was moved or deleted. Check for new music again."
        ) from None
    if (stat.st_size, stat.st_mtime_ns) != (candidate.size, candidate.mtime_ns):
        raise IntakeError("This song has changed since it was checked. Check it again.")


def _convert(source: Path, target: Path, candidate: Candidate, ffmpeg: Path) -> PreparedFile:
    before = read_audio(source)
    kind = source.suffix.lower()
    info: Any = (FLAC if kind == ".flac" else MP4)(source).info
    rate = info.sample_rate
    if rate not in (44_100, 48_000):  # MP3 can't go above 48 kHz
        rate = 44_100 if rate % 44_100 == 0 else 48_000
    made = target.with_name(f".{secrets.token_hex(8)}.converting.mp3")
    try:
        result = _run(
            ffmpeg,
            # Naming the format stops a disguised playlist from opening other files.
            *("-n", "-f", DEMUXERS[kind], "-i", source, "-map", "0:a:0", "-map", "0:v?"),
            *("-c:v", "copy", "-disposition:v", "attached_pic"),
            *("-c:a", "libmp3lame", "-b:a", "320k", "-compression_level", "0", "-ar", rate),
            *("-map_metadata", "0", "-metadata", "TIDAL_DATA=", "-id3v2_version", "3", made),
        )
        if result.returncode or not made.is_file():
            raise IntakeError("This song couldn't be converted. Download it again.")
        after = read_audio(made)
        if not _near(after.duration_ms, candidate.duration_ms):
            raise IntakeError(DAMAGED)
        # FFmpeg writes some tags differently. Make the MP3 say what the original said.
        kept = {
            name: value
            for name in KEPT
            if (value := getattr(before, name))
            and value != getattr(after, name)
            # MP3 can't store a genre that is only a number. It means one from a fixed list.
            and not (name == "genre" and value.isdigit())
        }
        changes = TagChanges(**{**kept, **changed_fields(candidate.tags)})
        cover = (
            CoverChange(before.artwork)
            if before.artwork and before.artwork != after.artwork
            else None
        )
        edited = write_edited_copy(made, target, changes, cover)
        with _removed_on_failure(target):
            if not _near(_playable_ms(ffmpeg, target), candidate.duration_ms):
                raise IntakeError(DAMAGED)
            _check_unchanged(source, candidate)
        return PreparedFile(edited.audio_hash, edited.sha256, edited.size)
    finally:
        with suppress(OSError):
            made.unlink(missing_ok=True)


def _near(one: int, other: int) -> bool:
    return abs(one - other) <= LENGTH_TOLERANCE_MS


def _check_copy(ffmpeg: Path, target: Path) -> None:
    """Play a copy through. Its audio is already known to be the same as the original's."""
    playable = _playable_ms(ffmpeg, target)
    if not playable:
        raise IntakeError(DAMAGED)
    if target.suffix.lower() == ".mp3":
        info: Any = MP3(target).info
        if info.bitrate_mode == BitrateMode.UNKNOWN:
            return  # its length is only a guess, so there is nothing to compare with
    if playable < read_audio(target).duration_ms - LENGTH_TOLERANCE_MS:
        raise IntakeError(DAMAGED)


def _playable_ms(ffmpeg: Path, path: Path) -> int:
    """How much of a song really plays. What its header says can be wrong."""
    result = _run(
        ffmpeg,
        *("-f", DEMUXERS[path.suffix.lower()], "-i", path, "-map", "0:a:0"),
        *("-progress", "pipe:1", "-f", "null", "-"),
    )
    times = re.findall(rb"^out_time_us=(\d+)", result.stdout, re.M)
    return int(times[-1]) // 1000 if times else 0


def _run(ffmpeg: Path, *arguments: object) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [str(ffmpeg), "-v", "error", "-nostdin", "-threads", "1", *map(str, arguments)],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=TIMEOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
