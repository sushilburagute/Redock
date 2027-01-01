"""What the rest of Redock may know about the iPod engine.

Plain values only. No iOpenPod type leaves `redock.engine`, so an engine upgrade
touches one folder. `FakeGateway` and the real gateway pass the same tests.
"""

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Protocol


class MediaKind(StrEnum):
    MUSIC = "music"
    PODCAST = "podcast"
    AUDIOBOOK = "audiobook"
    MOVIE = "movie"
    TV_SHOW = "tv_show"
    MUSIC_VIDEO = "music_video"


@dataclass(frozen=True, slots=True, kw_only=True)
class DeviceInfo:
    device_id: str
    """Stable for one iPod. Derived from a hash, never the raw serial number."""
    name: str
    model_number: str
    generation: str
    firmware: str
    mount_point: str
    capacity_bytes: int
    free_bytes: int
    supported: bool
    """True only for the iPod Classic 6th gen. Redock never writes to anything else."""
    problem: str | None = None
    """Why this iPod can't be loaded, in words the owner can act on."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DeviceTrack:
    track_id: int
    title: str
    artist: str
    album: str
    album_artist: str = ""
    composer: str = ""
    genre: str = ""
    year: int = 0
    track_number: int = 0
    disc_number: int = 0
    compilation: bool = False
    duration_ms: int = 0
    bitrate_kbps: int = 0
    size_bytes: int = 0
    play_count: int = 0
    """Includes `pending_plays`."""
    pending_plays: int = 0
    """Plays still in the iPod's `Play Counts` file, not yet in its library."""
    rating: int = 0
    """0 to 100, 20 per star. Includes a rating that is still pending."""
    kind: MediaKind = MediaKind.MUSIC
    has_artwork: bool = False
    location: str = ""
    """Path on the iPod, relative to its root, with forward slashes."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DevicePlaylist:
    playlist_id: int
    name: str
    track_ids: tuple[int, ...]
    smart: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class DeviceLibrary:
    device: DeviceInfo
    tracks: tuple[DeviceTrack, ...]
    playlists: tuple[DevicePlaylist, ...]
    fingerprint: str
    """Changes whenever the iPod's database or pending plays change."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TagChanges:
    """Only the fields to change. None means "leave alone", not "clear"."""

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    composer: str | None = None
    genre: str | None = None
    year: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    compilation: bool | None = None


@dataclass(frozen=True, slots=True)
class EditTags:
    track_id: int
    changes: TagChanges


@dataclass(frozen=True, slots=True)
class EditArtwork:
    track_id: int
    image: bytes | None
    """JPEG or PNG. None removes the cover."""


@dataclass(frozen=True, slots=True)
class EditRating:
    track_id: int
    rating: int


@dataclass(frozen=True, slots=True)
class RemoveTrack:
    track_id: int


@dataclass(frozen=True, slots=True)
class PutPlaylist:
    """Creates a playlist, or replaces the name and order of an existing one."""

    playlist_id: int | None
    name: str
    track_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class DeletePlaylist:
    playlist_id: int


DeviceEdit = EditTags | EditArtwork | EditRating | RemoveTrack | PutPlaylist | DeletePlaylist


@dataclass(frozen=True, slots=True, kw_only=True)
class VideoDetails:
    kind: MediaKind
    show: str = ""
    season: int = 0
    episode: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class NewFile:
    """An approved file to add. `key` comes back in `Outcome.added`."""

    key: str
    path: Path
    video: VideoDetails | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EditPreview:
    """Exactly what an edit would touch, for checking against what was approved."""

    edited_track_ids: frozenset[int] = frozenset()
    removed_track_ids: frozenset[int] = frozenset()
    playlist_ids: frozenset[int] = frozenset()
    problems: tuple[str, ...] = ()


class OutcomeStatus(StrEnum):
    SAVED = "saved"
    UNCHANGED = "unchanged"
    """Stopped or failed before the iPod changed."""
    RESTORED = "restored"
    """Failed partway, and the earlier library was put back."""
    NEEDS_RECOVERY = "needs_recovery"


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    status: OutcomeStatus
    message: str = ""
    added: dict[str, int] = field(default_factory=dict)
    journal: str | None = None
    """Set when the status is NEEDS_RECOVERY; pass it to `recover`."""


@dataclass(frozen=True, slots=True)
class Progress:
    done: int
    total: int
    label: str


ProgressCallback = Callable[[Progress], None]


class EngineError(Exception):
    """A problem with the iPod, described so the owner can act on it."""


class DeviceGoneError(EngineError):
    """The iPod was unplugged or replaced since it was last seen."""


class EngineGateway(Protocol):
    def discover(self) -> list[DeviceInfo]:
        """List connected iPods. Never writes."""
        ...

    def load(self, device_id: str) -> DeviceLibrary:
        """Read one iPod's library and pending plays. Never writes."""
        ...

    def preview_edits(self, edits: Sequence[DeviceEdit]) -> EditPreview:
        """Work out what the edits would touch on the loaded iPod. Never writes."""
        ...

    def apply_edits(
        self,
        edits: Sequence[DeviceEdit],
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome: ...

    def add_files(
        self,
        files: Sequence[NewFile],
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome: ...

    def recover(self, journal: str, *, keep_current: bool) -> Outcome: ...

    def eject(self) -> None: ...

    def close(self) -> None: ...
