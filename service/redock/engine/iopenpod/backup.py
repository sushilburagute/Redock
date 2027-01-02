"""Backs up a whole iPod to a folder and restores it, using iOpenPod's backup archive.

The engine stores each different file once, copies only files that are new or changed
since the last backup, and checks every file's hash before it restores anything.

A restore first copies the iPod as it is now into the same folder. If the restore is
cut off, that copy is what puts the iPod back, so Redock remembers the folder until the
restore is finished.
"""

import contextlib
import json
import logging
import shutil
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from iOpenPod.app.backups import (
    BackupError,
    BackupProgress,
    BackupReason,
    BackupRepository,
    BackupService,
    BackupStage,
    RestoreRecoveryOutcome,
)
from iOpenPod.app.backups.outcomes import (
    BackupFailure,
    BackupFailureCode,
    CaptureCancelled,
    CaptureCreated,
    CaptureFailed,
    CaptureUnchanged,
    RestoreCancelled,
    RestoreCompleted,
    RestoreIncomplete,
    RestorePreMutationFailure,
    RestoreRecovered,
    RestoreUnchanged,
)
from iOpenPod.app.backups.repository import _AUTOMATIC_SAFETY_CHECKPOINT_LIMIT
from iOpenPod.app.backups.scope import UnsupportedBackupEntryError, enumerate_backup_files
from iOpenPod.app.models.device import ActiveIPod
from iOpenPod.app.services.device_coordinator import (
    DeviceAccessError,
    DeviceCoordinationError,
    _backup_device_context,
)
from storage import (
    AccessMode,
    AtomicHostFile,
    HostPath,
    HostPathOnPhysicalDeviceError,
    StorageError,
)

from redock.engine.contract import (
    BackupInfo,
    BackupStoppedError,
    DeviceGoneError,
    EngineError,
    Outcome,
    OutcomeStatus,
    Progress,
)
from redock.engine.iopenpod import convert
from redock.engine.iopenpod.guard import GuardedCoordinator
from redock.platform.words import COMPUTER, SYSTEM

logger = logging.getLogger(__name__)

NAMES_FILE = "redock-ipods.json"
"""Links the engine's archive names to Redock's iPod IDs. Losing it is harmless."""

_UNFINISHED_FILE = "unfinished-restores.json"
_SLACK_PER_FILE = 64 * 1024
"""Room for each file's rounding up to whole disk blocks and its line in the list."""
_SLACK = 16 * 1024 * 1024

_STOPPED = "The backup was stopped. Earlier backups are unchanged."
_STOPPED_RESTORE = "Stopped before the iPod changed."
_RESTORE_SAVED = "The backup was restored."
_RESTORE_UNDONE = "The restore didn't finish, so the earlier library was put back."
_RESTORE_INTERRUPTED = (
    "The restore was interrupted. Keep the backup folder connected, "
    "then choose how to recover the iPod."
)
_DAMAGED = "This backup is damaged, so nothing was restored. Choose another backup."
_BUSY = "Another app is using this iPod or backup folder. Close it and try again."

_DISCONNECTED = {
    BackupFailureCode.DEVICE_UNAVAILABLE,
    BackupFailureCode.DEVICE_CHANGED,
    # Redock checks the folder first, so by now this only means the iPod is gone.
    BackupFailureCode.UNSAFE_DESTINATION,
}

_STAGES = {
    BackupStage.SCANNING: "Looking at the iPod's files",
    BackupStage.CAPTURING: "Copying the iPod",
    BackupStage.APPLYING: "Restoring the backup",
}


@dataclass(frozen=True, slots=True)
class _Backup:
    info: BackupInfo
    archive: str
    snapshot: str
    manifest: Any
    """The engine's list of files, or None when it can't be read."""


class _DirectDevices:
    """Lets the engine reach an iPod it won't open while a restore is unfinished."""

    def __init__(self, coordinator: GuardedCoordinator, record: Any) -> None:
        self._storage = coordinator._guarded_storage
        self._record = record
        candidate = record.candidate
        self.context = _backup_device_context(
            SimpleNamespace(  # type: ignore[arg-type,unused-ignore]
                record=record,
                active_ipod=SimpleNamespace(
                    profile=candidate.profile, display_name=candidate.display_name
                ),
            )
        )

    @contextmanager
    def backup_session(
        self, _expected: object, backup_root: Path, *, access: AccessMode
    ) -> Iterator[tuple[Any, Any]]:
        volume = self._record.mounted_volume
        self._storage.require_host_path_off_physical_device(HostPath(backup_root), volume)
        with self._storage.open_session(volume, access=access) as session:
            yield self.context, session


class Backups:
    """Everything here runs under the gateway's lock, on the iPod it has open."""

    def __init__(
        self,
        coordinator: GuardedCoordinator,
        data_dir: Path,
        show: Callable[[Progress], None],
    ) -> None:
        self._coordinator = coordinator
        self._service = BackupService(coordinator)
        self._unfinished = AtomicHostFile(data_dir / _UNFINISHED_FILE)
        self._show = show

    def back_up(
        self, active: ActiveIPod, device_id: str, folder: Path, cancel: threading.Event
    ) -> BackupInfo:
        self._require_safe_folder(folder)
        if any(backup.manifest is None for backup in _read_backups(folder)):
            # The engine adds nothing beside a damaged backup, and says so only later.
            raise EngineError(
                "A backup in this folder is damaged, so nothing can be added to it. "
                "Choose another folder."
            )
        if cancel.is_set():
            raise BackupStoppedError(_STOPPED)
        repository = BackupRepository(folder)
        with self._coordinator.backup_session(active, folder, access=AccessMode.READ_ONLY) as (
            context,
            session,
        ):
            key = repository.resolve_archive_key(context.identity).value
            _require_folder_space(folder, _list_files(session), key)
        _remember_ipod(folder, key, device_id)
        outcome = self._capture(active, folder, cancel, force=False)
        if isinstance(outcome, CaptureUnchanged):
            existing = _find(folder, f"{key}~{outcome.snapshot_id}")
            if existing is not None and not existing.info.before_restore:
                return existing.info
            # The engine deletes its own pre-restore copies later. The owner asked
            # for a backup that stays.
            outcome = self._capture(active, folder, cancel, force=True)
        if isinstance(outcome, CaptureCancelled):
            raise BackupStoppedError(_STOPPED)
        if isinstance(outcome, CaptureFailed):
            raise _explain_backup(outcome.failure)
        assert isinstance(outcome, CaptureCreated)
        made = _find(folder, f"{key}~{outcome.snapshot.id}")
        if made is None:
            raise EngineError("The backup can't be read back. Try again in another folder.")
        return made.info

    def restore(
        self, active: ActiveIPod, folder: Path, backup_id: str, cancel: threading.Event
    ) -> Outcome:
        self._require_safe_folder(folder)
        chosen = _find(folder, backup_id)
        if chosen is None:
            raise EngineError(
                "That backup isn't in this folder any more. Refresh the list and choose again."
            )
        if not chosen.info.complete:
            raise EngineError(_DAMAGED)
        if cancel.is_set():
            return Outcome(status=OutcomeStatus.UNCHANGED, message=_STOPPED_RESTORE)
        with self._coordinator.writing():
            self._prepare_restore(active, folder, chosen)
            self._note_unfinished(folder)
            progress = _RestoreProgress(self._show)
            self._show(Progress(done=0, total=0, label="Checking the backup"))
            outcome = self._service.restore_snapshot(
                folder,
                active,
                device_id=chosen.archive,
                snapshot_id=chosen.snapshot,
                progress=progress,
                cancelled=cancel.is_set,
            )
            result = self._restore_result(outcome, folder, progress, cancel)
        if result.status is not OutcomeStatus.NEEDS_RECOVERY:
            self._forget_unfinished(folder)
        return result

    def finish(self, journal: str) -> Outcome | None:
        """Complete or undo the interrupted restore `journal` belongs to, if it is one."""
        folder = self._folder_of(journal)
        if folder is None:
            return None
        with self._coordinator.writing():
            result = self._resolve(folder, journal)
        if result is None:
            raise EngineError(
                "The earlier library couldn't be put back. Keep the iPod and the backup "
                "folder connected and try again, or keep the iPod as it is now."
            )
        self._forget_unfinished(folder)
        return result

    def forget(self, journal: str) -> None:
        """Let go of an interrupted restore after the owner kept the iPod as it is."""
        folder = self._folder_of(journal)
        if folder is not None:
            _clear_recovery(folder, journal)
            self._forget_unfinished(folder)

    def missing_folder(self) -> Path | None:
        """Return a folder an unfinished restore needs that isn't connected."""
        return next((item for item in self._unfinished_folders() if not item.is_dir()), None)

    def list_backups(self, folder: Path) -> list[BackupInfo]:
        _require_folder(folder)
        backups = [backup.info for backup in _read_backups(folder)]
        if _recoveries(folder):
            # The drive may have a new letter since the restore was interrupted.
            self._note_unfinished(folder)
        return sorted(backups, key=lambda item: (item.created, item.backup_id), reverse=True)

    def _require_safe_folder(self, folder: Path) -> None:
        _require_folder(folder)
        try:
            self._coordinator.require_backup_host_paths(folder)
        except DeviceAccessError as error:
            if isinstance(error.__cause__, HostPathOnPhysicalDeviceError):
                raise EngineError(
                    f"This folder is on the iPod itself. Choose a folder on this {COMPUTER} "
                    "or on another drive."
                ) from error
            raise EngineError(
                "Redock can't tell which drive this folder is on. "
                f"Choose a folder on this {COMPUTER}."
            ) from error

    def _capture(
        self, active: ActiveIPod, folder: Path, cancel: threading.Event, *, force: bool
    ) -> Any:
        return self._service.create_snapshot(
            folder,
            active,
            max_backups=0,
            progress=lambda value: self._show(_progress(value)),
            cancelled=cancel.is_set,
            force=force,
        )

    def _prepare_restore(self, active: ActiveIPod, folder: Path, chosen: _Backup) -> None:
        """Refuse what can't work before the long copy starts."""
        if self._coordinator.sync_cleanup_path:
            self._coordinator.cleanup_sync_journal(self._coordinator.sync_cleanup_path)
        with self._coordinator.backup_session(active, folder, access=AccessMode.READ_WRITE) as (
            context,
            session,
        ):
            # The iPod's database is signed for one iPod, so another can't use it.
            if not chosen.manifest.identity.matches(context.identity):
                raise EngineError(
                    "This backup is from a different iPod. Choose a backup of this iPod."
                )
            for recovery in _recoveries(folder):
                if not recovery.current_identity.matches(context.identity):
                    raise EngineError(
                        "A restore of another iPod from this folder was interrupted. "
                        "Connect that iPod and recover it first."
                    )
                if not session.has_transaction(recovery.operation_journal):
                    # This iPod has nothing left to undo, so the record is out of date.
                    _clear_recovery(folder, str(recovery.operation_journal))
            if not session.flush().complete:
                # Without this the engine would stop partway and need recovery.
                raise EngineError(
                    f"{SYSTEM} can't confirm that changes reach this iPod. "
                    "Unplug it, reconnect it and try again."
                )
            files = _list_files(session)
            _require_folder_space(folder, files, chosen.archive)
            _require_ipod_space(session, files, chosen.manifest.files)

    def _restore_result(
        self,
        outcome: Any,
        folder: Path,
        progress: "_RestoreProgress",
        cancel: threading.Event,
    ) -> Outcome:
        match outcome:
            case RestoreCompleted():
                return Outcome(status=OutcomeStatus.SAVED, message=_RESTORE_SAVED)
            case RestoreUnchanged():
                return Outcome(
                    status=OutcomeStatus.UNCHANGED,
                    message="The iPod already matches this backup.",
                )
            case RestoreCancelled():
                return Outcome(status=OutcomeStatus.UNCHANGED, message=_STOPPED_RESTORE)
            case RestorePreMutationFailure():
                raise _explain_restore(outcome, copying=progress.copying)
        if isinstance(outcome, RestoreIncomplete):
            journal = str(outcome.recovery_journal)
            logger.warning("Restore stopped partway: %s", outcome.failure.detail)
        else:
            # Everything was copied, but Windows didn't confirm it. Only one restore
            # can be unfinished in a folder.
            journal = str(_recoveries(folder)[0].operation_journal)
        result = self._resolve(folder, journal)
        if result is None:
            return Outcome(
                status=OutcomeStatus.NEEDS_RECOVERY,
                message=_RESTORE_INTERRUPTED,
                journal=journal,
            )
        if result.status is OutcomeStatus.RESTORED and not progress.changed_ipod:
            return Outcome(
                status=OutcomeStatus.UNCHANGED,
                message=_STOPPED_RESTORE
                if cancel.is_set()
                else "The restore couldn't start, so the iPod wasn't changed. Try again.",
            )
        return result

    def _resolve(self, folder: Path, journal: str) -> Outcome | None:
        """Ask the engine to finish a restore or undo it. None means it still needs that."""
        try:
            self._coordinator.discover_devices()
            recovery = next(
                item for item in _recoveries(folder) if str(item.operation_journal) == journal
            )
            devices = next(
                item
                for item in self._supported_devices()
                if item.context.identity.matches(recovery.current_identity)
            )
            outcome = BackupService(devices).recover_restore(
                folder,
                None,
                recovery_id=recovery.id,
                progress=lambda value: self._show(
                    Progress(
                        done=value.current,
                        total=value.total,
                        label="Putting the earlier library back",
                    )
                ),
            )
        except StopIteration:
            return None
        except (BackupError, DeviceCoordinationError, StorageError, OSError) as error:
            logger.warning("An interrupted restore couldn't be resolved", exc_info=error)
            return None
        if isinstance(outcome, RestoreCompleted):
            return Outcome(status=OutcomeStatus.SAVED, message=_RESTORE_SAVED)
        if isinstance(outcome, RestoreRecovered):
            return Outcome(status=OutcomeStatus.RESTORED, message=_RESTORE_UNDONE)
        logger.warning("An interrupted restore couldn't be resolved: %r", outcome)
        return None

    def _supported_devices(self) -> Iterator[_DirectDevices]:
        for record in self._coordinator.records():
            if convert.device_info(record).supported:
                yield _DirectDevices(self._coordinator, record)

    def _folder_of(self, journal: str) -> Path | None:
        for folder in self._unfinished_folders():
            with contextlib.suppress(EngineError):
                if any(str(r.operation_journal) == journal for r in _recoveries(folder)):
                    return folder
        return None

    def _unfinished_folders(self) -> list[Path]:
        try:
            names = json.loads(self._unfinished.read_bytes() or b"[]")
        except ValueError:
            return []
        return [Path(name) for name in names]

    def _note_unfinished(self, folder: Path) -> None:
        self._save_unfinished([*self._unfinished_folders(), folder.resolve()])

    def _forget_unfinished(self, folder: Path) -> None:
        gone = folder.resolve()
        self._save_unfinished([item for item in self._unfinished_folders() if item != gone])

    def _save_unfinished(self, folders: list[Path]) -> None:
        names = list(dict.fromkeys(str(item) for item in folders))
        self._unfinished.replace_bytes(json.dumps(names).encode())


class _RestoreProgress:
    """Shows a restore's progress, and remembers how far it got."""

    def __init__(self, show: Callable[[Progress], None]) -> None:
        self._show = show
        self.copying = False
        """The backup passed its check, and the iPod is being copied."""
        self.changed_ipod = False

    def __call__(self, value: BackupProgress) -> None:
        self.copying = True
        if value.stage is BackupStage.APPLYING:
            self.changed_ipod = self.changed_ipod or value.current > 0
            self._show(_progress(value))
        elif value.stage is BackupStage.CAPTURING:
            label = "Copying the iPod as it is now"
            self._show(Progress(done=value.current, total=value.total, label=label))


def _progress(value: BackupProgress) -> Progress:
    label = _STAGES.get(value.stage, "Finishing")
    return Progress(done=value.current, total=value.total, label=label)


def _require_folder(folder: Path) -> None:
    if not folder.is_dir():
        raise EngineError(
            f"The folder “{folder}” can't be found. Connect its drive or choose another folder."
        )


@contextmanager
def _readable_archive() -> Iterator[None]:
    try:
        yield
    except (BackupError, StorageError, OSError) as error:
        logger.warning("A backup folder couldn't be read", exc_info=error)
        raise EngineError(
            "The backups in this folder can't be read. Check that its drive is connected "
            "and no other app is using it, or choose another folder."
        ) from error


def _recoveries(folder: Path) -> tuple[Any, ...]:
    with _readable_archive():
        return tuple(BackupRepository(folder).list_restore_recoveries())


def _clear_recovery(folder: Path, journal: str) -> None:
    for recovery in _recoveries(folder):
        if str(recovery.operation_journal) == journal:
            with _readable_archive():
                BackupRepository(folder).clear_restore_recovery(
                    recovery.id, RestoreRecoveryOutcome.VERIFIED_RECOVERY
                )


def _find(folder: Path, backup_id: str) -> _Backup | None:
    return next((b for b in _read_backups(folder) if b.info.backup_id == backup_id), None)


def _read_backups(folder: Path) -> list[_Backup]:
    with _readable_archive():
        repository = BackupRepository(folder)
        names = _ipod_names(folder)
        sizes: dict[str, int | None] = {}
        backups = []
        for device in repository.list_devices():
            automatic = 0
            for snapshot in repository.list_snapshots(device.device_id):
                before_restore = snapshot.reason is BackupReason.PRE_RESTORE_SAFETY
                automatic += before_restore
                if before_restore and automatic >= _AUTOMATIC_SAFETY_CHECKPOINT_LIMIT:
                    # Restoring makes another of these, and the engine then deletes the
                    # oldest. Offering that one would delete it in the middle of its restore.
                    continue
                manifest = _manifest(repository, device.device_id, snapshot)
                files = () if manifest is None else manifest.files
                info = BackupInfo(
                    backup_id=f"{device.device_id}~{snapshot.id}",
                    device_id=names.get(device.device_id, device.device_id),
                    device_name=snapshot.device_name if manifest else device.device_name,
                    created=_created(snapshot.timestamp),
                    songs=sum(_is_song(item.path_parts) for item in files),
                    size_bytes=snapshot.total_size,
                    complete=manifest is not None
                    and all(_is_stored(repository, item.content, sizes) for item in files),
                    before_restore=before_restore,
                )
                backups.append(_Backup(info, device.device_id, snapshot.id, manifest))
        return backups


def _manifest(repository: BackupRepository, archive: str, snapshot: Any) -> Any:
    if not snapshot.is_valid:
        return None
    return repository._read_manifest(repository._coerce_existing_key(archive), snapshot.id)


def _is_song(path: tuple[str, ...]) -> bool:
    return [part.casefold() for part in path[:2]] == ["ipod_control", "music"]


def _is_stored(
    repository: BackupRepository, content: Any, sizes: dict[str, int | None]
) -> bool:
    """Check that a file's copy is there. Its hash is checked before any restore."""
    if content.sha256 not in sizes:
        try:
            sizes[content.sha256] = repository._object_path(content.sha256).stat().st_size
        except FileNotFoundError:
            sizes[content.sha256] = None
    return bool(sizes[content.sha256] == content.size)


def _created(timestamp: str) -> int:
    """Read the engine's time. A damaged backup only has the one in its file name."""
    try:
        return int(datetime.fromisoformat(timestamp).timestamp())
    except ValueError:
        pass
    try:
        return int(datetime.fromisoformat(timestamp.rpartition("-")[0]).timestamp())
    except ValueError:
        return 0


def _ipod_names(folder: Path) -> dict[str, str]:
    try:
        names = json.loads((folder / NAMES_FILE).read_bytes())
    except (FileNotFoundError, ValueError):
        return {}
    if not isinstance(names, dict):
        return {}
    return {key: value for key, value in names.items() if isinstance(value, str)}


def _remember_ipod(folder: Path, archive: str, device_id: str) -> None:
    names = _ipod_names(folder)
    if names.get(archive) != device_id:
        content = json.dumps({**names, archive: device_id}, indent=2)
        AtomicHostFile(folder / NAMES_FILE).replace_bytes(content.encode())


def _list_files(session: Any) -> tuple[Any, ...]:
    try:
        return tuple(enumerate_backup_files(session))
    except UnsupportedBackupEntryError as error:
        raise EngineError(
            "This iPod has a shortcut or special file that can't be backed up. "
            "Remove it and try again."
        ) from error


def _require_folder_space(folder: Path, files: tuple[Any, ...], archive: str) -> None:
    """Allow for every file that no earlier backup of this iPod has."""
    saved = {
        (item.path_parts, item.content.size, item.modified_ns)
        for backup in _read_backups(folder)
        if backup.archive == archive and backup.info.complete
        for item in backup.manifest.files
    }
    new = [f.size for f in files if (f.path.parts, f.size, f.modified_ns) not in saved]
    # Each file is copied beside the archive before it joins it.
    largest = max((item.size for item in files), default=0)
    needed = sum(new) + largest + _SLACK_PER_FILE * len(files) + _SLACK
    free = shutil.disk_usage(folder).free
    if free < needed:
        raise EngineError(
            f"The backup folder needs {_size(needed)} free, but has {_size(free)}. "
            "Free up some space or choose another folder."
        )


def _require_ipod_space(session: Any, files: tuple[Any, ...], wanted: tuple[Any, ...]) -> None:
    """Catch a restore that can't fit. The engine works out the exact need later."""
    now = {item.path.parts: item for item in files}
    growth = 0
    for item in wanted:
        before = now.get(item.path_parts)
        growth += item.content.size - (before.size if before is not None else 0)
    if session.free_space() < growth:
        raise _no_ipod_space()


def _no_ipod_space() -> EngineError:
    # The engine removes the songs that aren't in the backup last.
    return EngineError(
        "There isn't enough free space on the iPod to restore this backup. "
        "Remove some songs that aren't in the backup and try again. Nothing was changed."
    )


def _size(count: int) -> str:
    gigabytes = count / 1_000_000_000
    return f"{gigabytes:.1f} GB" if gigabytes >= 1 else f"{max(1, count // 1_000_000)} MB"


def _explain_backup(failure: BackupFailure) -> EngineError:
    logger.warning("Backup failed: %s: %s", failure.code, failure.detail)
    match failure.code:
        case code if code in _DISCONNECTED:
            return DeviceGoneError(
                "The iPod was disconnected, so the backup wasn't finished. "
                "Plug it in and try again. Earlier backups are unchanged."
            )
        case BackupFailureCode.ARCHIVE_INVALID | BackupFailureCode.SOURCE_CHANGED:
            return EngineError(
                "The iPod changed while it was being backed up. Close other apps that use "
                "it and try again. Earlier backups are unchanged."
            )
        case BackupFailureCode.ARCHIVE_BUSY:
            return EngineError(_BUSY)
    return EngineError(
        "The backup couldn't be finished. Check that the backup folder is connected and "
        "has free space, then try again. Earlier backups are unchanged."
    )


def _explain_restore(outcome: RestorePreMutationFailure, *, copying: bool) -> EngineError:
    failure = outcome.failure
    logger.warning("Restore refused: %s: %s", failure.code, failure.detail)
    match failure.code:
        case code if code in _DISCONNECTED:
            return DeviceGoneError(
                "The iPod was disconnected before anything was restored. "
                "Plug it in and try again."
            )
        case BackupFailureCode.INSUFFICIENT_SPACE if outcome.safety_snapshot_id:
            return _no_ipod_space()
        case BackupFailureCode.ARCHIVE_INVALID if not copying:
            return EngineError(_DAMAGED)
        case BackupFailureCode.ARCHIVE_INVALID | BackupFailureCode.SOURCE_CHANGED:
            return EngineError(
                "The iPod changed while the restore was starting. Close other apps that "
                "use it and try again. Nothing was restored."
            )
        case BackupFailureCode.ARCHIVE_BUSY:
            return EngineError(_BUSY)
    return EngineError(
        "The restore couldn't start, so the iPod wasn't changed. Check that the backup "
        "folder is connected and has free space, then try again."
    )
