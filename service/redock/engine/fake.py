"""An iPod that lives in memory, for building and testing the rest of Redock."""

import contextlib
import hashlib
import itertools
import random
import re
import threading
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import mutagen

from redock.engine.contract import (
    BackupInfo,
    BackupStoppedError,
    DeviceEdit,
    DeviceGoneError,
    DeviceInfo,
    DeviceLibrary,
    DevicePlaylist,
    DeviceTrack,
    EditPreview,
    EngineError,
    MediaKind,
    NewFile,
    Outcome,
    OutcomeStatus,
    Progress,
    ProgressCallback,
)
from redock.engine.edits import PlannedEdits, plan_edits
from redock.engine.errors import RecoveryNeededError
from redock.platform.words import COMPUTER

SUPPORTED_SUFFIXES = {".mp3", ".m4a", ".flac", ".m4v", ".mp4", ".mov"}
VIDEO_SUFFIXES = {".m4v", ".mp4", ".mov"}


def sample_device(*, supported: bool = True) -> DeviceInfo:
    """Describe a made-up iPod: a 6th gen Classic, or one Redock won't write to."""
    return DeviceInfo(
        device_id="sample-classic" if supported else "sample-nano",
        name="Sample iPod",
        model_number="MB147" if supported else "MB598",
        generation="iPod Classic (6th generation)" if supported else "iPod nano (4th gen)",
        firmware="1.1.2",
        mount_point="/sample-ipod",
        capacity_bytes=80_000_000_000,
        free_bytes=52_000_000_000,
        supported=supported,
    )


class FakeGateway:
    """Follows the `EngineGateway` contract without any files or iOpenPod.

    Pass a library to start with an iPod connected, or nothing for none. Tests
    can also steer it: `connect`, `disconnect`, `change_outside` and `next_write`.
    """

    def __init__(self, library: DeviceLibrary | None = None) -> None:
        self._lock = threading.RLock()
        self._connected: DeviceLibrary | None = None
        self._loaded: DeviceLibrary | None = None
        self._journal: tuple[str, DeviceLibrary, DeviceLibrary] | None = None
        self._revision = 0
        self._backups: dict[Path, list[tuple[BackupInfo, DeviceLibrary, dict[int, bytes]]]] = {}
        self.artwork_by_track: dict[int, bytes] = {}
        self.files: dict[int, bytes] = {}
        """Songs that can be copied off this iPod, by track."""
        self.next_write: OutcomeStatus | EngineError | None = None
        """Makes the next approved write end this way instead of being saved."""
        if library is not None:
            self.connect(library)

    def connect(self, library: DeviceLibrary) -> None:
        """Plug in an iPod holding this library, replacing any other."""
        with self._lock:
            self._journal = None
            self.artwork_by_track.clear()
            self._store(library)

    def disconnect(self) -> None:
        with self._lock:
            self._connected = None

    def change_outside(self, library: DeviceLibrary | None = None) -> None:
        """Change the iPod behind Redock's back, as iTunes would."""
        with self._lock:
            self._revision += 1
            self._store(library or self._require_connected())

    def discover(self) -> list[DeviceInfo]:
        with self._lock:
            return [] if self._connected is None else [self._connected.device]

    def load(self, device_id: str) -> DeviceLibrary:
        with self._lock:
            self._loaded = None
            library = self._require_connected()
            if library.device.device_id != device_id:
                raise DeviceGoneError("This iPod is no longer connected. Reconnect it.")
            if self._journal is not None:
                raise RecoveryNeededError(
                    "A change to this iPod was interrupted. Choose how to recover it.",
                    self._journal[0],
                )
            if library.device.problem:
                raise EngineError(library.device.problem)
            self._loaded = library
            return library

    def artwork(self, track_id: int) -> bytes | None:
        """Return a cover that was set through an edit, if there is one."""
        with self._lock:
            return self.artwork_by_track.get(track_id)

    def copy_from_ipod(self, track_id: int, target: Path) -> None:
        with self._lock:
            if track_id not in {track.track_id for track in self._require_loaded().tracks}:
                raise EngineError("That song is no longer on the iPod. Reload the iPod.")
            if track_id not in self.files:
                raise EngineError("That song couldn't be copied from the iPod.")
            with open(target, "xb") as file:
                file.write(self.files[track_id])

    def preview_edits(self, edits: Sequence[DeviceEdit]) -> EditPreview:
        with self._lock:
            if self._loaded is None:
                raise EngineError("No iPod is loaded. Open the iPod and try again.")
            return plan_edits(self._loaded, edits).preview

    def apply_edits(
        self,
        edits: Sequence[DeviceEdit],
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        with self._lock:
            library = self._require_writable()
            planned = plan_edits(library, edits)
            if planned.preview.problems:
                raise EngineError(" ".join(planned.preview.problems))
            if not edits:
                return Outcome(status=OutcomeStatus.UNCHANGED, message="Nothing to change.")
            after = replace(planned.result, playlists=_number_playlists(planned, library))
            result = self._commit(library, after, "Saving changes", progress, cancel)
            if result.status is OutcomeStatus.SAVED:
                for track_id in planned.preview.removed_track_ids:
                    self.artwork_by_track.pop(track_id, None)
                for track_id, image in planned.artwork.items():
                    self.artwork_by_track.pop(track_id, None)
                    if image is not None:
                        self.artwork_by_track[track_id] = image
            return result

    def add_files(
        self,
        files: Sequence[NewFile],
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        with self._lock:
            library = self._require_writable()
            if not files:
                return Outcome(status=OutcomeStatus.UNCHANGED, message="Nothing to add.")
            if len({item.key for item in files}) != len(files):
                raise EngineError("The same file is listed twice. Add each file once.")
            first_id = max((0, *(track.track_id for track in library.tracks))) + 1
            added = {
                item.key: _read_new_file(item, first_id + index)
                for index, item in enumerate(files)
            }
            after = replace(library, tracks=(*library.tracks, *added.values()))
            result = self._commit(library, after, "Adding songs", progress, cancel)
            if result.status is not OutcomeStatus.SAVED:
                return result
            for item in files:
                self.files[added[item.key].track_id] = item.path.read_bytes()
            return replace(result, added={key: t.track_id for key, t in added.items()})

    def recover(self, journal: str, *, keep_current: bool) -> Outcome:
        with self._lock:
            self._require_connected()
            if self._journal is None or self._journal[0] != journal:
                raise EngineError(
                    "There is nothing to recover on this iPod. Reload it to see its songs."
                )
            _, before, after = self._journal
            self._journal = None
            self._store(after if keep_current else before)
            self._loaded = self._connected
            if keep_current:
                return Outcome(
                    status=OutcomeStatus.SAVED, message="The iPod was kept as it is now."
                )
            return Outcome(
                status=OutcomeStatus.RESTORED, message="The earlier library was put back."
            )

    def eject(self) -> None:
        with self._lock:
            self._require_loaded()
            self._connected = None
            self._loaded = None

    def close(self) -> None:
        with self._lock:
            self._loaded = None

    def back_up(
        self, folder: Path, progress: ProgressCallback, cancel: threading.Event
    ) -> BackupInfo:
        """Keep a copy in memory. Nothing is written to the folder."""
        with self._lock:
            self._require_loaded()
            library = self._require_connected()
            saved = self._backups.setdefault(self._backup_folder(folder), [])
            for step in range(3):
                progress(Progress(done=step, total=3, label="Copying the iPod"))
                if cancel.is_set():
                    raise BackupStoppedError(
                        "The backup was stopped. Earlier backups are unchanged."
                    )
            if saved:
                info, latest, artwork = saved[-1]
                same = (latest.tracks, latest.playlists, artwork) == (
                    library.tracks,
                    library.playlists,
                    self.artwork_by_track,
                )
                if same and not info.before_restore:
                    return info
            return self._add_backup(saved, library)

    def list_backups(self, folder: Path) -> list[BackupInfo]:
        with self._lock:
            saved = self._backups.get(self._backup_folder(folder, listing=True), [])
            return [info for info, _, _ in reversed(saved)]

    def restore(
        self,
        folder: Path,
        backup_id: str,
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        with self._lock:
            library = self._require_writable()
            saved = self._backups.get(self._backup_folder(folder), [])
            found = next((item for item in saved if item[0].backup_id == backup_id), None)
            if found is None:
                raise EngineError(
                    "That backup isn't in this folder any more. "
                    "Refresh the list and choose again."
                )
            info, backup, artwork = found
            if info.device_id != library.device.device_id:
                raise EngineError(
                    "This backup is from a different iPod. Choose a backup of this iPod."
                )
            if cancel.is_set():
                return Outcome(
                    status=OutcomeStatus.UNCHANGED, message="Stopped before the iPod changed."
                )
            self._add_backup(saved, library, before_restore=True)
            if (backup.tracks, backup.playlists, artwork) == (
                library.tracks,
                library.playlists,
                self.artwork_by_track,
            ):
                return Outcome(
                    status=OutcomeStatus.UNCHANGED,
                    message="The iPod already matches this backup.",
                )
            after = replace(backup, device=library.device)
            result = self._commit(
                library, after, "Restoring the backup", progress, cancel, save_plays=False
            )
            if result.status is OutcomeStatus.SAVED:
                self.artwork_by_track = dict(artwork)
            return result

    def _add_backup(
        self,
        saved: list[tuple[BackupInfo, DeviceLibrary, dict[int, bytes]]],
        library: DeviceLibrary,
        *,
        before_restore: bool = False,
    ) -> BackupInfo:
        info = BackupInfo(
            backup_id=f"sample-backup-{len(saved) + 1}",
            device_id=library.device.device_id,
            device_name=library.device.name,
            created=int(time.time()),
            songs=len(library.tracks),
            size_bytes=sum(track.size_bytes for track in library.tracks),
            complete=True,
            before_restore=before_restore,
        )
        saved.append((info, library, dict(self.artwork_by_track)))
        return info

    def _backup_folder(self, folder: Path, *, listing: bool = False) -> Path:
        if not folder.is_dir():
            raise EngineError(
                f"The folder “{folder}” can't be found. "
                "Connect its drive or choose another folder."
            )
        folder = folder.resolve()
        if not listing:
            ipod = Path(self._require_connected().device.mount_point).resolve()
            if folder.is_relative_to(ipod):
                raise EngineError(
                    f"This folder is on the iPod itself. Choose a folder on this {COMPUTER} "
                    "or on another drive."
                )
        return folder

    def _store(self, library: DeviceLibrary) -> None:
        content = repr((self._revision, library.device.device_id, library.tracks))
        content += repr(library.playlists)
        digest = hashlib.sha256(content.encode()).hexdigest()
        self._connected = replace(library, fingerprint=digest)

    def _require_connected(self) -> DeviceLibrary:
        if self._connected is None:
            raise DeviceGoneError("The iPod isn't connected. Plug it in and try again.")
        return self._connected

    def _require_loaded(self) -> DeviceLibrary:
        if self._loaded is None:
            raise EngineError("No iPod is loaded. Open the iPod and try again.")
        connected = self._require_connected()
        if connected.device.device_id != self._loaded.device.device_id:
            raise DeviceGoneError("A different iPod is connected. Reconnect the first one.")
        return self._loaded

    def _require_writable(self) -> DeviceLibrary:
        library = self._require_loaded()
        if not library.device.supported:
            raise EngineError(
                "Redock can only change an iPod Classic 6th gen. This iPod is read-only."
            )
        if self._journal is not None:
            raise EngineError(
                "An earlier change was interrupted. Choose how to recover the iPod first."
            )
        if self._require_connected().fingerprint != library.fingerprint:
            raise EngineError(
                "The iPod changed since it was loaded. Reload it and review the changes again."
            )
        return library

    def _commit(
        self,
        before: DeviceLibrary,
        after: DeviceLibrary,
        label: str,
        progress: ProgressCallback,
        cancel: threading.Event,
        *,
        save_plays: bool = True,
    ) -> Outcome:
        for step in range(3):
            progress(Progress(done=step, total=3, label=label))
            if cancel.is_set():
                return Outcome(
                    status=OutcomeStatus.UNCHANGED,
                    message="Stopped before the iPod changed.",
                )
        ending, self.next_write = self.next_write, None
        if isinstance(ending, EngineError):
            raise ending
        if ending is OutcomeStatus.UNCHANGED:
            return Outcome(status=ending, message="The iPod wasn't changed.")
        if ending is OutcomeStatus.RESTORED:
            return Outcome(
                status=ending,
                message="Saving failed, so the earlier library was put back.",
            )
        if save_plays:
            # An approved write also saves the plays that were waiting on the iPod.
            after = replace(
                after, tracks=tuple(replace(track, pending_plays=0) for track in after.tracks)
            )
        if ending is OutcomeStatus.NEEDS_RECOVERY:
            journal = f"sample-journal-{self._revision}"
            self._journal = (journal, before, after)
            return Outcome(
                status=ending,
                message="Saving was interrupted. Choose how to recover the iPod.",
                journal=journal,
            )
        self._revision += 1
        self._store(after)
        self._loaded = self._connected
        progress(Progress(done=3, total=3, label=label))
        return Outcome(status=OutcomeStatus.SAVED)


def _number_playlists(
    planned: PlannedEdits, before: DeviceLibrary
) -> tuple[DevicePlaylist, ...]:
    """Give new playlists the next IDs, never one that a deleted playlist had."""
    playlists = planned.result.playlists
    used = (item.playlist_id for item in (*playlists, *before.playlists))
    next_id = itertools.count(max((0, *used)) + 1)
    return tuple(
        replace(item, playlist_id=next(next_id)) if item.playlist_id < 0 else item
        for item in playlists
    )


def _read_new_file(item: NewFile, track_id: int) -> DeviceTrack:
    suffix = item.path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise EngineError(f"“{item.path.name}” can't be played on an iPod. Use MP3 or M4A.")
    if not item.path.is_file():
        raise EngineError(f"“{item.path.name}” can't be found. Check that it still exists.")
    opened = None
    # Tests may use placeholder files, which have no readable tags.
    with contextlib.suppress(mutagen.MutagenError):
        opened = mutagen.File(item.path, easy=True)
    tags = dict(opened.tags or {}) if opened is not None else {}

    def tag(name: str) -> str:
        return str((tags.get(name) or [""])[0])

    def number(name: str) -> int:
        found = re.match(r"\d{1,4}", tag(name))
        return int(found[0]) if found else 0

    kind = MediaKind.MOVIE if suffix in VIDEO_SUFFIXES else MediaKind.MUSIC
    length = getattr(getattr(opened, "info", None), "length", 0.0)
    return DeviceTrack(
        track_id=track_id,
        title=tag("title") or item.path.stem,
        artist=tag("artist"),
        album=tag("album"),
        album_artist=tag("albumartist"),
        genre=tag("genre"),
        year=number("date"),
        track_number=number("tracknumber"),
        disc_number=number("discnumber"),
        duration_ms=int(length * 1000),
        size_bytes=item.path.stat().st_size,
        kind=item.video.kind if item.video else kind,
        location=f"iPod_Control/Music/F00/{track_id:04d}{suffix}",
    )


_ALBUMS: tuple[tuple[str, str, str, int, tuple[str, ...]], ...] = (
    ("Paper Lanterns", "Night Ferry", "Indie", 2014, ("Harbour", "Slow Tide", "Lamp Room")),
    ("The Copper Foxes", "Foxglove", "Rock", 1998, ("Ignition", "Red Door", "Long Way Down")),
    ("Mira Solene", "Glass Hours", "Electronic", 2021, ("Prism", "Afterglow", "Zero")),
    ("Old Mill Quartet", "Blue Tuesday", "Jazz", 1963, ("Tuesday", "Mill Street", "Smoke")),
    ("Juno & The Tides", "Café Éclair", "Pop", 2019, ("Éclair", "Sugar", "Rue de Juin")),
)
_SOUNDTRACKS: tuple[tuple[str, int, str, tuple[str, ...]], ...] = (
    (
        "Barsaat Ki Shaam (Original Motion Picture Soundtrack)",
        2013,
        "Devika Rao",
        ("पहली बारिश", "Dil Ka Safar", "रात की बात", "Chalte Chalte (Reprise)"),
    ),
    (
        "Sapnon Ka Shehar",
        2007,
        "Imran Qazi",
        ("सपनों का शहर", "Tera Naam", "Jaane Do Na", "धीरे धीरे"),
    ),
)
_PLAYLIST_ID = 7588850375616680431
"""Real playlist IDs are this large, which is more than a JavaScript number can hold."""
_SINGERS = ("Anaya Sen", "Rohit Malhar", "Kavya Nair", "Zubin Dasgupta", "Meher Ali")
_VIDEOS = (
    ("Harbour (Official Video)", "Paper Lanterns", MediaKind.MUSIC_VIDEO),
    ("The Last Ferry", "", MediaKind.MOVIE),
    ("Pilot", "Signal Hill", MediaKind.TV_SHOW),
)


def sample_library(
    count: int = 200, *, seed: int = 1, device: DeviceInfo | None = None
) -> DeviceLibrary:
    """Make up a believable library. The same arguments always give the same one."""
    rng = random.Random(seed)
    tracks: list[DeviceTrack] = []
    volume = 0
    while len(tracks) < count:
        volume += 1
        part = "" if volume == 1 else f" (Volume {volume})"
        for artist, album, genre, year, titles in _ALBUMS:
            tracks.extend(
                DeviceTrack(
                    track_id=0,
                    title=f"{title}{part}",
                    artist=artist,
                    album=f"{album}{part}",
                    album_artist=artist,
                    genre=genre,
                    year=year,
                    track_number=number,
                    disc_number=1,
                )
                for number, title in enumerate(titles, start=1)
            )
        for album, year, composer, titles in _SOUNDTRACKS:
            tracks.extend(
                DeviceTrack(
                    track_id=0,
                    title=f"{title}{part}",
                    artist=", ".join(rng.sample(_SINGERS, rng.randint(1, 3))),
                    album=f"{album}{part}",
                    album_artist="Various Artists",
                    composer=composer,
                    genre="Bollywood",
                    year=year,
                    track_number=number,
                    disc_number=1,
                    compilation=True,
                )
                for number, title in enumerate(titles, start=1)
            )
        if volume == 1:
            tracks.extend(
                DeviceTrack(track_id=0, title=title, artist=artist, album="", kind=kind)
                for title, artist, kind in _VIDEOS
            )
    numbered = tuple(
        _with_details(track, 1000 + index, rng) for index, track in enumerate(tracks[:count])
    )
    ids = [track.track_id for track in numbered]
    playlists = (
        DevicePlaylist(
            playlist_id=_PLAYLIST_ID,
            name="Late night drive",
            track_ids=tuple(rng.sample(ids, min(12, len(ids)))),
        ),
        DevicePlaylist(
            playlist_id=_PLAYLIST_ID + 1,
            name="हिंदी गाने",
            track_ids=tuple(t.track_id for t in numbered if t.genre == "Bollywood")[:25],
        ),
        DevicePlaylist(
            playlist_id=_PLAYLIST_ID + 2,
            name="Top rated",
            track_ids=tuple(t.track_id for t in numbered if t.rating >= 80),
            smart=True,
        ),
    )
    library = DeviceLibrary(
        device=device or sample_device(),
        tracks=numbered,
        playlists=playlists,
        fingerprint="",
    )
    # Last plays are counted back from today, and mustn't make the sample look changed.
    fixed = replace(library, tracks=tuple(replace(t, last_played=0) for t in numbered))
    digest = hashlib.sha256(repr(fixed).encode()).hexdigest()
    return replace(library, fingerprint=digest)


def _with_details(track: DeviceTrack, track_id: int, rng: random.Random) -> DeviceTrack:
    video = track.kind is not MediaKind.MUSIC
    seconds = rng.randint(1200, 6000) if video else rng.randint(140, 420)
    bitrate = 1500 if video else rng.choice((128, 192, 256, 320))
    pending = rng.choice((0, 0, 0, 0, 1, 2))
    suffix = "m4v" if video else rng.choice(("mp3", "m4a"))
    # Its own generator, so the rest of the sample stays as it was. A music folder made
    # earlier has to keep matching it.
    habits = random.Random(track_id)
    days_ago = habits.expovariate(1 / 70)
    return replace(
        track,
        track_id=track_id,
        duration_ms=seconds * 1000 + rng.randint(0, 999),
        bitrate_kbps=bitrate,
        size_bytes=seconds * bitrate * 125,
        play_count=(plays := rng.choice((0, 0, 1, 3, 8, 21, 60)) + pending),
        pending_plays=pending,
        rating=rng.choice((0, 0, 0, 60, 80, 100)),
        has_artwork=rng.random() > 0.15,
        location=f"iPod_Control/Music/F{track_id % 50:02d}/{track_id:04d}.{suffix}",
        last_played=int(time.time() - days_ago * 86_400) if plays else 0,
        skips=habits.choice((0, 0, 0, 0, 1, 2, 5)),
    )
