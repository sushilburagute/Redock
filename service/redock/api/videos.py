"""Routes for videos. Interface only."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from redock.api.common import App
from redock.status import JobInfo, job_info
from redock.video.convert import Quality
from redock.video.names import Details, VideoKind

router = APIRouter()


class VideoFolder(BaseModel):
    path: str
    online: bool


class VideoDetails(BaseModel):
    kind: VideoKind
    title: Annotated[str, Field(max_length=300)]
    artist: Annotated[str, Field(max_length=300)]
    show: Annotated[str, Field(max_length=300)]
    season: Annotated[int, Field(ge=0, le=999)]
    episode: Annotated[int, Field(ge=0, le=9999)]


class VideoInfo(VideoDetails):
    id: int
    path: str
    problem: str | None
    """Why it can't be sent. The other facts are then empty."""
    duration_ms: int
    width: int
    height: int
    ready: bool
    """The iPod can play it as it is, so nothing is converted."""
    on_ipod: bool
    ready_copy: int | None
    """Another video in the list that is this one, already made for the iPod."""
    size_screen: int
    size_tv: int
    """What it takes up on the iPod, at each quality. An estimate if it's converted."""
    loses_subtitles: bool
    audio_tracks: int


class VideoList(BaseModel):
    folders: list[VideoFolder]
    videos: list[VideoInfo]
    last_result: JobInfo | None


class FolderChoice(BaseModel):
    path: str


class VideoChoice(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=500)]
    quality: Quality


class VideoBatch(BaseModel):
    batch_id: int


@router.get("/videos")
def get_videos(app: App) -> VideoList:
    last = app.jobs.last("videos")
    return VideoList(
        folders=[VideoFolder(path=str(f), online=f.is_dir()) for f in app.videos.folders()],
        videos=[
            VideoInfo(
                id=v.id,
                path=str(v.path),
                problem=v.problem,
                kind=v.details.kind,
                title=v.details.title,
                artist=v.details.artist,
                show=v.details.show,
                season=v.details.season,
                episode=v.details.episode,
                duration_ms=v.facts.duration_ms if v.facts else 0,
                width=v.facts.width if v.facts else 0,
                height=v.facts.height if v.facts else 0,
                ready=bool(v.facts and v.facts.ready),
                on_ipod=v.on_ipod,
                ready_copy=v.ready_copy,
                size_screen=v.sizes.get("screen", 0),
                size_tv=v.sizes.get("tv", 0),
                loses_subtitles=bool(v.facts and v.facts.subtitles),
                audio_tracks=v.facts.audio_tracks if v.facts else 0,
            )
            for v in app.videos.all()
        ],
        last_result=job_info(last) if last else None,
    )


@router.post("/videos/check", status_code=202)
def check_videos(app: App) -> JobInfo:
    return job_info(app.videos.check())


@router.post("/videos/folders", status_code=202)
def add_video_folder(choice: FolderChoice, app: App) -> JobInfo:
    try:
        return job_info(app.videos.add_folder(Path(choice.path)))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/videos/folders/remove", status_code=204)
def remove_video_folder(choice: FolderChoice, app: App) -> None:
    app.videos.remove_folder(Path(choice.path))


@router.put("/videos/{video_id}", status_code=204)
def describe_video(video_id: int, details: VideoDetails, app: App) -> None:
    try:
        app.videos.describe(video_id, Details(**details.model_dump()))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/videos/batch", status_code=201)
def send_videos(choice: VideoChoice, app: App) -> VideoBatch:
    try:
        return VideoBatch(batch_id=app.videos.send(choice.ids, choice.quality).id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
