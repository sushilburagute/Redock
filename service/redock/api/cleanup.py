"""Routes for tidying tags and looking them up. Interface only."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from redock.api.common import App
from redock.metadata.rules import Style
from redock.metadata.service import Online
from redock.status import JobInfo, job_info

router = APIRouter()


class StyleChoice(BaseModel):
    artist_separator: Literal[", ", "; ", " & "] = ", "
    featuring: Literal["title", "artist", "leave"] = "leave"
    drop_remastered: bool = False
    drop_soundtrack_suffix: bool = False


class Example(BaseModel):
    field: str
    before: str
    after: str


class StylePreview(BaseModel):
    songs: int
    """How many songs would change."""
    examples: list[Example]


class OnlineChoice(BaseModel):
    musicbrainz: bool = False
    covers: bool = False
    acoustid: bool = False
    acoustid_key: str = ""
    acoustid_user_key: str = ""


class AlbumArtistOption(BaseModel):
    name: str
    role: Literal["composer", "first_artist"]
    songs: int


class SplitAlbum(BaseModel):
    album: str
    song_ids: list[str]
    names: list[str]
    """The album artists it has now."""
    options: list[AlbumArtistOption]


class SplitAlbums(BaseModel):
    albums: list[SplitAlbum]


class AlbumArtistChoice(BaseModel):
    song_ids: list[str]
    album_artist: str


class LookupRequest(BaseModel):
    song_ids: list[str]


class FoundTags(BaseModel):
    song_id: str
    source: Literal["musicbrainz", "acoustid"]
    confident: bool
    """False means it may well be another song, so nothing is ticked."""
    changes: dict[str, str | int]
    cover: str | None
    reasons: list[str]


class FoundList(BaseModel):
    found: list[FoundTags]
    last_result: JobInfo | None


class FoundChoices(BaseModel):
    choices: dict[str, list[str]]
    """The fields to use, by song ID. `cover` is one of them."""


class CleanupBatch(BaseModel):
    batch_id: int


@router.get("/cleanup/style")
def get_style(app: App) -> StyleChoice:
    style = app.cleanup.style()
    return StyleChoice(
        artist_separator=style.artist_separator,
        featuring=style.featuring,
        drop_remastered=style.drop_remastered,
        drop_soundtrack_suffix=style.drop_soundtrack_suffix,
    )


@router.put("/cleanup/style", status_code=204)
def set_style(choice: StyleChoice, app: App) -> None:
    app.cleanup.set_style(Style(**choice.model_dump()))


@router.post("/cleanup/style/preview")
def preview_style(choice: StyleChoice, app: App) -> StylePreview:
    count, examples = app.cleanup.preview(Style(**choice.model_dump()))
    return StylePreview(
        songs=count,
        examples=[
            Example(field=name, before=str(getattr(song, name)), after=after)
            for song, changes in examples
            for name, after in changes.items()
        ][:10],
    )


@router.post("/cleanup/tidy", status_code=201)
def propose_tidy(app: App) -> CleanupBatch:
    try:
        return CleanupBatch(batch_id=app.cleanup.propose_tidy().id)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.get("/cleanup/albums")
def list_split_albums(app: App) -> SplitAlbums:
    albums = []
    for split in app.cleanup.split_albums():
        c = split.choices
        options = []
        if c.composer:
            options.append(
                AlbumArtistOption(name=c.composer, role="composer", songs=c.composer_songs)
            )
        if c.first_artist:
            options.append(
                AlbumArtistOption(
                    name=c.first_artist, role="first_artist", songs=c.first_artist_songs
                )
            )
        albums.append(
            SplitAlbum(
                album=split.album, song_ids=split.song_ids, names=split.names, options=options
            )
        )
    return SplitAlbums(albums=albums)


@router.post("/cleanup/albums", status_code=201)
def choose_album_artist(choice: AlbumArtistChoice, app: App) -> CleanupBatch:
    try:
        batch = app.cleanup.choose_album_artist(choice.song_ids, choice.album_artist)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return CleanupBatch(batch_id=batch.id)


@router.get("/cleanup/online")
def get_online(app: App) -> OnlineChoice:
    online = app.cleanup.online()
    return OnlineChoice(
        musicbrainz=online.musicbrainz,
        covers=online.covers,
        acoustid=online.acoustid,
        acoustid_key=online.acoustid_key,
        acoustid_user_key=online.acoustid_user_key,
    )


@router.put("/cleanup/online", status_code=204)
def set_online(choice: OnlineChoice, app: App) -> None:
    try:
        app.cleanup.set_online(Online(**choice.model_dump()))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/cleanup/lookup", status_code=202)
def look_up(wanted: LookupRequest, app: App) -> JobInfo:
    try:
        return job_info(app.cleanup.look_up(wanted.song_ids))
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.get("/cleanup/found")
def list_found(app: App) -> FoundList:
    last = app.jobs.last("lookup")
    return FoundList(
        found=[
            FoundTags(
                song_id=f.song_id,
                source=f.suggestion.source,
                confident=f.suggestion.confidence >= 0.8,
                changes=f.suggestion.changes,
                cover=f.cover,
                reasons=list(f.suggestion.reasons),
            )
            for f in app.cleanup.found()
        ],
        last_result=job_info(last) if last else None,
    )


@router.post("/cleanup/found", status_code=201)
def propose_found(chosen: FoundChoices, app: App) -> CleanupBatch:
    try:
        return CleanupBatch(batch_id=app.cleanup.propose_found(chosen.choices).id)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
