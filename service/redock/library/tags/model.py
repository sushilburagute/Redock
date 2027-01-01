"""What the three format editors share."""

from dataclasses import dataclass

from redock.library.audio import AudioFile

Value = str | int | bool

MAX_KEPT_PADDING = 64 * 1024
NEW_PADDING = 1024


class TagWriteError(Exception):
    """A song couldn't be edited, described so the owner can act on it."""


@dataclass(frozen=True, slots=True)
class CoverChange:
    image: bytes | None
    """JPEG or PNG. None removes the cover."""


@dataclass(frozen=True, slots=True)
class EditedCopy:
    audio_hash: str
    sha256: str
    size: int


@dataclass(frozen=True, slots=True)
class Copied:
    """A stretch of the source file to copy as it is."""

    start: int
    end: int


Part = bytes | Copied


@dataclass(frozen=True, slots=True)
class Edits:
    before: AudioFile
    asked: dict[str, Value]
    """Every field the caller named."""
    new: dict[str, Value]
    """Only those that differ from what the song already says."""
    cover: CoverChange | None
    new_cover: CoverChange | None
    """Set only if the cover differs from the current one."""


def damaged() -> TagWriteError:
    return TagWriteError(
        "This song's tags are damaged, so Redock can't change them safely. "
        "Replace it with a good copy."
    )


def cover_too_large() -> TagWriteError:
    return TagWriteError("The cover is too large for this song's format. Choose a smaller one.")


def as_values(text: str, existing: int, separator: str) -> list[str]:
    """Keep a field that held several values as several values.

    Redock shows them joined, so a change to the joined text is split the same way.
    """
    values = text.split(separator)
    return values if existing > 1 and all(values) else [text]


def with_total(number: int, old: str) -> str:
    """Write a track or disc number, keeping the total: "3/12" becomes "4/12"."""
    _, slash, total = old.partition("/")
    return f"{number}/{total.strip()}" if slash and total.strip() else str(number)


def pick_front(types: list[int]) -> int | None:
    """Choose which picture a new front cover replaces, if any.

    Many programs mark the only cover as "other" (0), so that counts as the front.
    """
    for kind in (3, 0):
        if kind in types:
            return types.index(kind)
    return None


def mime_type(image: bytes) -> str:
    return "image/png" if image.startswith(b"\x89PNG") else "image/jpeg"
