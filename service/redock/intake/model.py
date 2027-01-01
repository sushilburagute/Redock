"""What adding music works with."""

from dataclasses import dataclass
from typing import Literal

from redock.engine.contract import TagChanges
from redock.matching.fingerprint import Fingerprint

Decision = Literal["add", "duplicate", "similar", "problem", "busy"]


class IntakeError(Exception):
    """Something couldn't be done, described so the owner can act on it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownSong:
    """A song already in the library."""

    track_id: int
    path: str
    artist: str
    album_artist: str
    title: str
    genre: str
    duration_ms: int
    bitrate_kbps: int
    format: str
    fingerprint: Fingerprint | None
    """None means nobody has listened yet, so `examine` does. Empty means it can't be done."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    source: str
    """Relative to the inbox, with forward slashes."""
    size: int
    mtime_ns: int
    decision: Decision
    reason: str
    """Plain words for the owner. Empty for "add"."""
    target: str
    """Where it would go, relative to the library. Empty for "problem" and "busy".

    For "duplicate" and "similar" the name may already be used, by a song in the library
    or by another candidate. Check before adding one anyway.
    """
    tags: TagChanges
    """Cleaned tags to write. None leaves a field as it is."""
    title: str
    artist: str
    album: str
    convert: bool
    """FLAC, to be converted to MP3."""
    match_track_id: int | None
    """The library song it matches. None if it matches another new file."""
    sidecars: tuple[str, ...]
    """Covers and lyrics in its folder, relative to the inbox.

    Every song in a folder lists the same ones, so move them with the first song added.
    """
    duration_ms: int
    bitrate_kbps: int
    format: str


@dataclass(frozen=True, slots=True)
class PreparedFile:
    audio_hash: str
    sha256: str
    size: int
