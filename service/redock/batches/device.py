"""The iPod side of a batch.

The iPod is read first, and every song is compared with both of its recorded versions.
That makes this safe to run again after any interruption: what is already done is
noticed, what isn't is done, and anything else is left alone and reported.
"""

import re
import shutil
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from redock.batches.convert import Converter
from redock.batches.files import FileChanges, ItemProblem, original_cover, sha256, tags_of
from redock.batches.images import Images
from redock.batches.store import BatchStore, Item, Target
from redock.engine.contract import (
    DeletePlaylist,
    DeviceEdit,
    DeviceGoneError,
    DeviceLibrary,
    DevicePlaylist,
    DeviceTrack,
    EditArtwork,
    EditPlays,
    EditRating,
    EditTags,
    EngineError,
    EngineGateway,
    MediaKind,
    NewFile,
    Outcome,
    OutcomeStatus,
    Progress,
    PutPlaylist,
    RemoveTrack,
    VideoDetails,
)
from redock.engine.errors import RecoveryNeededError
from redock.jobs.runner import Report
from redock.library.audio import UnreadableAudioError, read_audio
from redock.library.scan import Library
from redock.matching.linking import Song, link
from redock.platform.files import rename_new
from redock.playlists.store import PlaylistStore

COPIED_FOLDER = "Copied from iPod"
ADD_AT_ONCE = 25
VIDEO_KINDS = frozenset({MediaKind.MOVIE, MediaKind.TV_SHOW, MediaKind.MUSIC_VIDEO})
SPARE_BYTES = 200_000_000
"""Left free on the iPod, for its own database and temporary files."""
DATABASE_COPIES = 10
DATABASE_FILES = (
    "iPod_Control/iTunes/iTunesDB",
    "iPod_Control/iTunes/Play Counts",
    "iPod_Control/Artwork/ArtworkDB",
)


class WaitForIPodError(Exception):
    """The iPod side can't start yet. The message says what to do."""


class InterruptedWriteError(Exception):
    """A write stopped halfway and the iPod needs the owner's decision."""


class DeviceChanges:
    def __init__(
        self,
        gateway: EngineGateway,
        library: Library,
        store: BatchStore,
        images: Images,
        files: FileChanges,
        database_copies: Path,
        conflicting_apps: Callable[[], list[str]],
        checkpoint: Callable[[str], None],
        playlists: PlaylistStore,
        links: Callable[[], dict[int, int]],
        converter: Converter,
    ) -> None:
        self._converter = converter
        self._playlists = playlists
        self._links = links
        self._gateway = gateway
        self._library = library
        self._store = store
        self._images = images
        self._files = files
        self._database_copies = database_copies
        self._conflicting_apps = conflicting_apps
        self._checkpoint = checkpoint

    def run(
        self,
        items: Sequence[Item],
        target: Target,
        device_id: str,
        *,
        recover: bool,
        report: Report,
        cancel: threading.Event,
        every: Sequence[Item] = (),
    ) -> DeviceLibrary:
        """Bring the iPod side of these items to `target`. Returns the iPod as it is after.

        `every` is the whole batch, for finding songs that were added earlier in it.
        """
        if apps := self._conflicting_apps():
            names = " and ".join(apps)
            raise WaitForIPodError(f"Close {names}, then choose Continue.")
        current = self._load(device_id, recover=recover)
        if not current.device.supported:
            raise WaitForIPodError("Redock can only change an iPod Classic 6th gen.")

        def progress(step: Progress) -> None:
            report(step.done, step.total, step.label, step.item)

        every = every or items
        by_item = {item.id: item for item in items}
        edits: dict[int, list[DeviceEdit]] = {}
        adding: list[tuple[Item, Path]] = []
        returning: list[Item] = []
        by_id = {track.track_id: track for track in current.tracks}

        def sort_out(item: Item) -> None:
            if item.kind == "copy_to_library":
                self._copy_over(item, by_id)
            elif _is_presence(item):
                if (
                    _removes(item)
                    and "others" not in item.ipod_before
                    and item.device_track_id in by_id
                ):
                    self._done(item, target)  # it was never removed
                elif not self._find_added(item, current):
                    adding.append((item, self._source(item)))
                elif _removes(item):
                    returning.append(item)
                else:
                    self._done(item, target)
            elif found := self._edits(item, target, by_id, current):
                edits[item.id] = found

        # Always in this order, applying or undoing: songs arrive before the playlists that
        # need them, and leave only once no playlist does.
        leaving = [i for i in items if _is_presence(i) and not _should_exist(i, target)]
        playlists = [item for item in items if item.kind == "playlist"]
        self._each(
            [i for i in items if i not in leaving and i not in playlists], sort_out, cancel
        )
        if edits and not cancel.is_set():
            current = self._apply(edits, by_item, target, current, progress, cancel)
        if adding and not cancel.is_set():
            films = [pair for pair in adding if pair[0].video]
            adding = [pair for pair in adding if not pair[0].video]
            try:
                adding = self._converter.convert(
                    adding,
                    lambda done, total, song: report(
                        done, total, "Converting songs to MP3", song
                    ),
                    self._note,
                    cancel,
                )
                adding += self._converter.convert_videos(
                    films,
                    lambda done, total, title: report(done, total, "Preparing videos", title),
                    self._note,
                    cancel,
                )
                if adding and not cancel.is_set():
                    current = self._add(adding, returning, target, current, progress, cancel)
            finally:
                # Videos take long to make, so those that weren't sent wait for the next try.
                self._converter.clear(keep=[item for item in items if not item.settled(target)])
        if returning and not cancel.is_set():
            current = self._give_back(returning, target, current, progress, cancel)
        if playlists and not cancel.is_set():
            current = self._put_playlists(playlists, every, target, current, progress, cancel)
        if leaving and not cancel.is_set():
            by_id = {track.track_id: track for track in current.tracks}
            edits = {}

            def remove(item: Item) -> None:
                if found := self._edits(item, target, by_id, current):
                    edits[item.id] = found

            self._each(leaving, remove, cancel)
            if edits and not cancel.is_set():
                current = self._apply(edits, by_item, target, current, progress, cancel)
        return current

    def _each(
        self, items: Sequence[Item], do: Callable[[Item], None], cancel: threading.Event
    ) -> None:
        for item in items:
            if cancel.is_set():
                break
            try:
                do(item)
            except (ItemProblem, EngineError) as problem:
                self._note(item, str(problem))

    def _put_playlists(
        self,
        items: list[Item],
        every: Sequence[Item],
        target: Target,
        current: DeviceLibrary,
        progress: Callable[[Progress], None],
        cancel: threading.Event,
    ) -> DeviceLibrary:
        """Give the iPod its copy of each playlist, holding the songs that are on it."""
        present = {track.track_id for track in current.tracks}
        on_ipod = {
            track: device for device, track in self._links().items() if device in present
        }
        for item in every:
            if item.track_id is not None and item.device_track_id in present:
                on_ipod[item.track_id] = item.device_track_id
        edits: dict[int, DeviceEdit] = {}

        def plan(item: Item) -> None:
            lists = {playlist.playlist_id: playlist for playlist in current.playlists}
            linked = item.before.get("device_playlist_id")
            if "others" not in item.ipod_before:
                mine = lists.get(int(linked)) if linked else None
                now = self._playlists.get(str(item.playlist_id))
                seen = now.device_songs if now else item.before.get("device_songs", [])
                if target == "changed" and mine and list(mine.track_ids) != seen:
                    raise ItemProblem(
                        "This playlist was changed on the iPod too. Compare them first."
                    )
                item.ipod_before = {
                    "id": str(mine.playlist_id) if mine else None,
                    "others": [str(playlist_id) for playlist_id in lists],
                }
                self._store.save(item, "ipod_before")
                self._checkpoint("ipod_recorded")
            mine = self._its_playlist(item, current)
            wanted = item.after if target == "changed" else item.before
            if target == "original" and item.ipod_before["id"] is None:
                wanted = {}  # the iPod never had it
            if not wanted:
                if mine is None:
                    self._done(item, target)
                else:
                    edits[item.id] = DeletePlaylist(mine.playlist_id)
                return
            songs = tuple(
                found
                for song in wanted["songs"]
                if (found := on_ipod.get(song["track_id"], song["device_track_id"])) in present
            )
            if mine and (mine.name, mine.track_ids) == (wanted["name"], songs):
                self._playlists.set_device_copy(str(item.playlist_id), mine.playlist_id, songs)
                self._done(item, target)
            elif mine is None and not songs:
                self._done(item, target)
            else:
                edits[item.id] = PutPlaylist(
                    mine.playlist_id if mine else None, wanted["name"], songs
                )

        self._each(items, plan, cancel)
        if not edits or cancel.is_set():
            return current
        everything = list(edits.values())
        preview = self._gateway.preview_edits(everything)
        problem = " ".join(preview.problems)
        if not problem and (preview.removed_track_ids or preview.edited_track_ids):
            problem = "The iPod would have changed in a way you didn't approve, so it wasn't."
        if not problem:
            self._copy_database(current)
            problem = self._problem(
                self._write(lambda: self._gateway.apply_edits(everything, progress, cancel))
            )
        self._checkpoint("ipod_saved")
        current = self._gateway.load(current.device.device_id)
        for item in items:
            edit = edits.get(item.id)
            if edit is None:
                continue
            mine = self._its_playlist(item, current)
            kept = (
                mine is None
                if isinstance(edit, DeletePlaylist)
                else isinstance(edit, PutPlaylist)
                and mine is not None
                and mine.track_ids == edit.track_ids
            )
            if problem or not kept:
                self._note(item, problem or "The iPod didn't keep this playlist.")
                continue
            self._playlists.set_device_copy(
                str(item.playlist_id),
                mine.playlist_id if mine else None,
                mine.track_ids if mine else (),
            )
            self._done(item, target)
        return current

    @staticmethod
    def _its_playlist(item: Item, current: DeviceLibrary) -> DevicePlaylist | None:
        """The iPod's copy, including one made just before an interruption."""
        known = item.ipod_before.get("id")
        for playlist in current.playlists:
            if str(playlist.playlist_id) == known:
                return playlist
        # Made by this batch, or brought back by undoing it, so it has a new ID.
        others = set(item.ipod_before.get("others", ()))
        names = {item.before.get("name"), item.after.get("name")}
        return next(
            (
                p
                for p in current.playlists
                if str(p.playlist_id) not in others and p.name in names and not p.smart
            ),
            None,
        )

    def _load(self, device_id: str, *, recover: bool) -> DeviceLibrary:
        found = self._gateway.discover()
        if not found:
            raise WaitForIPodError("Connect your iPod, then choose Continue.")
        if device_id not in {device.device_id for device in found}:
            raise WaitForIPodError("This is for another iPod. Connect that one to continue.")
        try:
            return self._gateway.load(device_id)
        except RecoveryNeededError as error:
            if not recover:
                raise InterruptedWriteError(str(error)) from error
            # The earlier library is the one Redock recorded, so work on from there.
            result = self._gateway.recover(error.journal, keep_current=False)
            if result.status is OutcomeStatus.NEEDS_RECOVERY:
                raise InterruptedWriteError(result.message) from error
            return self._gateway.load(device_id)
        except DeviceGoneError as error:
            raise WaitForIPodError("Connect your iPod, then choose Continue.") from error

    # --- What to do for one item --------------------------------------------------

    def _edits(
        self,
        item: Item,
        target: Target,
        by_id: dict[int, DeviceTrack],
        current: DeviceLibrary,
    ) -> list[DeviceEdit]:
        if _adds(item) and item.device_track_id is None and item.ipod_before:
            self._find_added(item, current)
        track = by_id.get(item.device_track_id or 0)
        if _is_presence(item):
            if track is None:
                self._done(item, target)
                return []
            self._check_identity(item, track)
            if _removes(item):
                self._keep_before_removing(item, track, current)
            return [RemoveTrack(track.track_id)]
        if track is None:
            raise ItemProblem("This song is no longer on the iPod.")
        return self._tag_edits(item, target, track)

    def _tag_edits(self, item: Item, target: Target, track: DeviceTrack) -> list[DeviceEdit]:
        names = [name for name in item.after if name != "cover"]
        if target == "original" and not item.ipod_before:
            self._done(item, target)  # the iPod was never reached
            return []
        if not item.ipod_before:
            item.ipod_before = {name: getattr(track, name) for name in names}
            if "cover" in item.after:
                item.ipod_before["cover"] = self._cover_before(item, track)
            self._store.save(item, "ipod_before")
            self._checkpoint("ipod_recorded")
        wanted = item.after if target == "changed" else item.ipod_before
        other = item.ipod_before if target == "changed" else item.after
        now = {name: getattr(track, name) for name in names}
        if any(now[name] not in (wanted[name], other[name]) for name in names):
            raise ItemProblem("This song was changed on the iPod since. Review it again.")
        edits: list[DeviceEdit] = []
        if any(now[name] != wanted[name] for name in names if name != "rating"):
            edits.append(EditTags(track.track_id, tags_of(wanted)))
        if "rating" in names and now["rating"] != wanted["rating"]:
            edits.append(EditRating(track.track_id, wanted["rating"]))
        if "cover" in wanted:
            cover = wanted["cover"]
            if cover or track.has_artwork:
                image = self._images.read(cover) if cover else None
                edits.append(EditArtwork(track.track_id, image))
        if not edits:
            self._done(item, target)
        return edits

    def _cover_before(self, item: Item, track: DeviceTrack) -> str:
        """Keep the cover the iPod has now, preferring the library's sharper original."""
        if not track.has_artwork:
            return ""
        kept = self._files.undo_copy(item)
        image = original_cover(kept) if item.original_sha and kept.is_file() else None
        for candidate in (image, self._gateway.artwork(track.track_id)):
            if candidate:
                try:
                    return self._images.add(candidate)
                except ValueError:
                    continue
        raise ItemProblem("The iPod's current cover can't be saved for undo, so it was left.")

    def _check_identity(self, item: Item, track: DeviceTrack) -> None:
        expected = item.ipod_before.get("title", item.title)
        if track.title.strip() not in (expected.strip(), item.title.strip()):
            raise ItemProblem("The iPod now has a different song here, so it was left alone.")

    def _keep_before_removing(
        self, item: Item, track: DeviceTrack, current: DeviceLibrary
    ) -> None:
        """Save everything that removing would lose. If any of it fails, the song stays."""
        if item.kind == "ipod_remove" and item.library_state == "original":
            self._copy_over(item, {track.track_id: track})
        item.ipod_before = {
            "title": track.title,
            "plays": track.play_count,
            "rating": track.rating,
            "playlists": [
                [str(playlist.playlist_id), playlist.name, place]
                for playlist in current.playlists
                if not playlist.smart
                for place, track_id in enumerate(playlist.track_ids)
                if track_id == track.track_id
            ],
        }
        self._store.save(item, "ipod_before")
        self._checkpoint("ipod_recorded")

    def _copy_over(self, item: Item, by_id: dict[int, DeviceTrack]) -> None:
        """Copy a song that is only on the iPod into the library, and check the copy."""
        if item.library_state != "original":
            return
        track = by_id.get(item.device_track_id or 0)
        if track is None:
            raise ItemProblem("This song is no longer on the iPod.")
        root = self._library.root()
        if root is None or not root.online:
            raise ItemProblem("Connect the drive with your music, so the song can be copied.")
        if item.path and (done := root.path / item.path).is_file():
            if item.changed_sha and sha256(done) == item.changed_sha:
                self._finish_copy(item)
                return
            done.unlink()  # a copy that was cut short; only ever Redock's own
        suffix = Path(track.location).suffix.lower()
        folder = root.path / COPIED_FOLDER / _safe(track.artist or "Unknown artist")
        folder.mkdir(parents=True, exist_ok=True)
        path = _free_name(folder, _safe(track.title), suffix)
        new = path.with_name(f".{path.stem}.redock-new{suffix}")
        new.unlink(missing_ok=True)
        if shutil.disk_usage(folder).free < track.size_bytes * 2:
            raise ItemProblem("There isn't enough free space on your music drive.")
        self._gateway.copy_from_ipod(track.track_id, new)
        try:
            if track.size_bytes and new.stat().st_size != track.size_bytes:
                raise ItemProblem("The copy from the iPod was incomplete. Nothing was removed.")
            if suffix != ".wav":
                read_audio(new)
        except UnreadableAudioError as error:
            new.unlink(missing_ok=True)
            raise ItemProblem(
                "The iPod's file is damaged, so it was left where it is."
            ) from error
        except ItemProblem:
            new.unlink(missing_ok=True)
            raise
        item.path = path.relative_to(root.path).as_posix()
        item.changed_sha = sha256(new)
        self._store.save(item, "path", "changed_sha")
        self._checkpoint("copy_recorded")
        rename_new(new, path)
        self._finish_copy(item)

    def _finish_copy(self, item: Item) -> None:
        item.library_state = "changed"
        self._store.save(item, "library_state")
        self._checkpoint("library_done")

    def _source(self, item: Item) -> Path:
        if item.video:
            return _video_file(item)
        root = self._library.root()
        if root is None or not root.online:
            raise ItemProblem("Connect the drive with your music first.")
        path = self._library.file(item.track_id) if item.track_id else root.path / item.path
        if path is None or not path.is_file():
            raise ItemProblem("The song's file is missing from your library.")
        return path

    def _find_added(self, item: Item, current: DeviceLibrary) -> bool:
        """Notice a song added just before an interruption, so it isn't added twice.

        The first time, this records which similar songs the iPod already had. Only one
        that wasn't there then can be the one Redock added.
        """
        # Remembered, because undoing may come after the file has left the library.
        known = item.ipod_before.get("song")
        if known is None and item.video:
            known = [
                item.title,
                item.video["details"]["artist"],
                "",
                int(item.video["facts"]["duration_ms"]),
            ]
        if known is None:
            try:
                audio = read_audio(self._source(item))
            except UnreadableAudioError as error:
                raise ItemProblem(str(error)) from error
            known = [audio.title, audio.artist, audio.album, audio.duration_ms]
        title, artist, album, duration_ms = known
        wanted = Song(0, title, artist, album, duration_ms, 0)
        alike = [
            track.track_id
            for track in current.tracks
            if track.album == album
            and (track.kind in VIDEO_KINDS) == bool(item.video)
            and link(
                [
                    Song(
                        track.track_id,
                        track.title,
                        track.artist,
                        track.album,
                        track.duration_ms,
                        0,
                    )
                ],
                [wanted],
            )
        ]
        if "others" not in item.ipod_before:
            item.ipod_before["others"] = alike
            item.ipod_before["song"] = known
            self._store.save(item, "ipod_before")
            self._checkpoint("ipod_recorded")
            return False
        new = [track_id for track_id in alike if track_id not in item.ipod_before["others"]]
        if not new:
            return False
        item.device_track_id = new[0]
        self._store.save(item, "device_track_id")
        return True

    # --- Writing -------------------------------------------------------------------

    def _apply(
        self,
        edits: dict[int, list[DeviceEdit]],
        items: dict[int, Item],
        target: Target,
        current: DeviceLibrary,
        progress: Callable[[Progress], None],
        cancel: threading.Event,
    ) -> DeviceLibrary:
        everything = [edit for group in edits.values() for edit in group]
        preview = self._gateway.preview_edits(everything)
        removing = {e.track_id for e in everything if isinstance(e, RemoveTrack)}
        editing = {
            e.track_id for e in everything if isinstance(e, EditTags | EditArtwork | EditRating)
        }
        problem = " ".join(preview.problems)
        if not problem and (
            preview.removed_track_ids != removing or not preview.edited_track_ids <= editing
        ):
            problem = "The iPod would have changed in a way you didn't approve, so it wasn't."
        if not problem:
            self._copy_database(current)
            outcome = self._write(
                lambda: self._gateway.apply_edits(everything, progress, cancel)
            )
            problem = self._problem(outcome)
        self._checkpoint("ipod_saved")
        current = self._gateway.load(current.device.device_id)
        by_id = {track.track_id: track for track in current.tracks}
        for item_id, group in edits.items():
            if not problem and all(_happened(edit, by_id) for edit in group):
                self._done(items[item_id], target)
            else:
                self._note(items[item_id], problem or "The iPod didn't keep this change.")
        return current

    def _add(
        self,
        adding: list[tuple[Item, Path]],
        returning: list[Item],
        target: Target,
        current: DeviceLibrary,
        progress: Callable[[Progress], None],
        cancel: threading.Event,
    ) -> DeviceLibrary:
        size = sum(path.stat().st_size for _, path in adding)
        if size + SPARE_BYTES > current.device.free_bytes:
            short = (size + SPARE_BYTES - current.device.free_bytes) / 1e9
            for item, _ in adding:
                self._note(item, f"The iPod needs {short:.1f} GB more free space.")
            return current
        self._copy_database(current)
        waiting = [
            adding[start : start + ADD_AT_ONCE] for start in range(0, len(adding), ADD_AT_ONCE)
        ]
        label = (
            f"Copying {'videos' if all(i.video for i, _ in adding) else 'songs'} to the iPod"
        )
        done = shown = 0
        while waiting and not cancel.is_set():
            group = waiting.pop(0)
            names = {path.name: item.title for item, path in group}
            latest = [group[0][0].title]

            def show(
                step: Progress,
                before: int = done,
                count: int = len(group),
                names: dict[str, str] = names,
                latest: list[str] = latest,
            ) -> None:
                # Each group is prepared, which is quick, and then written. Saying how far
                # the whole lot has come makes more sense than starting over each time.
                part = step.done / step.total if step.total else 0.0
                writing = step.label == "Writing to the iPod"
                share = 0.1 + 0.85 * part if writing else 0.1 * part
                latest[0] = names.get(step.item, latest[0])
                # Writing goes over the songs more than once, to check them. Never count back.
                nonlocal shown
                shown = so_far = max(shown, before + int(count * share))
                progress(Progress(so_far, len(adding), label, latest[0]))

            show(Progress(0, 0, ""))
            files = [
                NewFile(key=str(item.id), path=path, video=_video_details(item))
                for item, path in group
            ]
            outcome = self._write(
                lambda files=files, show=show: self._gateway.add_files(files, show, cancel)  # type: ignore[misc]
            )
            self._checkpoint("ipod_saved")
            problem = self._problem(outcome)
            if problem and len(group) > 1 and outcome.status is OutcomeStatus.UNCHANGED:
                # One bad file stops the whole group, so find it by halves.
                half = len(group) // 2
                waiting[:0] = [group[:half], group[half:]]
                continue
            done += len(group)
            for item, _ in group:
                item.device_track_id = outcome.added.get(str(item.id))
                if item.device_track_id is None:
                    self._note(item, problem or "The iPod didn't keep this song.")
                    continue
                self._store.save(item, "device_track_id")
                if _removes(item):
                    returning.append(item)
                else:
                    self._done(item, target)
            if outcome.status is OutcomeStatus.RESTORED:
                break  # the iPod itself is failing, so don't keep trying
        return self._gateway.load(current.device.device_id)

    def _give_back(
        self,
        items: list[Item],
        target: Target,
        current: DeviceLibrary,
        progress: Callable[[Progress], None],
        cancel: threading.Event,
    ) -> DeviceLibrary:
        """Restore the plays, rating and playlist places of songs that were removed."""
        edits: list[DeviceEdit] = []
        lists = {str(p.playlist_id): (p, list(p.track_ids)) for p in current.playlists}
        changed: set[str] = set()
        places: list[tuple[int, str, int]] = []
        for item in items:
            assert item.device_track_id is not None
            edits.append(EditPlays(item.device_track_id, item.ipod_before.get("plays", 0)))
            edits.append(EditRating(item.device_track_id, item.ipod_before.get("rating", 0)))
            places += [
                (place, playlist_id, item.device_track_id)
                for playlist_id, _, place in item.ipod_before.get("playlists", [])
            ]
        # Lowest place first, so each one lands where it was.
        for place, playlist_id, track_id in sorted(places):
            if playlist_id in lists and lists[playlist_id][1].count(track_id) < sum(
                p[1:] == (playlist_id, track_id) for p in places
            ):
                lists[playlist_id][1].insert(place, track_id)
                changed.add(playlist_id)
        edits += [
            PutPlaylist(lists[key][0].playlist_id, lists[key][0].name, tuple(lists[key][1]))
            for key in sorted(changed)
        ]
        outcome = self._write(lambda: self._gateway.apply_edits(edits, progress, cancel))
        problem = self._problem(outcome)
        for item in items:
            if problem:
                self._note(item, f"The song is back, but its plays aren't yet. {problem}")
            else:
                self._done(item, target)
        return self._gateway.load(current.device.device_id)

    def _write(self, write: Callable[[], Outcome]) -> Outcome:
        try:
            outcome = write()
        except RecoveryNeededError as error:
            raise InterruptedWriteError(str(error)) from error
        except DeviceGoneError as error:
            raise WaitForIPodError(
                "The iPod was unplugged. Connect it again, then choose Continue."
            ) from error
        except EngineError as error:
            return Outcome(status=OutcomeStatus.UNCHANGED, message=str(error))
        if outcome.status is OutcomeStatus.NEEDS_RECOVERY:
            raise InterruptedWriteError(outcome.message)
        return outcome

    @staticmethod
    def _problem(outcome: Outcome) -> str:
        if outcome.status is OutcomeStatus.SAVED or outcome.message == "Nothing to change.":
            return ""
        return outcome.message or "The iPod wasn't changed."

    def _copy_database(self, current: DeviceLibrary) -> None:
        """Keep the iPod's database files as they were, for emergencies. Only a few MB."""
        root = Path(current.device.mount_point)
        present = [name for name in DATABASE_FILES if (root / name).is_file()]
        if not present:
            return
        target = self._database_copies / time.strftime("%Y-%m-%d %H%M%S")
        for name in present:
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, target / name)
        for old in sorted(self._database_copies.iterdir())[:-DATABASE_COPIES]:
            shutil.rmtree(old)

    def _done(self, item: Item, target: Target) -> None:
        item.ipod_state, item.message = target, ""
        if target == "original":
            item.ipod_before = {}
        self._store.save(item, "ipod_state", "message", "ipod_before")
        self._checkpoint("ipod_done")

    def _note(self, item: Item, message: str) -> None:
        item.message = message
        self._store.save(item, "message")


def _video_file(item: Item) -> Path:
    path = Path((item.video or {})["path"])
    try:
        stat = path.stat()
    except OSError as error:
        raise ItemProblem(
            "This video isn't there. Connect its drive, or check for videos again."
        ) from error
    if (stat.st_size, stat.st_mtime_ns) != (item.size, item.mtime_ns):
        raise ItemProblem("This video changed since. Check for videos and send it again.")
    return path


def _video_details(item: Item) -> VideoDetails | None:
    if not item.video:
        return None
    details = item.video["details"]
    return VideoDetails(
        kind=MediaKind(details["kind"]),
        show=details["show"],
        season=details["season"],
        episode=details["episode"],
    )


def _adds(item: Item) -> bool:
    return item.kind in ("ipod_add", "add_song")


def _removes(item: Item) -> bool:
    return item.kind in ("ipod_remove", "trash_song")


def _is_presence(item: Item) -> bool:
    return _adds(item) or _removes(item)


def _should_exist(item: Item, target: Target) -> bool:
    return _adds(item) == (target == "changed")


def _happened(edit: DeviceEdit, by_id: dict[int, DeviceTrack]) -> bool:
    match edit:
        case RemoveTrack(track_id):
            return track_id not in by_id
        case EditTags(track_id, changes):
            track = by_id.get(track_id)
            return track is not None and all(
                getattr(track, name) == value
                for name in changes.__slots__
                if (value := getattr(changes, name)) is not None
            )
        case EditRating(track_id, rating):
            track = by_id.get(track_id)
            return track is not None and track.rating == rating
        case EditArtwork(track_id, image):
            track = by_id.get(track_id)
            return track is not None and track.has_artwork == (image is not None)
    return True


def _safe(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:80].strip(" .")
    reserved = re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", cleaned)
    return f"_{cleaned}" if reserved or not cleaned else cleaned


def _free_name(folder: Path, name: str, suffix: str) -> Path:
    path = folder / f"{name}{suffix}"
    number = 2
    while path.exists():
        path = folder / f"{name} ({number}){suffix}"
        number += 1
    return path
