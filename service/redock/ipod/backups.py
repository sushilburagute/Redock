"""Manual backups of the iPod. Started only by the owner, never by Redock or Claude."""

from collections.abc import Callable
from pathlib import Path

from redock.db.database import Database
from redock.engine.contract import (
    BackupInfo,
    BackupStoppedError,
    EngineError,
    EngineGateway,
    OutcomeStatus,
    Progress,
)
from redock.ipod.watcher import IPodWatcher
from redock.jobs.runner import Job, JobCancelledError, JobContext, JobFailedError, JobRunner
from redock.library.scan import Library

FOLDER = "backup_folder"


class Backups:
    def __init__(
        self,
        database: Database,
        gateway: EngineGateway,
        ipod: IPodWatcher,
        library: Library,
        jobs: JobRunner,
        conflicting_apps: Callable[[], list[str]],
    ) -> None:
        self._db = database
        self._gateway = gateway
        self._ipod = ipod
        self._library = library
        self._jobs = jobs
        self._conflicting_apps = conflicting_apps

    def folder(self) -> Path | None:
        saved = self._db.setting(FOLDER)
        return Path(saved) if saved else None

    def choose_folder(self, path: Path) -> None:
        if not path.is_absolute() or not path.is_dir():
            raise ValueError("That folder doesn't exist. Choose another one.")
        if (path / "iPod_Control").exists():
            raise ValueError("That folder is on an iPod. Choose one on another drive.")
        root = self._library.root()
        if root and path.resolve().is_relative_to(root.path.resolve()):
            raise ValueError("That folder is inside your music library. Choose one outside it.")
        self._db.set_setting(FOLDER, str(path))

    def all(self) -> list[BackupInfo]:
        folder = self.folder()
        if folder is None or not folder.is_dir():
            return []
        return self._gateway.list_backups(folder)

    def back_up(self) -> Job:
        folder = self._require_folder()

        def work(job: JobContext) -> str:
            try:
                with self._ipod.loaded():
                    made = self._gateway.back_up(folder, _reporter(job), job.cancel)
            except BackupStoppedError as error:
                raise JobCancelledError from error
            except EngineError as error:
                raise JobFailedError(str(error)) from error
            return f"Backed up {made.songs:,} songs."

        return self._jobs.start("backup", work)

    def restore(self, backup_id: str) -> Job:
        folder = self._require_folder()
        if apps := self._conflicting_apps():
            raise ValueError(f"Close {' and '.join(apps)} first.")

        def work(job: JobContext) -> str:
            try:
                with self._ipod.loaded():
                    outcome = self._gateway.restore(
                        folder, backup_id, _reporter(job), job.cancel
                    )
            except EngineError as error:
                raise JobFailedError(str(error)) from error
            finally:
                self._ipod.look(expect_changes=True)
            if outcome.status is not OutcomeStatus.SAVED:
                raise JobFailedError(outcome.message or "The iPod wasn't restored.")
            return outcome.message or "The iPod was restored."

        return self._jobs.start("restore", work)

    def _require_folder(self) -> Path:
        folder = self.folder()
        if folder is None:
            raise ValueError("Choose a folder for backups first.")
        if not folder.is_dir():
            raise ValueError(
                "The backup folder isn't there. Connect its drive, or choose another."
            )
        return folder


def _reporter(job: JobContext) -> Callable[[Progress], None]:
    return lambda step: job.report(step.done, step.total, step.label)
