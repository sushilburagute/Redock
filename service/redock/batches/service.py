"""Approve, continue, undo: the owner's side of a batch."""

import logging
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path

from redock.batches.convert import Converter
from redock.batches.device import SPARE_BYTES as IPOD_SPARE_BYTES
from redock.batches.device import DeviceChanges, InterruptedWriteError, WaitForIPodError
from redock.batches.files import FileChanges, ItemProblem, bytes_needed
from redock.batches.images import Images
from redock.batches.propose import Proposals
from redock.batches.store import Batch, BatchStatus, BatchStore, Item, Target
from redock.db.database import Database
from redock.engine.contract import DeviceLibrary, EngineError, EngineGateway
from redock.jobs.runner import Job, JobCancelledError, JobContext, JobRunner
from redock.library.scan import Library
from redock.platform.words import COMPUTER
from redock.playlists.store import PlaylistStore, same_content
from redock.songs import Songs

log = logging.getLogger(__name__)

LAST_SYNCED = "last_synced"
KEPT_BATCHES = 50
UNDO_LIMIT_BYTES = 20_000_000_000
SPARE_BYTES = 1_000_000_000
CAN_CONTINUE: frozenset[BatchStatus] = frozenset(
    {"waiting_for_ipod", "needs_recovery", "partial", "undo_partial"}
)
CAN_UNDO: frozenset[BatchStatus] = frozenset(
    {"applied", "partial", "waiting_for_ipod", "needs_recovery", "undo_partial"}
)


CAN_DELETE: frozenset[BatchStatus] = frozenset(
    {"proposed", "rejected", "applied", "partial", "undone"}
)


def size_on_ipod(item: Item) -> int:
    return int(item.after.get("size") or item.size) if item.kind == "ipod_add" else item.size


LIBRARY_KINDS = frozenset({"edit_song", "trash_song", "playlist", "add_song"})
IPOD_KINDS = frozenset({"ipod_edit", "ipod_add", "ipod_remove"})


def find_ffmpeg() -> Path | None:
    found = shutil.which("ffmpeg")
    return Path(found) if found else None


class StoppedError(Exception):
    """Nothing more can be done for now. The message says why."""


class NotAllowedError(Exception):
    """The batch isn't in a state where this makes sense. Written for the owner."""


class Batches:
    def __init__(
        self,
        database: Database,
        songs: Songs,
        library: Library,
        gateway: EngineGateway,
        jobs: JobRunner,
        data_dir: Path,
        *,
        ipod_changed: Callable[[DeviceLibrary], None],
        library_changed: Callable[[], None],
        conflicting_apps: Callable[[], list[str]],
        ipod_free: Callable[[], int | None] = lambda: None,
    ) -> None:
        self.store = BatchStore(database)
        self.images = Images(data_dir / "images")
        self.playlists = PlaylistStore(database)
        self.propose = Proposals(
            database, songs, self.store, self.images, self.playlists, library
        )
        self._converter = Converter(data_dir / "converting", find_ffmpeg)
        self._ipod_free = ipod_free
        self._db = database
        self._library = library
        self._jobs = jobs
        self._undo_folder = data_dir / "undo"
        self._ipod_changed = ipod_changed
        self._library_changed = library_changed
        self.checkpoint: Callable[[str], None] = lambda _step: None
        """Called after each saved step. Tests use it to stop Redock at that moment."""

        def checkpoint(step: str) -> None:
            self.checkpoint(step)

        self._files = FileChanges(
            library, self.store, self.images, self._undo_folder, checkpoint
        )
        # Imported here because adding music builds on the file handling in this package.
        from redock.intake.files import IntakeFiles

        self.intake_files = IntakeFiles(library, self.store, find_ffmpeg, checkpoint)
        self._device = DeviceChanges(
            gateway,
            library,
            self.store,
            self.images,
            self._files,
            data_dir / "ipod-databases",
            conflicting_apps,
            checkpoint,
            self.playlists,
            songs.links,
            self._converter,
        )
        self._lock = threading.Lock()
        self.store.interrupted()
        self._clear_copies()

    def select(self, batch_id: int, item_ids: list[int] | None, selected: bool) -> None:
        with self._lock:
            self._require(batch_id, {"proposed"}, "This has already been decided.")
            self.store.select(batch_id, item_ids, selected)

    def reject(self, batch_id: int) -> None:
        with self._lock:
            self._require(batch_id, {"proposed"}, "This has already been decided.")
            self.store.update(batch_id, status="rejected", finished=int(time.time()))

    def withdraw(self, batch_id: int) -> None:
        """Take back an assistant's own proposal, while the owner hasn't decided on it.

        It stays in the history, so the owner can see where it went.
        """
        with self._lock:
            batch = self._require(batch_id, {"proposed"}, "This has already been decided.")
            if batch.source != "claude":
                raise NotAllowedError("The user made this change, so only they can reject it.")
            self.store.update(
                batch_id,
                status="rejected",
                message="An assistant took this proposal back. Nothing was changed.",
                finished=int(time.time()),
            )

    def delete(self, batch_id: int) -> None:
        """Take a change out of the history, with what was kept for undoing it.

        One that is half done can't go: its records are what finishes it or takes it back.
        """
        with self._lock:
            self._require(
                batch_id, CAN_DELETE, "Finish this or undo it first, then you can delete it."
            )
            self.store.delete(batch_id)
            shutil.rmtree(self._undo_folder / str(batch_id), ignore_errors=True)
            self._clear_copies()
            log.info("Change %d was deleted from the history", batch_id)

    def approve(self, batch_id: int) -> Job:
        with self._lock:
            self._require(batch_id, {"proposed"}, "This has already been decided.")
            items = self.store.items(batch_id, selected_only=True)
            if not items:
                raise NotAllowedError("Tick at least one song first.")
            self._check_ready(items)
            self._check_fits(items)
            return self._start(batch_id, "changed", recover=False)

    def resume(self, batch_id: int) -> Job:
        """Go on with what was being done, whether that was applying or undoing."""
        with self._lock:
            batch = self._require(batch_id, CAN_CONTINUE, "There is nothing left to do here.")
            self._check_ready(self.store.items(batch_id, selected_only=True))
            return self._start(batch_id, batch.target, recover=True)

    def undo(self, batch_id: int) -> Job:
        with self._lock:
            batch = self._require(batch_id, CAN_UNDO, "There is nothing to undo here.")
            if not batch.can_undo:
                raise NotAllowedError(
                    "This is too old to undo. Its saved originals were cleared."
                )
            self._check_ready(self.store.items(batch_id, selected_only=True))
            return self._start(batch_id, "original", recover=True)

    def resume_waiting(self) -> list[Job]:
        """Send every change that is waiting for the iPod, oldest first."""
        waiting = [b.id for b in self.store.all() if b.status == "waiting_for_ipod"]
        return [self.resume(batch_id) for batch_id in reversed(waiting)]

    def _require(
        self, batch_id: int, allowed: set[BatchStatus] | frozenset[BatchStatus], otherwise: str
    ) -> Batch:
        batch = self.store.get(batch_id)
        if batch is None:
            raise NotAllowedError("That change no longer exists.")
        if batch.status in ("applying", "undoing"):
            raise NotAllowedError("Redock is still working on this.")
        if batch.status not in allowed:
            raise NotAllowedError(otherwise)
        return batch

    def _check_ready(self, items: list[Item]) -> None:
        """Refuse before anything starts, if it clearly can't finish."""
        films = [item for item in items if item.video]
        items = [item for item in items if not item.video]
        if self.short_for_videos(films) > 0:
            raise NotAllowedError(
                "This PC is too full to prepare these videos. Free some space, or untick some."
            )
        if any(
            (item.library_state != "none" and item.kind != "playlist")
            or item.kind == "ipod_add"
            for item in items
        ):
            root = self._library.root()
            if root is None or not root.online:
                raise NotAllowedError("Connect the drive with your music first.")
            self._undo_folder.mkdir(parents=True, exist_ok=True)
            arriving = sum(item.size for item in items if item.kind == "add_song")
            if arriving + SPARE_BYTES > shutil.disk_usage(root.path).free:
                raise NotAllowedError(
                    "Your music drive is too full for these. Free some space."
                )
            needed = bytes_needed(items)
            if needed + SPARE_BYTES > shutil.disk_usage(self._undo_folder).free:
                raise NotAllowedError(
                    f"There isn't enough free space on this {COMPUTER} "
                    "to keep the originals for undo. "
                    "Free some space, or untick some songs."
                )
            largest = max((item.size for item in items), default=0)
            if largest * 2 > shutil.disk_usage(root.path).free:
                raise NotAllowedError("Your music drive is full. Free some space first.")

    def short_for_videos(self, items: list[Item]) -> int:
        """How many bytes this PC lacks for preparing the videos among these."""
        films = [i for i in items if i.video and not self._converter.has_video(i)]
        if not films:
            return 0
        return sum(map(size_on_ipod, films)) + SPARE_BYTES - self._converter.free()

    def _clear_copies(self) -> None:
        """Delete video copies that no unfinished change needs any more."""
        batches = self.store.all()
        if any(batch.status in ("applying", "undoing") for batch in batches):
            return  # that one clears up when it ends
        self._converter.clear(
            keep=[
                item
                for batch in batches
                if batch.status in CAN_CONTINUE and batch.target == "changed"
                for item in self.store.items(batch.id, selected_only=True)
                if item.video and not item.settled("changed")
            ]
        )

    def _check_fits(self, items: list[Item]) -> None:
        """The same sums as the preview, in case the iPod filled up after it was shown."""
        adding = [item for item in items if item.kind == "ipod_add"]
        if (
            any(item.after.get("convert") for item in adding)
            and not self._converter.available()
        ):
            raise NotAllowedError(
                "Some of these songs have to be converted to MP3, and FFmpeg does that. "
                "Install it and restart Redock, or untick those songs."
            )
        if any(item.video for item in adding) and not self._converter.available():
            raise NotAllowedError(
                "FFmpeg prepares videos for the iPod. Install it, then restart Redock."
            )
        free = self._ipod_free()
        needed = sum(size_on_ipod(item) for item in adding) + IPOD_SPARE_BYTES
        if adding and free is not None and needed > free:
            raise NotAllowedError(
                f"These songs need {(needed - free) / 1e9:.1f} GB more than the iPod has "
                "free. Untick some of them."
            )

    def _start(self, batch_id: int, target: Target, *, recover: bool) -> Job:
        status = "applying" if target == "changed" else "undoing"
        self.store.update(batch_id, status=status, target=target, message="", finished=None)
        return self._jobs.start(
            "batch",
            lambda job: self._run(batch_id, target, recover, job),
            always_new=True,
        )

    def _run(self, batch_id: int, target: Target, recover: bool, job: JobContext) -> str:
        batch = self.store.get(batch_id)
        assert batch is not None
        items = self.store.items(batch_id, selected_only=True)
        log.info(
            "Change %d (%s): %d items, going to %s", batch_id, batch.title, len(items), target
        )
        for item in items:
            if item.message:
                item.message = ""
                self.store.save(item, "message")
        status: BatchStatus
        message = ""
        try:
            with self._library.changing:
                self._library_side(items, target, job)
                message = self._ipod_side(batch, items, target, recover, job)
                if target == "original":
                    self._remove_copies(items)
            status = _result(items, target, waiting=bool(message))
        except InterruptedWriteError as error:
            log.warning("The iPod was interrupted: %s", error)
            status = "needs_recovery"
            message = (
                "The iPod was interrupted while Redock was writing to it. Choose Continue "
                "to finish, or Undo to take it back."
            )
        except StoppedError as error:
            status = "partial" if target == "changed" else "undo_partial"
            message = str(error)
        except JobCancelledError:
            status = "partial" if target == "changed" else "undo_partial"
            message = "You stopped this before it finished."
        except Exception:
            log.exception("A batch stopped unexpectedly")
            self.store.update(
                batch_id,
                status="needs_recovery",
                message="Redock hit an unexpected problem. Choose Continue or Undo.",
            )
            raise
        finally:
            self._library_changed()
        self.store.update(batch_id, status=status, message=message, finished=int(time.time()))
        log.info("Change %d is now %s. %s", batch_id, status, message)
        for item in items:
            if item.message:
                log.warning("Change %d, %r: %s", batch_id, item.title, item.message)
        if status == "undone":
            shutil.rmtree(self._undo_folder / str(batch_id), ignore_errors=True)
        self._clear_old()
        self._clear_copies()
        return message

    def _library_side(self, items: list[Item], target: Target, job: JobContext) -> None:
        todo = [
            item
            for item in items
            if item.kind in LIBRARY_KINDS and not item.library_settled(target)
        ]
        for number, item in enumerate(todo):
            job.check()
            job.report(number, len(todo), "Changing your library", item.title)
            try:
                if item.kind == "playlist":
                    self._move_playlist(item, target)
                    continue
                root = self._library.root()
                if root is None or not root.online:
                    raise StoppedError("The drive with your music was unplugged.")
                if item.kind == "trash_song":
                    self._files.trash_song(item, root.path, target)
                elif item.kind == "add_song":
                    self.intake_files.move(item, root.path, target)
                else:
                    self._files.move(item, root.path, target)
            except ItemProblem as problem:
                self._note(item, problem)

    def _move_playlist(self, item: Item, target: Target) -> None:
        assert item.playlist_id is not None
        wanted, other = item.after, item.before
        if target == "original":
            wanted, other = other, wanted
        now = self.playlists.get(item.playlist_id)
        if not same_content(now.content() if now else {}, other):
            raise ItemProblem("This playlist was changed again. Undo the later change first.")
        with self._db.write():
            self.playlists.put(item.playlist_id, wanted)
            item.library_state = target
            self.store.save(item, "library_state")
        self.checkpoint("library_done")

    def _ipod_side(
        self, batch: Batch, items: list[Item], target: Target, recover: bool, job: JobContext
    ) -> str:
        """Returns why the iPod has to wait, or nothing."""
        todo = [
            item
            for item in items
            if (
                # The iPod never gets ahead of a library change that couldn't be made.
                item.kind in LIBRARY_KINDS
                and item.library_state == target
                and not item.ipod_settled(target)
            )
            or (item.kind in IPOD_KINDS and not item.ipod_settled(target))
            or (
                item.kind == "copy_to_library"
                and target == "changed"
                and item.library_state == "original"
            )
        ]
        if not todo:
            return ""
        job.check()
        job.report(0, 0, "Reading the iPod")
        try:
            after = self._device.run(
                todo,
                target,
                batch.device_id,
                recover=recover,
                report=job.report,
                cancel=job.cancel,
                every=items,
            )
        except (WaitForIPodError, EngineError) as error:
            return str(error)
        self._ipod_changed(after)
        self._db.set_setting(LAST_SYNCED, str(int(time.time())))
        job.check()
        return ""

    def _remove_copies(self, items: list[Item]) -> None:
        """Move songs that this batch copied into the library to Redock's trash."""
        root = self._library.root()
        for item in items:
            if item.kind not in ("copy_to_library", "ipod_remove") or not item.changed_sha:
                continue
            if not item.ipod_settled("original"):
                continue  # it may be the only copy left
            try:
                if root is None or not root.online:
                    raise ItemProblem("Connect the drive with your music first.")
                self._files.trash(item, root.path)
            except ItemProblem as problem:
                self._note(item, problem)

    def _note(self, item: Item, problem: ItemProblem) -> None:
        item.message = str(problem)
        self.store.save(item, "message")

    def _clear_old(self) -> None:
        """Forget the originals of old batches, so undo copies don't fill the PC."""
        kept = 0
        size = 0
        for batch in self.store.all():
            folder = self._undo_folder / str(batch.id)
            if batch.status not in ("applied", "partial") or not batch.can_undo:
                continue
            kept += 1
            size += (
                sum(path.stat().st_size for path in folder.glob("*")) if folder.exists() else 0
            )
            # The newest can always be undone, however large it is.
            if kept > 1 and (kept > KEPT_BATCHES or size > UNDO_LIMIT_BYTES):
                self.store.update(batch.id, can_undo=0)
                shutil.rmtree(folder, ignore_errors=True)


def _result(items: list[Item], target: Target, *, waiting: bool) -> BatchStatus:
    if all(item.settled(target) for item in items):
        return "applied" if target == "changed" else "undone"
    if target == "changed":
        return "waiting_for_ipod" if waiting else "partial"
    return "undo_partial"
