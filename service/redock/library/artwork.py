"""Small covers for the interface, made once and kept in Redock's own folder."""

import io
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

    def thumbnail(self, track_id: int, size: str) -> Path | None:
        row = (
            self._db.read()
            .execute("SELECT artwork_hash FROM track WHERE id = ?", (track_id,))
            .fetchone()
        )
        if row is None or not row["artwork_hash"]:
            return None
        target = self._cache / f"{row['artwork_hash']}-{size}.webp"
        if target.exists():
            return target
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
        partial = self._cache / f"{target.name}.{id(small):x}.tmp"
        small.save(partial, "WEBP", quality=82)
        partial.replace(target)
        return target
