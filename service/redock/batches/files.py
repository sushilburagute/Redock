"""The library side of a batch: changing master files without ever risking one.

The original is copied away first. The new version is written beside the song, checked,
and swapped in. What has happened is always worked out from the files themselves, by
comparing them with the two versions recorded beforehand, so a crash at any moment leaves
something this can finish or take back.
"""

import hashlib
import os
import shutil
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from redock.batches.images import Images
from redock.batches.store import BatchStore, Item, Target
from redock.engine.contract import TagChanges
from redock.library.scan import Library
from redock.library.tags import CoverChange, TagWriteError, write_edited_copy
from redock.platform.files import force_to_drive
from redock.platform.words import SYSTEM

CHUNK = 1 << 20
SWAP_ATTEMPTS = 20
TRASH = ".redock-trash"
NOT_TAGS = frozenset({"cover", "rating"})


class ItemProblem(Exception):  # noqa: N818 - it is an outcome, not a fault
    """This item can't be done. The message says why; other items go on."""


def sha256(path: Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def copy_checked(source: Path, target: Path) -> str:
    """Copy a file, force it onto the drive, read it back and return its SHA-256."""
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    digest = hashlib.sha256()
    with open(source, "rb") as reader, open(target, "xb") as writer:
        while chunk := reader.read(CHUNK):
            digest.update(chunk)
            writer.write(chunk)
        writer.flush()
        force_to_drive(writer.fileno())
    shutil.copystat(source, target)
    if sha256(target) != digest.hexdigest():
        target.unlink(missing_ok=True)
        raise ItemProblem("The copy didn't match the original. Check the drive for problems.")
    return digest.hexdigest()


def swap_in(new: Path, path: Path) -> None:
    """Replace a song. Waits a moment if another program is reading it."""
    for attempt in range(SWAP_ATTEMPTS):
        try:
            os.replace(new, path)
            return
        except PermissionError:
            if attempt == SWAP_ATTEMPTS - 1:
                new.unlink(missing_ok=True)
                raise ItemProblem(
                    "Another program is using this song. Stop playing it, then try again."
                ) from None
            time.sleep(0.25)


def remove_empty_folders(folder: Path, root: Path) -> None:
    """Tidy away folders that a song leaving has emptied. Never the library itself."""
    with suppress(OSError):  # one that isn't empty, or is open somewhere, just stays
        while folder != root and folder.is_relative_to(root):
            folder.rmdir()
            folder = folder.parent


class FileChanges:
    def __init__(
        self,
        library: Library,
        store: BatchStore,
        images: Images,
        undo_folder: Path,
        checkpoint: Callable[[str], None],
    ) -> None:
        self._library = library
        self._store = store
        self._images = images
        self._undo = undo_folder
        self._checkpoint = checkpoint

    def undo_copy(self, item: Item) -> Path:
        return self._undo / str(item.batch_id) / f"{item.id}{Path(item.path).suffix.lower()}"

    def move(self, item: Item, root: Path, target: Target) -> None:
        """Bring one edited song to its original or its changed version."""
        try:
            if target == "changed":
                self._change(item, root / item.path)
            else:
                self._put_back(item, root / item.path)
        except TagWriteError as error:
            raise ItemProblem(str(error)) from error
        except OSError as error:
            raise ItemProblem(
                f"{SYSTEM} couldn't read or write this song. Check its drive, then try again."
            ) from error
        if item.track_id is not None:
            self._library.refresh(item.track_id)
        if target == "original":
            item.original_sha = item.changed_sha = ""
        item.library_state = target
        self._store.save(item, "library_state", "original_sha", "changed_sha")
        self._checkpoint("library_done")

    def _change(self, item: Item, path: Path) -> None:
        kept = self.undo_copy(item)
        if not item.original_sha:
            stat = path.stat() if path.is_file() else None
            if stat is None:
                raise ItemProblem("This song has been moved or deleted since it was proposed.")
            if (stat.st_size, stat.st_mtime_ns) != (item.size, item.mtime_ns):
                raise ItemProblem("This song changed after the proposal. Review it again.")
            original = copy_checked(path, kept)
            item.original_sha = original
            self._store.save(item, "original_sha")
            self._checkpoint("undo_saved")

        new = self.beside(path)
        current = self._current(path)
        if current is None and item.changed_sha and self._current(new) == item.changed_sha:
            swap_in(new, path)  # the swap itself was cut short
            current = self._current(path)
        if current is None:
            self._restore(item, path)
            current = item.original_sha
        if current != item.original_sha:
            if item.changed_sha and current == item.changed_sha:
                return
            raise ItemProblem("Another program changed this song. Review it again.")

        new.unlink(missing_ok=True)
        cover = item.after.get("cover")
        edited = write_edited_copy(
            path,
            new,
            TagChanges(**{k: v for k, v in item.after.items() if k != "cover"}),
            None if cover is None else CoverChange(self._images.read(cover) if cover else None),
        )
        item.changed_sha = edited.sha256
        self._store.save(item, "changed_sha")
        self._checkpoint("new_version_written")
        swap_in(new, path)
        self._checkpoint("swapped")
        if sha256(path) != edited.sha256:
            self._restore(item, path)
            raise ItemProblem("The drive didn't save this song correctly, so it was put back.")

    def _put_back(self, item: Item, path: Path) -> None:
        self.beside(path).unlink(missing_ok=True)
        if not item.original_sha:
            return  # never touched
        current = self._current(path)
        if current == item.original_sha:
            return
        if current is not None and current != item.changed_sha:
            raise ItemProblem(
                "This song was changed again after this. Undo the later change first."
            )
        self._restore(item, path)

    def _restore(self, item: Item, path: Path) -> None:
        kept = self.undo_copy(item)
        if self._current(kept) != item.original_sha:
            raise ItemProblem("The saved original is missing or damaged, so it can't be used.")
        new = self.beside(path)
        copy_checked(kept, new)
        self._checkpoint("original_written")
        swap_in(new, path)
        if sha256(path) != item.original_sha:
            raise ItemProblem("The drive didn't save this song correctly. Try again.")

    def trash_song(self, item: Item, root: Path, target: Target) -> None:
        """Move a song into Redock's trash on the same drive, or back out of it."""
        path = root / item.path
        kept = root / TRASH / str(item.batch_id) / f"{item.id} {path.name}"
        try:
            if target == "changed":
                if not item.original_sha:
                    stat = path.stat() if path.is_file() else None
                    if stat is None:
                        raise ItemProblem("This song has already been moved or deleted.")
                    if (stat.st_size, stat.st_mtime_ns) != (item.size, item.mtime_ns):
                        raise ItemProblem(
                            "This song changed after the proposal. Review it again."
                        )
                    item.original_sha = sha256(path)
                    self._store.save(item, "original_sha")
                    self._checkpoint("trash_recorded")
                if self._current(path) is not None:
                    if self._current(path) != item.original_sha:
                        raise ItemProblem("Another program changed this song. Review it again.")
                    kept.parent.mkdir(parents=True, exist_ok=True)
                    swap_in(path, kept)
                    self._checkpoint("trashed")
                    remove_empty_folders(path.parent, root)
                elif self._current(kept) != item.original_sha:
                    raise ItemProblem("This song has been moved or deleted since.")
            elif item.original_sha and self._current(path) != item.original_sha:
                if path.exists():
                    raise ItemProblem("Another file now has this song's name. Move it first.")
                if self._current(kept) != item.original_sha:
                    raise ItemProblem("This song is no longer in Redock's trash.")
                path.parent.mkdir(parents=True, exist_ok=True)
                swap_in(kept, path)
                self._checkpoint("put_back")
        except OSError as error:
            raise ItemProblem(
                f"{SYSTEM} couldn't move this song. Check its drive, then try again."
            ) from error
        if item.track_id is not None:
            if target == "changed":
                self._library.forget(item.track_id)
            else:
                self._library.refresh(item.track_id)
        if target == "original":
            item.original_sha = ""
        item.library_state = target
        self._store.save(item, "library_state", "original_sha")
        self._checkpoint("library_done")

    def trash(self, item: Item, root: Path) -> None:
        """Undo a copy that Redock added. The owner empties the trash."""
        path = root / item.path
        if item.path and path.is_file():
            if sha256(path) != item.changed_sha:
                raise ItemProblem("This copy was edited since, so Redock left it in place.")
            target = root / TRASH / str(item.batch_id) / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            swap_in(path, target)
        if item.path:
            self.beside(path).unlink(missing_ok=True)
        item.library_state, item.changed_sha = "original", ""
        self._store.save(item, "library_state", "changed_sha")

    @staticmethod
    def beside(path: Path) -> Path:
        # The leading dot keeps a scan from listing it.
        return path.with_name(f".{path.stem}.redock-new{path.suffix}")

    @staticmethod
    def _current(path: Path) -> str | None:
        return sha256(path) if path.is_file() else None


def original_cover(kept: Path) -> bytes | None:
    from redock.library.audio import read_artwork

    return read_artwork(kept)


def bytes_needed(items: list[Item]) -> int:
    return sum(
        item.size for item in items if item.kind == "edit_song" and not item.original_sha
    )


def tags_of(values: dict[str, Any]) -> TagChanges:
    return TagChanges(**{name: value for name, value in values.items() if name not in NOT_TAGS})
