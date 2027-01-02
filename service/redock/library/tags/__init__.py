"""Makes a safely edited copy of a song. The original is only ever read."""

import hashlib
import os
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import fields, replace
from pathlib import Path
from typing import IO

from mutagen import MutagenError

from redock.engine.contract import TagChanges
from redock.engine.edits import changed_fields, image_problem
from redock.library.audio import SUPPORTED, AudioFile, UnreadableAudioError, read_audio
from redock.library.tags.flac import plan_flac
from redock.library.tags.model import (
    Copied,
    CoverChange,
    EditedCopy,
    Edits,
    Part,
    TagWriteError,
    Value,
)
from redock.library.tags.mp3 import plan_mp3
from redock.library.tags.mp4 import chunk_digest, plan_mp4
from redock.platform.files import force_to_drive

__all__ = ["CoverChange", "EditedCopy", "TagWriteError", "write_edited_copy"]

CHUNK = 1 << 20
LIMITS = {"year": 9999, "track_number": 9999, "disc_number": 999}
PLANNERS: dict[str, Callable[[IO[bytes], int, Edits], list[Part]]] = {
    ".mp3": plan_mp3,
    ".m4a": plan_mp4,
    ".flac": plan_flac,
}


def write_edited_copy(
    source: Path, target: Path, changes: TagChanges, cover: CoverChange | None = None
) -> EditedCopy:
    """Write `source` with `changes` and `cover` to `target`, then read it back to check.

    `target` must not exist and must have the same file ending as `source`. If
    anything goes wrong, it is deleted and TagWriteError is raised.

    A field that already says what was asked is left exactly as it is stored. Setting
    a year drops the old day and month. Clearing a track or disc number clears its
    total. Removing the cover removes every picture, as the next one would take its place.
    """
    asked = changed_fields(changes)
    _check(asked, cover)
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED:
        raise TagWriteError("Redock can only edit MP3, M4A and FLAC files.")
    if target.suffix.lower() != suffix:
        raise TagWriteError(f"The edited copy's name must end in {suffix}, like the original.")

    try:
        before_state = _state(source)
        before = read_audio(source)
        edits = Edits(
            before=before,
            asked=asked,
            new={name: v for name, v in asked.items() if v != getattr(before, name)},
            cover=cover,
            new_cover=cover if cover and cover.image != before.artwork else None,
        )
        with open(source, "rb") as original:
            size = os.fstat(original.fileno()).st_size
            parts = PLANNERS[suffix](original, size, edits)
            return _write(source, original, target, parts, edits, before_state)
    except FileExistsError as error:
        raise TagWriteError(
            "A file with the edited copy's name already exists. Move it away and try again."
        ) from error
    except UnreadableAudioError as error:
        raise TagWriteError(str(error)) from error
    except OSError as error:
        raise TagWriteError(
            "Redock couldn't read the song or save the edited copy. Check that the drive is "
            "connected and has free space, then try again."
        ) from error
    except (MutagenError, ValueError, IndexError) as error:
        raise TagWriteError(
            "This song's tags are damaged, so Redock can't change them safely. "
            "Replace it with a good copy."
        ) from error


def _check(asked: dict[str, Value], cover: CoverChange | None) -> None:
    for name, limit in LIMITS.items():
        value = asked.get(name, 0)
        if not isinstance(value, int) or not 0 <= value <= limit:
            raise TagWriteError(
                f"The {name.replace('_', ' ')} must be between 0 and {limit}. "
                "Change it and try again."
            )
    for value in asked.values():
        if isinstance(value, str) and ("\0" in value or not _encodes(value)):
            raise TagWriteError(
                "A new tag contains a character that can't be stored. Type it again."
            )
    if cover and cover.image is not None and (problem := image_problem(cover.image)):
        raise TagWriteError(problem)


def _encodes(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _state(path: Path) -> tuple[int, int]:
    found = path.stat()
    return found.st_size, found.st_mtime_ns


def _write(
    source: Path,
    original: IO[bytes],
    target: Path,
    parts: list[Part],
    edits: Edits,
    before_state: tuple[int, int],
) -> EditedCopy:
    copy = open(target, "xb")  # noqa: SIM115 - a file that already exists must not be deleted
    try:
        with copy:
            written = hashlib.sha256()
            for chunk in _chunks(original, parts):
                copy.write(chunk)
                written.update(chunk)
            copy.flush()
            force_to_drive(copy.fileno())
        if _state(source) != before_state:
            raise TagWriteError("The song changed while Redock was copying it. Try again.")
        return _verify(original, target, edits, written.hexdigest())
    except BaseException:
        with suppress(OSError):
            target.unlink(missing_ok=True)
        raise


def _chunks(original: IO[bytes], parts: list[Part]) -> Iterator[bytes]:
    for part in parts:
        if not isinstance(part, Copied):
            yield part
            continue
        original.seek(part.start)
        left = part.end - part.start
        while left > 0:
            chunk = original.read(min(CHUNK, left))
            if not chunk:
                raise OSError("the song ended early")
            yield chunk
            left -= len(chunk)


def _verify(original: IO[bytes], target: Path, edits: Edits, written: str) -> EditedCopy:
    """Check the saved file, not what was meant to be saved."""
    with open(target, "rb") as copy:
        sha256 = hashlib.file_digest(copy, "sha256").hexdigest()
        size = copy.tell()
        same_chunks = target.suffix.lower() != ".m4a" or chunk_digest(copy, size) == (
            chunk_digest(original, os.fstat(original.fileno()).st_size)
        )
    try:
        after = read_audio(target)
    except UnreadableAudioError as error:
        raise _failed("the edited copy can't be read") from error
    if sha256 != written or not same_chunks:
        raise _failed("the audio didn't copy correctly")

    artwork = edits.cover.image if edits.cover else edits.before.artwork
    expected = replace(edits.before, artwork=artwork, **edits.asked)  # type: ignore[arg-type]
    for item in fields(AudioFile):
        # Both are estimates that can include the size of the tags. The audio is the same.
        if item.name in ("duration_ms", "bitrate_kbps"):
            continue
        if getattr(after, item.name) != getattr(expected, item.name):
            label = item.name.replace("_", " ")
            raise _failed(f"the {label} didn't save as asked")
    return EditedCopy(audio_hash=after.audio_hash, sha256=sha256, size=size)


def _failed(reason: str) -> TagWriteError:
    return TagWriteError(
        f"Redock checked its work and {reason}, so it threw the copy away. "
        "The original song is unchanged. Try a different value, or replace the song file."
    )
