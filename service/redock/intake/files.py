"""The library side of adding a song, done so that any interruption can be finished or undone.

The new file is made and checked beside its place, then renamed into it. Only then does the
original leave the inbox's own folders, for `_Originals`. Nothing is overwritten, and the
original is never deleted.
"""

from collections.abc import Callable
from pathlib import Path

from redock.batches.files import TRASH, FileChanges, ItemProblem, sha256, swap_in
from redock.batches.store import BatchStore, Item, Target
from redock.engine.contract import TagChanges
from redock.intake.model import Candidate, IntakeError
from redock.intake.prepare import prepare
from redock.library.scan import Library
from redock.platform.files import rename_new
from redock.platform.words import SYSTEM

ORIGINALS = "_Originals"


class IntakeFiles:
    def __init__(
        self,
        library: Library,
        store: BatchStore,
        ffmpeg: Callable[[], Path | None],
        checkpoint: Callable[[str], None],
    ) -> None:
        self._library = library
        self._store = store
        self._ffmpeg = ffmpeg
        self._checkpoint = checkpoint

    def move(self, item: Item, root: Path, target: Target) -> None:
        inbox = Path(item.after["inbox"])
        try:
            if target == "changed":
                self._add(item, root, inbox)
            else:
                self._take_back(item, root, inbox)
        except IntakeError as error:
            raise ItemProblem(str(error)) from error
        except OSError as error:
            raise ItemProblem(
                f"{SYSTEM} couldn't move this song. Check its drive, then try again."
            ) from error
        item.library_state = target
        self._store.save(item, "library_state", "track_id", "original_sha", "changed_sha")
        self._checkpoint("library_done")

    def _add(self, item: Item, root: Path, inbox: Path) -> None:
        source, path = inbox / item.after["source"], root / item.path
        kept = inbox / ORIGINALS / item.after["source"]
        if not item.original_sha:
            if path.exists():
                raise ItemProblem("A song in your library already has this name.")
            stat = source.stat() if source.is_file() else None
            if stat is None:
                raise ItemProblem("This song is no longer in the folder for new music.")
            if (stat.st_size, stat.st_mtime_ns) != (item.size, item.mtime_ns):
                raise ItemProblem("This song changed after it was checked. Check again.")
            item.original_sha = sha256(source)
            self._store.save(item, "original_sha")
            self._checkpoint("intake_recorded")
        if not (item.changed_sha and _holds(path, item.changed_sha)):
            if path.exists():
                raise ItemProblem(
                    "Another file took this song's name. Move it, then try again."
                )
            if not _holds(source, item.original_sha):
                raise ItemProblem("This song changed after it was checked. Check again.")
            ffmpeg = self._ffmpeg()
            if ffmpeg is None:
                raise ItemProblem("Install FFmpeg, then restart Redock and try again.")
            new = FileChanges.beside(path)
            new.unlink(missing_ok=True)
            made = prepare(source, new, _candidate(item), ffmpeg=ffmpeg)
            item.changed_sha = made.sha256
            self._store.save(item, "changed_sha")
            self._checkpoint("new_version_written")
            rename_new(new, path)  # fails if something else took the name meanwhile
            self._checkpoint("swapped")
        if source.is_file():
            if kept.exists():
                raise ItemProblem(
                    f"{ORIGINALS} already has a file with this name. Move it away."
                )
            kept.parent.mkdir(parents=True, exist_ok=True)
            swap_in(source, kept)
            self._checkpoint("original_moved")
        for came_from, goes_to in item.after["sidecars"]:
            _move_if_free(inbox / came_from, root / goes_to)
        self._checkpoint("sidecars_moved")
        item.track_id = self._library.take_in(item.path)

    def _take_back(self, item: Item, root: Path, inbox: Path) -> None:
        source, path = inbox / item.after["source"], root / item.path
        kept = inbox / ORIGINALS / item.after["source"]
        FileChanges.beside(path).unlink(missing_ok=True)
        if not item.original_sha:
            return  # never touched
        if kept.is_file() and not source.exists():
            source.parent.mkdir(parents=True, exist_ok=True)
            swap_in(kept, source)
            self._checkpoint("original_back")
        if path.is_file() and item.changed_sha:
            if sha256(path) != item.changed_sha:
                raise ItemProblem(
                    "This song was edited since, so Redock left it in your library."
                )
            if _holds(source, item.original_sha):
                path.unlink()  # the original is back, and this was made from it
            else:
                trash = root / TRASH / str(item.batch_id) / f"{item.id} {path.name}"
                trash.parent.mkdir(parents=True, exist_ok=True)
                swap_in(path, trash)
            self._checkpoint("taken_back")
        for came_from, goes_to in item.after["sidecars"]:
            _move_if_free(root / goes_to, inbox / came_from)
        folder = path.parent
        while folder != root and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
        if item.track_id is not None:
            self._library.forget(item.track_id)
        item.original_sha = item.changed_sha = ""


def _holds(path: Path, sha: str) -> bool:
    return path.is_file() and sha256(path) == sha


def _move_if_free(source: Path, target: Path) -> None:
    """Covers and lyrics are a courtesy: one that can't move never holds up a song."""
    if source.is_file() and not target.exists():
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            rename_new(source, target)
        except OSError:
            return


def _candidate(item: Item) -> Candidate:
    after = item.after
    return Candidate(
        source=after["source"],
        size=item.size,
        mtime_ns=item.mtime_ns,
        decision="add",
        reason="",
        target=item.path,
        tags=TagChanges(**after["tags"]),
        title=item.title,
        artist=item.artist,
        album=after["album"],
        convert=after["convert"],
        match_track_id=None,
        sidecars=(),
        duration_ms=after["duration_ms"],
        bitrate_kbps=0,
        format=after["format"],
    )
