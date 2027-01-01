"""Routes for the folder of new music. Interface only."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from redock.api.common import App
from redock.intake.model import Decision
from redock.status import JobInfo, job_info

router = APIRouter()


class NewSong(BaseModel):
    source: str
    """Its place in the folder for new music. Also how to choose it."""
    decision: Decision
    reason: str
    target: str
    title: str
    artist: str
    album: str
    genre: str | None
    album_artist: str | None
    convert: bool
    match_song_id: str | None
    duration_ms: int
    bitrate_kbps: int
    format: str


class IntakeState(BaseModel):
    inbox: str | None
    online: bool
    checked: int | None
    """When the folder was last checked. Null means it has to be checked first."""
    songs: list[NewSong]
    last_result: JobInfo | None


class InboxChoice(BaseModel):
    path: str


class Sources(BaseModel):
    sources: list[str]


class IntakeBatch(BaseModel):
    batch_id: int


class SetAside(BaseModel):
    moved: int


@router.get("/intake")
def get_intake(app: App) -> IntakeState:
    inbox, checked = app.intake.inbox(), app.intake.checked()
    last = app.jobs.last("intake")
    return IntakeState(
        inbox=str(inbox) if inbox else None,
        online=inbox is not None and inbox.is_dir(),
        checked=checked.at if checked else None,
        songs=[
            NewSong(
                source=s.source,
                decision=s.decision,
                reason=s.reason,
                target=s.target,
                title=s.title,
                artist=s.tags.artist or s.artist,
                album=s.album,
                genre=s.tags.genre,
                album_artist=s.tags.album_artist,
                convert=s.convert,
                match_song_id=None if s.match_track_id is None else f"m{s.match_track_id}",
                duration_ms=s.duration_ms,
                bitrate_kbps=s.bitrate_kbps,
                format=s.format,
            )
            for s in (checked.songs if checked else [])
        ],
        last_result=job_info(last) if last else None,
    )


@router.post("/intake/check", status_code=202)
def check_intake(app: App) -> JobInfo:
    return job_info(app.intake.check())


@router.put("/intake/folder", status_code=204)
def choose_inbox(choice: InboxChoice, app: App) -> None:
    try:
        app.intake.choose_inbox(Path(choice.path))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/intake/batch", status_code=201)
def propose_adding(chosen: Sources, app: App) -> IntakeBatch:
    try:
        return IntakeBatch(batch_id=app.intake.add(chosen.sources).id)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/intake/set-aside")
def set_aside(chosen: Sources, app: App) -> SetAside:
    try:
        return SetAside(moved=app.intake.set_aside(chosen.sources))
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
