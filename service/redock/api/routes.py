"""HTTP routes for the Redock interface. All of them need the interface token."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from redock.api import batches, cleanup, device, intake, logs, playlists, storage, videos
from redock.api.common import App, Key
from redock.matching.duplicates import GroupKind
from redock.songs import Comparison, Song, TagProblem, tag_problems
from redock.status import JobInfo, Status, job_info, read_status

router = APIRouter()
router.include_router(playlists.router)
router.include_router(intake.router)
router.include_router(cleanup.router)
router.include_router(batches.router)
router.include_router(device.router)
router.include_router(logs.router)
router.include_router(videos.router)
router.include_router(storage.router)
AUDIO_TYPES = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".flac": "audio/flac"}


class SongList(BaseModel):
    songs: list[Song]


class MediaAccess(BaseModel):
    """Add `query` to a `/media` address so an <img> or <audio> element can load it."""

    query: str


class Waveform(BaseModel):
    levels: list[int]
    """How loud the song is along its length, from 0 to 255."""


class DuplicateSongs(BaseModel):
    kind: GroupKind
    song_ids: list[str]


class Duplicates(BaseModel):
    groups: list[DuplicateSongs]


class TagProblems(BaseModel):
    problems: list[TagProblem]


class ListeningDay(BaseModel):
    day: str
    """When the iPod was read, like 2027-01-31. The plays came at some point before it."""
    plays: int
    duration_ms: int


class Listening(BaseModel):
    days: list[ListeningDay]


class LibraryChoice(BaseModel):
    path: str


class ClaudeConnection(BaseModel):
    address: str
    token: str


@router.get("/status")
def get_status(app: App) -> Status:
    return read_status(app)


@router.put("/library")
def choose_library(choice: LibraryChoice, app: App) -> JobInfo:
    try:
        return job_info(app.choose_library(Path(choice.path)))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/scans/library", status_code=202)
def scan_library(app: App) -> JobInfo:
    return job_info(app.scan())


@router.post("/scans/ipod", status_code=202)
def read_ipod(app: App) -> JobInfo:
    def work(_job: object) -> str:
        app.ipod.look()
        return ""

    return job_info(app.jobs.start("ipod", work))


@router.get("/jobs/{job_id}")
def get_job(job_id: int, app: App) -> JobInfo:
    job = app.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "That job has been cleared.")
    return job_info(job)


@router.post("/jobs/{job_id}/cancel", status_code=204)
def cancel_job(job_id: int, app: App) -> None:
    app.jobs.cancel(job_id)


@router.get("/tracks")
def list_tracks(app: App) -> SongList:
    """Every song at once. The interface filters and sorts without waiting for the service."""
    return SongList(songs=app.songs.all())


@router.get("/media-key")
def get_media_key(key: Key) -> MediaAccess:
    """Lasts a day. Ask again before then."""
    return MediaAccess(query=key.query())


@router.get("/media/{track_id}/cover/{size}", response_class=FileResponse)
def get_cover(track_id: int, size: Literal["small", "large"], app: App) -> FileResponse:
    path = app.artwork.thumbnail(track_id, size)
    if path is None:
        raise HTTPException(404, "This song has no cover.")
    # Said outright: Windows looks types up in the registry, where programs change them.
    return FileResponse(
        path, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"}
    )


@router.get("/media/{track_id}/audio", response_class=FileResponse)
def get_audio(track_id: int, app: App) -> FileResponse:
    path = app.library.file(track_id)
    if path is None:
        raise HTTPException(404, "This song's file can't be reached.")
    return FileResponse(
        path,
        media_type=AUDIO_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "private"},
    )


@router.get("/tracks/{track_id}/waveform")
def get_waveform(track_id: int, app: App) -> Waveform:
    levels = app.waveforms.levels(track_id)
    if levels is None:
        raise HTTPException(404, "This song's waveform can't be drawn.")
    return Waveform(levels=list(levels))


@router.get("/reports/duplicates")
def get_duplicates(app: App) -> Duplicates:
    return Duplicates(
        groups=[
            DuplicateSongs(kind=g.kind, song_ids=[f"m{i}" for i in g.song_ids])
            for g in app.duplicates()
        ]
    )


@router.get("/reports/tag-problems")
def get_tag_problems(app: App) -> TagProblems:
    return TagProblems(problems=tag_problems(app.songs.all()))


@router.get("/reports/ipod")
def compare_ipod(app: App) -> Comparison:
    return app.songs.compare()


@router.get("/reports/listening")
def get_listening(app: App) -> Listening:
    """New plays found at each read of the iPod, for the last year."""
    rows = app.db.read().execute(
        "SELECT date(read_at, 'unixepoch', 'localtime') AS day, sum(plays) AS plays, "
        "sum(plays * duration_ms) AS duration_ms FROM listening "
        "WHERE read_at > unixepoch('now', '-1 year') GROUP BY day ORDER BY day"
    )
    return Listening(days=[ListeningDay(**dict(row)) for row in rows])


@router.get("/claude")
def get_claude_connection(app: App) -> ClaudeConnection:
    return ClaudeConnection(
        address=f"http://127.0.0.1:{app.config.port}/mcp", token=app.claude_token()
    )


@router.post("/claude/token")
def replace_claude_token(app: App) -> ClaudeConnection:
    app.replace_claude_token()
    return get_claude_connection(app)
