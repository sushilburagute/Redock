"""Routes for reviewing, approving and undoing changes.

Only the interface token opens these, so only the owner can approve. Claude proposes
through its own tools, which have no way to call them.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from redock.api.common import App
from redock.batches.service import NotAllowedError
from redock.batches.store import Batch, BatchStatus, Item, ItemKind, Side, Source
from redock.engine.contract import EngineError
from redock.status import JobInfo, job_info

router = APIRouter()

TagValue = str | int | bool


class BatchSummary(BaseModel):
    id: int
    title: str
    source: Source
    status: BatchStatus
    undoing: bool
    """True when what's left to do is undoing, not applying."""
    message: str
    created: int
    finished: int | None
    can_undo: bool
    items: int
    selected: int
    removals: int
    """Selected songs that would be removed from the iPod."""


class BatchList(BaseModel):
    batches: list[BatchSummary]


class ItemInfo(BaseModel):
    id: int
    kind: ItemKind
    song_id: str | None
    """Null once the song can't be looked up, such as after it was removed."""
    title: str
    artist: str
    before: dict[str, TagValue]
    after: dict[str, TagValue]
    """Covers appear as `cover`: an image ID to load from `/media/images`, or empty."""
    selected: bool
    library: Side
    ipod: Side
    message: str
    size: int


class BatchDetail(BatchSummary):
    contents: list[ItemInfo]
    overlaps: list[int]
    """Other open changes that touch one of the same songs."""


class Selection(BaseModel):
    item_ids: list[int] | None = None
    """Null means every song in the batch."""
    selected: bool


class TagEdit(BaseModel):
    title: str
    song_ids: list[str]
    changes: dict[str, TagValue] = {}
    cover: str | None = None
    """An image ID from `/images`, an empty string to remove the cover, or null."""


class SongChoice(BaseModel):
    title: str
    song_ids: list[str]


class ImageInfo(BaseModel):
    id: str


def _summary(batch: Batch, items: list[Item]) -> dict[str, Any]:
    return {
        "id": batch.id,
        "title": batch.title,
        "source": batch.source,
        "status": batch.status,
        "undoing": batch.target == "original",
        "message": batch.message,
        "created": batch.created,
        "finished": batch.finished,
        "can_undo": batch.can_undo,
        "items": len(items),
        "selected": sum(item.selected for item in items),
        "removals": sum(item.selected and item.kind == "ipod_remove" for item in items),
    }


def _detail(app: App, batch_id: int) -> BatchDetail:
    batch = app.batches.store.get(batch_id)
    if batch is None:
        raise HTTPException(404, "That change no longer exists.")
    items = app.batches.store.items(batch_id)
    return BatchDetail(
        **_summary(batch, items),
        contents=[
            ItemInfo(
                id=item.id,
                kind=item.kind,
                song_id=f"m{item.track_id}"
                if item.track_id is not None
                else f"i{item.device_track_id}"
                if item.device_track_id is not None
                else None,
                title=item.title,
                artist=item.artist,
                before=item.before,
                after=item.after,
                selected=item.selected,
                library=item.library_state,
                ipod=item.ipod_state,
                message=item.message,
                size=item.size,
            )
            for item in items
        ],
        overlaps=app.batches.store.overlapping(batch_id),
    )


@router.get("/batches")
def list_batches(app: App) -> BatchList:
    store = app.batches.store
    return BatchList(
        batches=[BatchSummary(**_summary(b, store.items(b.id))) for b in store.all()[:200]]
    )


@router.get("/batches/{batch_id}")
def get_batch(batch_id: int, app: App) -> BatchDetail:
    return _detail(app, batch_id)


@router.post("/batches/edits", status_code=201)
def propose_edits(wanted: TagEdit, app: App) -> BatchDetail:
    try:
        batch = app.batches.propose.edit_songs(
            wanted.title, "you", dict.fromkeys(wanted.song_ids, wanted.changes), wanted.cover
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return _detail(app, batch.id)


@router.post("/batches/sync", status_code=201)
def propose_sync(app: App) -> BatchDetail:
    try:
        batch = app.batches.propose.sync("Sync the iPod with my library", "you")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return _detail(app, batch.id)


@router.post("/batches/copies", status_code=201)
def propose_copies(wanted: SongChoice, app: App) -> BatchDetail:
    try:
        batch = app.batches.propose.copy_to_library(wanted.title, "you", wanted.song_ids)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return _detail(app, batch.id)


@router.patch("/batches/{batch_id}/items")
def select_items(batch_id: int, choice: Selection, app: App) -> BatchDetail:
    try:
        app.batches.select(batch_id, choice.item_ids, choice.selected)
    except NotAllowedError as error:
        raise HTTPException(409, str(error)) from error
    return _detail(app, batch_id)


@router.post("/batches/{batch_id}/reject", status_code=204)
def reject_batch(batch_id: int, app: App) -> None:
    try:
        app.batches.reject(batch_id)
    except NotAllowedError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/batches/{batch_id}/approve", status_code=202)
def approve_batch(batch_id: int, app: App) -> JobInfo:
    try:
        return job_info(app.batches.approve(batch_id))
    except NotAllowedError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/batches/{batch_id}/continue", status_code=202)
def continue_batch(batch_id: int, app: App) -> JobInfo:
    try:
        return job_info(app.batches.resume(batch_id))
    except NotAllowedError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/batches/{batch_id}/undo", status_code=202)
def undo_batch(batch_id: int, app: App) -> JobInfo:
    try:
        return job_info(app.batches.undo(batch_id))
    except NotAllowedError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/images", status_code=201)
def add_image(
    data: Annotated[bytes, Body(media_type="application/octet-stream")], app: App
) -> ImageInfo:
    try:
        return ImageInfo(id=app.batches.images.add(data))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/media/images/{image_id}", response_class=FileResponse)
def get_image(image_id: str, app: App) -> FileResponse:
    path = app.batches.images.path(image_id)
    if path is None:
        raise HTTPException(404, "That picture is no longer available.")
    with open(path, "rb") as file:
        kind = "image/png" if file.read(4) == b"\x89PNG" else "image/jpeg"
    return FileResponse(path, media_type=kind)


@router.post("/device/eject", status_code=204)
def eject_ipod(app: App) -> None:
    if app.batches.busy():
        raise HTTPException(409, "Redock is still writing to the iPod. Wait until it's done.")
    try:
        app.ipod.eject()
    except EngineError as error:
        raise HTTPException(409, str(error)) from error
