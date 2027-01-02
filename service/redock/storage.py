"""How much space Redock takes up, where, and clearing the part it can make again.

Only three folders are ever cleared: small covers, waveforms and saved lookups. Everything
else here is either the owner's or needed to undo or finish a change.
"""

import logging
import os
import shutil
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from redock.batches.files import TRASH
from redock.config import Config
from redock.engine.contract import BACKUPS_FOLDER
from redock.ipod.backups import Backups
from redock.library.scan import Library

log = logging.getLogger(__name__)

PlaceKind = Literal[
    "database",
    "covers",
    "waveforms",
    "lookups",
    "undo",
    "proposed_covers",
    "converting",
    "ipod_databases",
    "logs",
    "window",
    "other",
    "trash",
    "backups",
]
FOLDERS: dict[str, PlaceKind] = {
    "covers": "covers",
    "waveforms": "waveforms",
    "lookups": "lookups",
    "undo": "undo",
    "images": "proposed_covers",
    "converting": "converting",
    "ipod-databases": "ipod_databases",
    "logs": "logs",
}
CACHES = ("covers", "waveforms", "lookups")
DATABASE = "redock.db"
STILL_WRITING = 10 * 60
"""A `.tmp` file newer than this, in seconds, may be one that is being written."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Place:
    kind: PlaceKind
    path: Path
    size: int
    cache: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Cleared:
    freed: int
    left: int
    """Files that were in use."""


class Storage:
    def __init__(self, config: Config, library: Library, backups: Backups) -> None:
        self._folder = config.data_dir
        self._window = config.window_dirs
        self._library = library
        self._backups = backups

    def here(self) -> list[Place]:
        """Everything in Redock's own folders. Together, this is what the app takes up."""
        sizes: dict[PlaceKind, int] = dict.fromkeys(("database", *FOLDERS.values(), "other"), 0)
        for entry in _entries(self._folder):
            sizes[_kind(entry.name)] += _size(entry)
        names = {kind: name for name, kind in FOLDERS.items()} | {"database": DATABASE}
        places = [
            Place(
                kind=kind,
                path=self._folder / names[kind] if kind in names else self._folder,
                size=size,
                cache=kind in CACHES,
            )
            for kind, size in sizes.items()
        ]
        if window := [path for path in self._window if path.is_dir()]:
            places.append(
                Place(kind="window", path=window[0], size=sum(map(_folder_size, window)))
            )
        return places

    def elsewhere(self) -> list[Place]:
        """What Redock keeps in folders the owner chose, if their drives are connected."""
        places = []
        root = self._library.root()
        if root and root.online:
            trash = root.path / TRASH
            places.append(Place(kind="trash", path=trash, size=_folder_size(trash)))
        folder = self._backups.folder()
        if folder and folder.is_dir():
            # Only Redock's part of it. The owner may keep other things there too.
            size = _folder_size(folder / BACKUPS_FOLDER)
            places.append(Place(kind="backups", path=folder, size=size))
        return places

    def free(self) -> int:
        return shutil.disk_usage(self._folder).free

    def clear_cache(self) -> Cleared:
        """Delete what Redock can make or ask for again. Leaves the folders themselves."""
        freed = left = 0
        for name in CACHES:
            for entry in _entries(self._folder / name):
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    stat = entry.stat(follow_symlinks=False)
                    if (
                        entry.name.endswith(".tmp")
                        and time.time() - stat.st_mtime < STILL_WRITING
                    ):
                        continue
                    os.unlink(entry.path)
                    freed += stat.st_size
                except FileNotFoundError:
                    continue
                except OSError:
                    left += 1
        log.info("Cleared %.1f MB of cache. %d files were in use", freed / 1e6, left)
        return Cleared(freed=freed, left=left)


def _kind(name: str) -> PlaceKind:
    # Also its write-ahead log, and the copy from before the last update.
    if name.startswith((DATABASE, "redock-before-update.")):
        return "database"
    return FOLDERS.get(name, "other")


def _entries(folder: Path | str) -> Iterator[os.DirEntry[str]]:
    """What is in a folder. Nothing if it's gone or can't be read."""
    try:
        with os.scandir(folder) as found:
            yield from list(found)
    except OSError:
        return


def _size(entry: os.DirEntry[str]) -> int:
    try:
        if entry.is_junction() or entry.is_symlink():
            return 0  # what it points to is somewhere else
        if entry.is_dir():
            return _folder_size(entry.path)
        # Asked for anew: Windows' folder listings lag behind for files that are open.
        return os.stat(entry.path).st_size
    except OSError:
        return 0


def _folder_size(folder: Path | str) -> int:
    return sum(map(_size, _entries(folder)))
