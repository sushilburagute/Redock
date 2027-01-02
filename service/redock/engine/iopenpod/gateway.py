"""The real iPod gateway, built on iOpenPod.

Reading never writes: see `redock.engine.iopenpod.guard`. Every write first saves
the plays waiting on the iPod, then is compared with what was approved.
"""

import hashlib
import io
import logging
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Self

from iOpenPod.app.library_write import PreparationCancelledError, WriteProgress
from iOpenPod.app.models.artwork import ArtworkRequest
from iOpenPod.app.models.device import ActiveIPod, DeviceReadiness
from iOpenPod.app.services.device_coordinator import (
    DeviceArtworkLoadError,
    DeviceCandidateNotFoundError,
    DeviceChangedError,
    DeviceCoordinationError,
    DeviceEjectError,
    DeviceLibraryLoadError,
    DeviceTrackExportError,
    SyncCleanupCompletedError,
    SyncRecoveryDeclinedError,
    SyncRecoveryRequiredError,
    SyncRecoveryRestoredError,
    SyncRestoredCleanupPendingError,
)
from iOpenPod.app.sync_execution import SyncExecutionStatus
from PIL import Image
from storage import (
    DeviceBusyError,
    FilesystemSessionError,
    HostPath,
    MountInspectionError,
    ReadOnlyFilesystemError,
    StorageCapacityError,
    StorageError,
)
from storage.media_processing import find_media_tool

from redock.engine.contract import (
    BackupInfo,
    DeviceEdit,
    DeviceGoneError,
    DeviceInfo,
    DeviceLibrary,
    EditPreview,
    EngineError,
    NewFile,
    Outcome,
    OutcomeStatus,
    Progress,
    ProgressCallback,
)
from redock.engine.edits import plan_edits
from redock.engine.errors import RecoveryNeededError
from redock.engine.iopenpod import adding, changes, convert
from redock.engine.iopenpod.backup import Backups
from redock.engine.iopenpod.guard import GuardedCoordinator, GuardedStorage
from redock.platform.words import APPLES_APP, SYSTEM

logger = logging.getLogger(__name__)

_GONE = "The iPod isn't connected any more. Plug it in and try again."
_CHANGED = "The iPod changed since it was loaded. Reload it and review the changes again."
_READ_ONLY = "Redock can only change an iPod Classic 6th gen. This iPod is read-only."
_STOPPED = "Stopped before the iPod changed."
_RESTORED = "Saving failed, so the earlier library was put back. Reload the iPod and try again."
_INTERRUPTED = "A change to this iPod was interrupted. Choose how to recover it."

_LABELS = (
    ("sync.prepare", "Preparing songs"),
    ("save.storage", "Writing to the iPod"),
    ("save.media_deletion", "Removing files"),
    ("save.recovery", "Putting the earlier library back"),
    ("save.cleanup", "Finishing"),
    ("sync.cleanup", "Finishing"),
    ("sync.helper", "Finishing"),
    ("database", "Building the new library"),
    ("draft", "Building the new library"),
)


@dataclass(frozen=True, slots=True)
class _Loaded:
    library: DeviceLibrary
    active: ActiveIPod


def _show(progress: ProgressCallback, value: Progress) -> None:
    try:
        progress(value)
    except Exception:
        # A display problem must not interrupt a write halfway.
        logger.exception("Progress couldn't be shown")


def _report(
    progress: ProgressCallback, name: Callable[[str], str] = lambda _item: ""
) -> Callable[[WriteProgress], None]:
    """`name` turns the engine's word for a file into the song's own."""

    def report(update: WriteProgress) -> None:
        label = next(
            (text for prefix, text in _LABELS if update.phase.startswith(prefix)),
            "Checking the iPod",
        )
        _show(
            progress,
            Progress(
                done=update.completed or 0,
                total=update.total or 0,
                label=label,
                item=name(update.current_item),
            ),
        )

    return report


@contextmanager
def _plain_errors() -> Iterator[None]:
    """Turn engine errors into ones the owner can act on, and log the original."""
    try:
        yield
    except EngineError:
        raise
    except (DeviceCoordinationError, StorageError, OSError, ValueError) as error:
        logger.warning("Engine error", exc_info=error)
        raise _explain(error) from error


def _explain(error: BaseException) -> EngineError:
    if isinstance(error, SyncRecoveryRequiredError):
        return RecoveryNeededError(_INTERRUPTED, error.recovery_path)
    causes = [error]
    while (cause := causes[-1].__cause__) is not None:
        causes.append(cause)
    for cause in causes:
        match cause:
            case DeviceCandidateNotFoundError() | MountInspectionError():
                return DeviceGoneError(_GONE)
            case FilesystemSessionError():
                return DeviceGoneError(_GONE)
            case StorageCapacityError():
                return EngineError(
                    "There isn't enough free space on the iPod. "
                    "Remove some songs and try again."
                )
            case DeviceBusyError():
                return EngineError("Another app is changing this iPod. Close it and try again.")
            case ReadOnlyFilesystemError():
                return EngineError(
                    f"{SYSTEM} won't let Redock write to this iPod. "
                    "Unplug it, reconnect it and try again."
                )
            case DeviceEjectError():
                return EngineError(
                    "The iPod couldn't be ejected. Close apps that are using it and try again."
                )
            case DeviceLibraryLoadError():
                return EngineError(
                    "The iPod's library can't be read. "
                    f"Sync it with {APPLES_APP}, then try again."
                )
            case DeviceChangedError():
                return EngineError(_CHANGED)
    return EngineError("The iPod couldn't be used. Unplug it, reconnect it and try again.")


class IOpenPodGateway:
    """Implements `EngineGateway` for a real or simulated iPod.

    Safe to call from several threads: one operation runs at a time.
    """

    def __init__(
        self,
        *,
        platform: Callable[[], Any],
        data_dir: Path,
        find_tool: adding.FindTool = find_media_tool,
    ) -> None:
        """Nothing touches `platform` or `data_dir` until the first operation.

        `data_dir` holds the locks and the copies needed to recover an interrupted
        write, so it must stay the same between runs.
        """
        self._lock = threading.RLock()
        self._platform = platform
        self._data_dir = data_dir
        self._find_tool = find_tool
        self._opened: GuardedCoordinator | None = None
        self._loaded: _Loaded | None = None
        self._names: dict[str, str] = {}

    @classmethod
    def create(cls, data_dir: Path) -> Self:
        """Use this PC's drives. They are first looked at by `discover`."""

        def native() -> Any:
            from storage.platform.native import native_platform_adapter

            return native_platform_adapter()

        return cls(platform=native, data_dir=data_dir)

    def discover(self) -> list[DeviceInfo]:
        with self._lock, _plain_errors():
            coordinator = self._coordinator()
            coordinator.discover_devices()
            return [self._info(record) for record in coordinator.records()]

    def load(self, device_id: str) -> DeviceLibrary:
        with self._lock:
            self._loaded = None
            self._loaded = self._read(device_id)
            return self._loaded.library

    def artwork(self, track_id: int) -> bytes | None:
        """Return the loaded iPod's own copy of a cover, as a JPEG."""
        with self._lock:
            loaded = self._require_loaded()
            track = next(
                (t for t in loaded.active.library.tracks if t.track_id == track_id), None
            )
            if track is None or not track.artwork_id:
                return None
            try:
                with _plain_errors():
                    image = self._coordinator().load_artwork(
                        ArtworkRequest(track.artwork_id, 320)
                    )
            except EngineError as error:
                if isinstance(error.__cause__, DeviceArtworkLoadError):
                    return None
                raise
            if image is None:
                return None
            buffer = io.BytesIO()
            Image.frombytes("RGB", (image.width, image.height), image.rgb888).save(
                buffer, "JPEG", quality=90
            )
            return buffer.getvalue()

    def copy_from_ipod(self, track_id: int, target: Path) -> None:
        with self._lock:
            loaded = self._require_loaded()
            track = next(
                (t for t in loaded.active.library.tracks if t.track_id == track_id), None
            )
            if track is None:
                raise EngineError("That song is no longer on the iPod. Reload the iPod.")
            try:
                self._coordinator().copy_track_to_host(track, HostPath(target))
            except DeviceTrackExportError as error:
                logger.warning("Copying a song failed", exc_info=error)
                raise EngineError(
                    f"“{track.title}” couldn't be copied from the iPod. Nothing was changed."
                ) from error

    def preview_edits(self, edits: Sequence[DeviceEdit]) -> EditPreview:
        with self._lock:
            loaded = self._require_loaded()
            planned = plan_edits(loaded.library, edits)
            preview = planned.preview
            if preview.problems or not edits:
                return preview
            try:
                changes.build_request(loaded.active, edits, planned)
            except EngineError as error:
                return replace(preview, problems=(str(error),))
            return preview

    def apply_edits(
        self,
        edits: Sequence[DeviceEdit],
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        with self._lock:
            loaded = self._require_writable()
            planned = plan_edits(loaded.library, edits)
            if planned.preview.problems:
                raise EngineError(" ".join(planned.preview.problems))
            new_playlist = any(p.playlist_id < 0 for p in planned.result.playlists)
            if not new_playlist and planned.preview == EditPreview():
                return Outcome(status=OutcomeStatus.UNCHANGED, message="Nothing to change.")
            changes.build_request(loaded.active, edits, planned)
            if cancel.is_set():
                return Outcome(status=OutcomeStatus.UNCHANGED, message=_STOPPED)

            def write(active: ActiveIPod) -> Outcome:
                request = changes.build_request(active, edits, planned)
                return self._save(request, changes.check_edits(planned), progress, cancel)

            return self._write(loaded, progress, write)

    def add_files(
        self,
        files: Sequence[NewFile],
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        with self._lock:
            loaded = self._require_writable()
            if not files:
                return Outcome(status=OutcomeStatus.UNCHANGED, message="Nothing to add.")
            try:
                with _plain_errors():
                    addition = adding.read_files(files, cancel, self._find_tool)
            except PreparationCancelledError:
                return Outcome(status=OutcomeStatus.UNCHANGED, message=_STOPPED)
            return self._write(
                loaded, progress, lambda active: self._add(active, addition, progress, cancel)
            )

    def recover(self, journal: str, *, keep_current: bool) -> Outcome:
        """Finish an interrupted write, by restoring the earlier library or keeping this one."""
        with self._lock:
            coordinator = self._coordinator()
            self._loaded = None
            with _plain_errors():
                coordinator.discover_devices()
                records = coordinator.records()
                if not records:
                    raise DeviceGoneError(_GONE)
                interrupted = [
                    record
                    for record in records
                    if record.candidate.readiness is DeviceReadiness.SYNC_RECOVERY_REQUIRED
                ]
                backups = self._backups()
                if not (keep_current and interrupted):
                    finished = backups.finish(journal)
                    if finished is not None:
                        return finished
                if not interrupted:
                    raise EngineError(
                        "There is nothing to recover on this iPod. Reload it to see its songs."
                    )
                if not all(self._info(record).supported for record in interrupted):
                    raise EngineError(_READ_ONLY)
                try:
                    with coordinator.writing():
                        if keep_current:
                            coordinator.keep_sync_contents(journal)
                        else:
                            coordinator.recover_sync_journal(journal)
                except (
                    SyncRecoveryDeclinedError,
                    SyncRecoveryRestoredError,
                    SyncRestoredCleanupPendingError,
                ) as error:
                    logger.warning("Recovery finished with a warning", exc_info=error)
                except StorageError as error:
                    if not keep_current and (folder := backups.missing_folder()):
                        raise EngineError(
                            f"Redock needs the backups in “{folder}” to put the earlier "
                            "library back. Connect that drive, open the folder under "
                            "backups and try again, or keep the iPod as it is now."
                        ) from error
                    raise
                if keep_current:
                    backups.forget(journal)
            if keep_current:
                return Outcome(
                    status=OutcomeStatus.SAVED, message="The iPod was kept as it is now."
                )
            return Outcome(
                status=OutcomeStatus.RESTORED, message="The earlier library was put back."
            )

    def eject(self) -> None:
        with self._lock:
            loaded = self._require_loaded()
            self._loaded = None
            with _plain_errors():
                self._coordinator().eject_active_ipod(loaded.active)

    def close(self) -> None:
        with self._lock:
            self._loaded = None
            if self._opened is not None:
                self._opened.close()
                self._opened = None

    def back_up(
        self, folder: Path, progress: ProgressCallback, cancel: threading.Event
    ) -> BackupInfo:
        with self._lock:
            loaded = self._require_loaded()
            device_id = loaded.library.device.device_id
            current = self._read(device_id)
            if current.library.fingerprint == loaded.library.fingerprint:
                self._loaded = current
            with _plain_errors():
                return self._backups(progress).back_up(
                    current.active, device_id, folder, cancel
                )

    def list_backups(self, folder: Path) -> list[BackupInfo]:
        with self._lock, _plain_errors():
            return self._backups().list_backups(folder)

    def restore(
        self,
        folder: Path,
        backup_id: str,
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        """Waiting plays aren't saved first: the copy made before restoring has them."""
        with self._lock:
            loaded = self._require_writable()
            try:
                with _plain_errors():
                    return self._backups(progress).restore(
                        loaded.active, folder, backup_id, cancel
                    )
            finally:
                self._reload(loaded.library.device.device_id)

    def _coordinator(self) -> GuardedCoordinator:
        if self._opened is None:
            self._opened = GuardedCoordinator(
                GuardedStorage(
                    self._platform(),
                    writer_lock_directory=self._data_dir / "locks",
                    transaction_recovery_directory=self._data_dir / "recovery",
                )
            )
        return self._opened

    def _backups(self, progress: ProgressCallback = lambda _: None) -> Backups:
        return Backups(
            self._coordinator(), self._data_dir, lambda value: _show(progress, value)
        )

    def _info(self, record: Any) -> DeviceInfo:
        """Describe an iPod, using the name in its library once that is known."""
        return convert.device_info(record, self._names.get(convert.device_id(record), ""))

    def _find(self, device_id: str) -> Any:
        coordinator = self._coordinator()
        coordinator.discover_devices()
        for record in coordinator.records():
            if convert.device_id(record) == device_id:
                return record
        raise DeviceGoneError(_GONE)

    def _read(self, device_id: str) -> _Loaded:
        with _plain_errors():
            coordinator = self._coordinator()
            record = self._find(device_id)
            # Opening an interrupted iPod raises an error that names its journal.
            interrupted = record.candidate.readiness is DeviceReadiness.SYNC_RECOVERY_REQUIRED
            problem = self._info(record).problem
            if problem is not None and not interrupted:
                raise EngineError(problem)
            active = coordinator.select_device(record.candidate.id)
            self._names[device_id] = active.library.device_name
            snapshot, sidecars = coordinator.library_with_pending_plays()
            saved = {track.track_id: track.play_count for track in active.library.tracks}
            digest = hashlib.sha256(active.database_fingerprint.sha256.encode())
            if active.artwork_database_fingerprint is not None:
                digest.update(active.artwork_database_fingerprint.sha256.encode())
            for sidecar in sorted(sidecars, key=lambda item: item.name):
                digest.update(sidecar.name.encode() + b"\0")
                digest.update(hashlib.sha256(sidecar.data).digest())
            library = DeviceLibrary(
                device=self._info(self._find_open(device_id)),
                tracks=tuple(
                    convert.device_track(track, saved[track.track_id])
                    for track in snapshot.tracks
                ),
                playlists=convert.device_playlists(active.library),
                fingerprint=digest.hexdigest(),
            )
            return _Loaded(library, active)

    def _find_open(self, device_id: str) -> Any:
        return next(
            record
            for record in self._coordinator().records()
            if convert.device_id(record) == device_id
        )

    def _require_loaded(self) -> _Loaded:
        if self._loaded is None:
            raise EngineError("No iPod is loaded. Open the iPod and try again.")
        return self._loaded

    def _require_writable(self) -> _Loaded:
        """Check that the loaded iPod may be changed and hasn't been since."""
        loaded = self._require_loaded()
        if not loaded.library.device.supported:
            raise EngineError(_READ_ONLY)
        current = self._read(loaded.library.device.device_id)
        if current.library.fingerprint != loaded.library.fingerprint:
            raise EngineError(_CHANGED)
        self._loaded = current
        return current

    def _write(
        self,
        loaded: _Loaded,
        progress: ProgressCallback,
        write: Callable[[ActiveIPod], Outcome],
    ) -> Outcome:
        """Save waiting plays, make one change, then read the iPod again."""
        device_id = loaded.library.device.device_id
        coordinator = self._coordinator()
        _show(progress, Progress(done=0, total=0, label="Saving recent plays"))
        try:
            with _plain_errors():
                with coordinator.writing(changes.check_plays_only(loaded.library.tracks)):
                    if coordinator.sync_cleanup_path:
                        coordinator.cleanup_sync_journal(coordinator.sync_cleanup_path)
                    active = coordinator.select_device(
                        self._find(device_id).candidate.id, reconcile_sidecars=True
                    )
                merged = [convert.device_track(track) for track in active.library.tracks]
                expected = [replace(t, pending_plays=0) for t in loaded.library.tracks]
                if merged != expected:
                    raise EngineError(_CHANGED)
                return write(active)
        finally:
            self._reload(device_id)

    def _reload(self, device_id: str) -> None:
        self._loaded = None
        try:
            self._loaded = self._read(device_id)
        except EngineError as error:
            # The result of the write matters more than this refresh.
            logger.warning("The iPod couldn't be read again after a write: %s", error)

    def _save(
        self,
        request: Any,
        check: Any,
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        coordinator = self._coordinator()
        report = _report(progress)
        try:
            review = coordinator.prepare_library(request, report, cancel)
            if review.result.prepared is None:
                return Outcome(
                    status=OutcomeStatus.UNCHANGED,
                    message=changes.first_problem(review.result.issues),
                )
            with coordinator.writing(check):
                saved = coordinator.save_library(review, request.source, report, cancel)
                if saved.active is not None:
                    return Outcome(
                        status=OutcomeStatus.SAVED, message=self._warnings(saved.issues)
                    )
                return self._after_failed_save(request.source, saved, cancel)
        except PreparationCancelledError:
            return Outcome(status=OutcomeStatus.UNCHANGED, message=_STOPPED)

    def _after_failed_save(
        self, active: ActiveIPod, saved: Any, cancel: threading.Event
    ) -> Outcome:
        """Put the earlier library back now, while the iPod is still connected."""
        problem = changes.first_problem(saved.issues)
        codes = {issue.code for issue in saved.issues}
        untouched = Outcome(
            status=OutcomeStatus.UNCHANGED, message=_STOPPED if cancel.is_set() else problem
        )
        if not saved.recovery_path:
            return untouched
        try:
            self._coordinator().recover_failed_sync(active, saved.recovery_path)
        except (SyncCleanupCompletedError, SyncRestoredCleanupPendingError) as error:
            logger.warning("Recovery finished with a warning", exc_info=error)
        except (DeviceCoordinationError, StorageError, OSError) as error:
            logger.warning("Recovery failed", exc_info=error)
            return Outcome(
                status=OutcomeStatus.NEEDS_RECOVERY,
                message=_INTERRUPTED,
                journal=saved.recovery_path,
            )
        if "save.recovery_required" in codes:
            return Outcome(status=OutcomeStatus.RESTORED, message=_RESTORED)
        return untouched

    def _add(
        self,
        active: ActiveIPod,
        addition: adding.Addition,
        progress: ProgressCallback,
        cancel: threading.Event,
    ) -> Outcome:
        coordinator = self._coordinator()
        check = changes.check_additions(addition.locations, len(addition.keys))
        with coordinator.writing(check, addition.keep_only_new_songs):
            result = adding.add(
                coordinator,
                active,
                addition,
                self._find_tool,
                _report(progress, addition.song_named),
                cancel,
            )
            refusal = coordinator.refusal
        codes = {issue.code for issue in result.issues}
        if result.status is SyncExecutionStatus.RECOVERY_REQUIRED:
            return Outcome(
                status=OutcomeStatus.NEEDS_RECOVERY,
                message=_INTERRUPTED,
                journal=result.recovery_path,
            )
        if result.active is not None:
            return Outcome(
                status=OutcomeStatus.SAVED,
                message=self._warnings(result.issues),
                added={
                    addition.keys[addition.locations[track.metadata.location]]: track.track_id
                    for track in result.active.library.tracks
                    if track.metadata.location in addition.locations
                },
            )
        problem = changes.first_problem(result.issues)
        if cancel.is_set():
            return Outcome(status=OutcomeStatus.UNCHANGED, message=_STOPPED)
        if "sync.restored" in codes and "save.recovery_required" in codes:
            return Outcome(status=OutcomeStatus.RESTORED, message=_RESTORED)
        if missing := addition.missing():
            if "sync.tools_unavailable" not in codes:
                names = ", ".join(f"“{name}”" for name in missing[:5])
                problem = (
                    f"Nothing was added, because {names} can't be prepared for the iPod. "
                    "Leave it out or replace the file, then try again."
                )
        elif refusal is not None:
            raise refusal
        return Outcome(status=OutcomeStatus.UNCHANGED, message=problem)

    @staticmethod
    def _warnings(issues: Sequence[Any]) -> str:
        """Mention only what the owner needs to know about a saved change."""
        codes = {issue.code for issue in issues}
        for issue in issues:
            logger.info("Engine: %s: %s %s", issue.code, issue.message, issue.detail)
        notes = []
        if any("flush" in code for code in codes):
            notes.append("Eject the iPod in Redock before you unplug it.")
        if any("media_deletion" in code for code in codes):
            notes.append("Some removed files are still taking up space on the iPod.")
        if any("artwork" in code or "cover" in code for code in codes):
            notes.append("Some covers couldn't be added.")
        return " ".join(notes)
