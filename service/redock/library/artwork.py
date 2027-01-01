"""Small covers for the interface, made once and kept in Redock's own folder."""

import io
import threading
import warnings
from pathlib import Path

from PIL import Image

from redock.db.database import Database
from redock.library.audio import read_artwork
from redock.library.scan import Library

SIZES = {"small": 96, "large": 480}


class Artwork:
    def __init__(self, database: Database, library: Library, cache: Path) -> None:
        self._db = database
        self._library = library
        self._cache = cache
        # Windows won't replace a file that is being read, and the interface asks for one
        # album's cover several times at once. Songs that share a cover share a lock.
        self._making = [threading.Lock() for _ in range(16)]

    def thumbnail(self, track_id: int, size: str) -> Path | None:
        row = (
            self._db.read()
            .execute("SELECT artwork_hash FROM track WHERE id = ?", (track_id,))
            .fetchone()
        )
        if row is None or not row["artwork_hash"]:
            return None
        target = self._cache / f"{row['artwork_hash']}-{size}.webp"
        with self._making[int(row["artwork_hash"][:2], 16) % len(self._making)]:
            return target if target.exists() else self._make(track_id, size, target)

    def _make(self, track_id: int, size: str, target: Path) -> Path | None:
        path = self._library.file(track_id)
        data = read_artwork(path) if path else None
        if data is None:
            return None
        try:
            with warnings.catch_warnings():
                # Covers come from downloads. Refuse a picture built to fill the memory.
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as picture:
                    small = picture.convert("RGB")
            small.thumbnail((SIZES[size], SIZES[size]), Image.Resampling.LANCZOS)
        except (
            OSError,
            ValueError,
            Image.DecompressionBombWarning,
            Image.DecompressionBombError,
        ):
            return None
        self._cache.mkdir(parents=True, exist_ok=True)
        partial = self._cache / f"{target.name}.tmp"
        small.save(partial, "WEBP", quality=82)
        partial.replace(target)
        return target
