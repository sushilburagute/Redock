"""Routes for the iPod itself: eject, back up, restore and recover. Interface only."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from redock.api.common import App
from redock.engine.contract import EngineError
from redock.status import JobInfo, job_info

router = APIRouter()
BUSY = "Redock is still using the iPod. Wait until it's done."


class Backup(BaseModel):
    id: str
    device_name: str
    this_ipod: bool
    """False for a backup of another iPod, which can't be restored onto this one."""
    created: int
    songs: int
    size_bytes: int
    complete: bool
    before_restore: bool


class BackupList(BaseModel):
    folder: str | None
    online: bool
    backups: list[Backup]
    last_result: JobInfo | None
    """How the latest backup or restore ended."""


class BackupFolder(BaseModel):
    path: str


class Recovery(BaseModel):
    keep_current: bool
    """False puts back the library from before the interruption."""


@router.post("/device/eject", status_code=204)
def eject_ipod(app: App) -> None:
    if app.using_ipod():
        raise HTTPException(409, BUSY)
    try:
        app.ipod.eject()
    except EngineError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/device/recover", status_code=204)
def recover_ipod(choice: Recovery, app: App) -> None:
    if app.using_ipod():
        raise HTTPException(409, BUSY)
    try:
        app.ipod.recover(keep_current=choice.keep_current)
    except EngineError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/device/lost-songs/seen", status_code=204)
def dismiss_lost_songs(app: App) -> None:
    app.ipod.forget_lost_songs()


@router.get("/backups")
def list_backups(app: App) -> BackupList:
    folder = app.backups.folder()
    device = app.ipod.device
    ended = [job for kind in ("backup", "restore") if (job := app.jobs.last(kind))]
    latest = max(ended, key=lambda job: job.id, default=None)
    # Read before the list. One that ends in between must not look done with no backup to show.
    last_result = job_info(latest) if latest else None
    try:
        found = app.backups.all()
    except EngineError as error:
        raise HTTPException(409, str(error)) from error
    return BackupList(
        folder=str(folder) if folder else None,
        online=folder is not None and folder.is_dir(),
        backups=[
            Backup(
                id=b.backup_id,
                device_name=b.device_name,
                this_ipod=device is not None and b.device_id == device.device_id,
                created=b.created,
                songs=b.songs,
                size_bytes=b.size_bytes,
                complete=b.complete,
                before_restore=b.before_restore,
            )
            for b in found
        ],
        last_result=last_result,
    )


@router.put("/backups/folder", status_code=204)
def choose_backup_folder(choice: BackupFolder, app: App) -> None:
    try:
        app.backups.choose_folder(Path(choice.path))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/backups", status_code=202)
def back_up(app: App) -> JobInfo:
    try:
        return job_info(app.backups.back_up())
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/backups/{backup_id}/restore", status_code=202)
def restore_backup(backup_id: str, app: App) -> JobInfo:
    if app.using_ipod():
        raise HTTPException(409, BUSY)
    try:
        return job_info(app.backups.restore(backup_id))
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
