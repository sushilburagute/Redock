"""What Redock keeps on the computer, for Settings. Interface only."""

from fastapi import APIRouter
from pydantic import BaseModel

from redock.api.common import App
from redock.storage import Place, PlaceKind

router = APIRouter()


class StoragePlace(BaseModel):
    kind: PlaceKind
    path: str
    size_bytes: int
    cache: bool
    """Redock can make it again, so clearing the cache deletes it."""


class StorageUse(BaseModel):
    folder: str
    """Where Redock keeps its own data."""
    total_bytes: int
    """Everything in `places`."""
    cache_bytes: int
    free_bytes: int
    """Left on the drive that `folder` is on."""
    places: list[StoragePlace]
    elsewhere: list[StoragePlace]
    """In folders the owner chose. Not part of the total."""


class ClearedCache(BaseModel):
    freed_bytes: int
    left: int
    """Files that were in use, and stayed."""


@router.get("/storage")
def get_storage(app: App) -> StorageUse:
    here = app.storage.here()
    return StorageUse(
        folder=str(app.config.data_dir),
        total_bytes=sum(place.size for place in here),
        cache_bytes=sum(place.size for place in here if place.cache),
        free_bytes=app.storage.free(),
        places=[_shown(place) for place in here],
        elsewhere=[_shown(place) for place in app.storage.elsewhere()],
    )


@router.delete("/storage/cache")
def clear_cache(app: App) -> ClearedCache:
    cleared = app.storage.clear_cache()
    return ClearedCache(freed_bytes=cleared.freed, left=cleared.left)


def _shown(place: Place) -> StoragePlace:
    return StoragePlace(
        kind=place.kind, path=str(place.path), size_bytes=place.size, cache=place.cache
    )
