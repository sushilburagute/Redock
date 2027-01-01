"""Routes for reviewing, approving and undoing changes.

Only the interface token opens these, so only the owner can approve. Claude proposes
through its own tools, which have no way to call them.
"""

from collections import Counter
from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from redock.api.common import App
from redock.batches.device import SPARE_BYTES as IPOD_SPARE_BYTES
from redock.batches.service import CAN_CONTINUE, NotAllowedError, size_on_ipod
from redock.batches.store import Batch, BatchStatus, Item, ItemKind, Side, Source
from redock.platform.processes import conflicting_apps
from redock.recovery import next_steps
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
    """Selected songs that would leave the iPod or the library."""


class BatchList(BaseModel):
    batches: list[BatchSummary]


class PlaylistChange(BaseModel):
    name_before: str | None
    """Null when the playlist is new."""
    name_after: str | None
    """Null when it is deleted."""
    added: list[str]
    removed: list[str]
    songs_before: int
    songs_after: int
    reordered: bool
    """True when the songs that stay are in another order."""
    to_check: int
    """Spotify songs that need the owner's eye."""
    missing: int
    """Spotify songs the owner doesn't have."""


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
    playlist: PlaylistChange | None
    """For a playlist, what changes in it. `before` and `after` are then empty."""


class BatchDetail(BatchSummary):
    contents: list[ItemInfo]
    spare_bytes: int
    """What has to stay free on the iPod after songs are added."""
    overlaps: list[int]
    """Other open changes that touch one of the same songs."""
    steps: list[str]
    """What to do next, in order, if this stopped partway. They change as things are fixed."""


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
        "removals": sum(
            item.selected and item.kind in ("ipod_remove", "trash_song") for item in items
        ),
    }


def _playlist_change(item: Item) -> PlaylistChange:
    before, after = item.before.get("songs", []), item.after.get("songs", [])

    def key(song: dict[str, Any]) -> tuple[object, ...]:
        return song["track_id"], song["device_track_id"]

    was, now = Counter(map(key, before)), Counter(map(key, after))
    names = {key(song): f"{song['title']} by {song['artist']}" for song in (*before, *after)}
    stay = was & now
    unmatched = item.after.get("unmatched", [])

    def staying(songs: list[dict[str, Any]]) -> list[tuple[object, ...]]:
        left, order = Counter(stay), []
        for song in songs:
            if left[key(song)]:
                left[key(song)] -= 1
                order.append(key(song))
        return order

    return PlaylistChange(
        name_before=item.before.get("name"),
        name_after=item.after.get("name"),
        added=[names[k] for k in (now - was).elements()],
        removed=[names[k] for k in (was - now).elements()],
        songs_before=len(before),
        songs_after=len(after),
        reordered=staying(before) != staying(after),
        to_check=sum(song["track_id"] is not None for song in unmatched),
        missing=sum(song["track_id"] is None for song in unmatched),
    )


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
                before={} if item.kind in ("playlist", "add_song") else item.before,
                after={"to": item.path, "convert": item.after["convert"]}
                if item.kind == "add_song"
                else {}
                if item.kind == "playlist"
                else {
                    "video": item.video["details"]["kind"],
                    "fits": item.video["facts"]["picture_fits"],
                    "quality": item.video["quality"],
                }
                if item.video
                else item.after,
                playlist=_playlist_change(item) if item.kind == "playlist" else None,
                selected=item.selected,
                library=item.library_state,
                ipod=item.ipod_state,
                message=item.message,
                size=size_on_ipod(item),
            )
            for item in items
        ],
        overlaps=app.batches.store.overlapping(batch_id),
        spare_bytes=IPOD_SPARE_BYTES,
        steps=next_steps(app, batch, items, conflicting_apps())
        if batch.status in CAN_CONTINUE
        else [],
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


@router.post("/batches/removals", status_code=201)
def propose_removals(wanted: SongChoice, app: App) -> BatchDetail:
    """Take songs out of the library and off the iPod. They go to Redock's trash."""
    if any(song_id[:1] != "m" or not song_id[1:].isdigit() for song_id in wanted.song_ids):
        raise HTTPException(422, "Only songs in your library can be removed here.")
    try:
        batch = app.batches.propose.remove_songs(
            wanted.title, "you", [int(song_id[1:]) for song_id in wanted.song_ids]
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return _detail(app, batch.id)


@router.delete("/batches/{batch_id}", status_code=204)
def delete_batch(batch_id: int, app: App) -> None:
    try:
        app.batches.delete(batch_id)
    except NotAllowedError as error:
        raise HTTPException(409, str(error)) from error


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
