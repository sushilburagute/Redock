"""Batches against real files and an iPod in memory, including a stop at every step."""

import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from redock.batches.service import NotAllowedError
from redock.batches.store import Batch, Item
from redock.config import Config
from redock.core import Redock
from redock.engine.contract import DeviceLibrary, DevicePlaylist, DeviceTrack, OutcomeStatus
from redock.engine.fake import FakeGateway, sample_device
from redock.jobs.runner import Job, JobContext
from redock.library.audio import read_audio
from redock.sample.music import make_cover, write_mp3
from tests.helpers import FakeDrives

COVER = make_cover("new cover")


class PowerCut(BaseException):
    """Redock stops dead: nothing after this runs."""


class World:
    """A music folder and an iPod that outlive any one run of Redock."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.music = folder / "ssd" / "Music"
        self.drives = FakeDrives(ssd=folder / "ssd")
        tracks = []
        files = {}
        for n, (title, place) in enumerate(
            [
                ("Both one", "both"),
                ("Both two", "both"),
                ("Library only", "library"),
                ("Library edit", "library"),
                ("iPod only", "ipod"),
                ("iPod only two", "ipod"),
            ],
            start=1,
        ):
            tags: dict[str, Any] = {
                "title": title,
                "artist": "Artist",
                "album": "Album",
                "album_artist": "Artist",
                "genre": "Pop",
            }
            path = (self.music if place != "ipod" else folder / "elsewhere") / f"{title}.mp3"
            write_mp3(
                path,
                audio=title,
                duration_ms=180_000 + n * 5000,
                cover=make_cover("old"),
                **tags,
            )
            if place != "library":
                tracks.append(
                    DeviceTrack(
                        track_id=100 + n,
                        duration_ms=180_000 + n * 5000,
                        size_bytes=path.stat().st_size,
                        play_count=n,
                        rating=20 * (n % 5),
                        has_artwork=True,
                        location=f"iPod_Control/Music/F00/{n}.mp3",
                        **tags,
                    )
                )
                files[100 + n] = path.read_bytes()
        self.gateway = FakeGateway(
            DeviceLibrary(
                device=sample_device(),
                tracks=tuple(tracks),
                playlists=(
                    DevicePlaylist(
                        playlist_id=2**62, name="Mix", track_ids=(105, 101, 105, 102)
                    ),
                ),
                fingerprint="",
            )
        )
        self.gateway.files = files
        self.gateway.artwork_by_track = {t.track_id: make_cover("old") for t in tracks}
        self.redock = self.start()

    def start(self) -> Redock:
        redock = Redock(Config(data_dir=self.folder / "data"), self.gateway, drives=self.drives)

        def run_now(
            kind: str, work: Callable[[JobContext], str], *, always_new: bool = False
        ) -> Job:
            work(JobContext(lambda *_: None, threading.Event()))
            return Job(1, kind, "done")

        redock.jobs.start = run_now  # type: ignore[method-assign]
        redock.batches._device._conflicting_apps = list
        return redock

    def restart(self) -> Redock:
        self.redock.close()
        self.redock = self.start()
        return self.redock

    def ready(self) -> Redock:
        self.redock.choose_library(self.music)
        assert self.redock.ipod.look()
        return self.redock

    def songs(self) -> dict[str, str]:
        return {s.title: s.id for s in self.redock.songs.all()}

    def files(self) -> dict[str, bytes]:
        return {
            p.relative_to(self.music).as_posix(): p.read_bytes()
            for p in self.music.rglob("*")
            if p.is_file() and ".redock-trash" not in p.parts
        }

    def ipod(self) -> tuple[Any, Any]:
        """What the owner would see on the iPod, without its internal numbering."""
        library = self.gateway._connected
        assert library
        names = {t.track_id: t.title for t in library.tracks}
        return (
            sorted(
                (t.title, t.artist, t.genre, t.play_count, t.rating) for t in library.tracks
            ),
            [(p.name, [names[i] for i in p.track_ids]) for p in library.playlists],
        )

    def everything(self) -> Batch:
        """One batch with every kind of change."""
        r, ids = self.redock, self.songs()
        propose = r.batches.propose
        cover = r.batches.images.add(COVER)
        device = r.songs.device_id()
        rows = propose._tracks()
        links = propose._links(device)
        both, edited = int(ids["Both one"][1:]), int(ids["Library edit"][1:])
        items: list[Item | None] = [
            propose._library_edit(
                rows[both], links[both], {"title": "New", "year": 2001}, cover
            ),
            propose._library_edit(rows[edited], None, {"genre": "Rock"}, None),
            propose._ipod_edit(102, {"genre": "Jazz"}, None),
            propose._add(rows[int(ids["Library only"][1:])]),
            propose._remove(propose._device_track(device, 105), selected=True),
        ]
        batch = r.batches.store.add("Everything", "you", device, [i for i in items if i])
        copy = propose.copy_to_library("x", "you", [ids["iPod only two"]])
        with r.db.write() as db:
            db.execute(
                "UPDATE batch_item SET batch_id = ? WHERE batch_id = ?", (batch.id, copy.id)
            )
        return batch

    def status(self, batch: Batch) -> str:
        found = self.redock.batches.store.get(batch.id)
        assert found
        return found.status

    def messages(self, batch: Batch) -> list[str]:
        found = self.redock.batches.store.get(batch.id)
        assert found
        items = self.redock.batches.store.items(batch.id)
        return [found.message, *(i.message for i in items)]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    world.ready()
    yield world
    world.redock.close()


def check_applied(world: World) -> None:
    files = world.files()
    edited = read_audio(world.music / "Both one.mp3")
    assert (edited.title, edited.year, edited.artwork) == ("New", 2001, COVER)
    assert read_audio(world.music / "Library edit.mp3").genre == "Rock"
    assert "Copied from iPod/Artist/iPod only.mp3" in files
    assert "Copied from iPod/Artist/iPod only two.mp3" in files
    assert not [name for name in files if "redock-new" in name]
    songs, playlists = world.ipod()
    assert [s[0] for s in songs] == ["Both two", "Library only", "New", "iPod only two"]
    assert {s[0]: s[2] for s in songs}["Both two"] == "Jazz"
    assert playlists == [("Mix", ["New", "Both two"])]


def test_apply_then_undo_restores_everything(world: World) -> None:
    files, ipod = world.files(), world.ipod()
    batch = world.everything()
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    check_applied(world)
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert world.files() == files
    assert world.ipod() == ipod


def steps(tmp_path: Path) -> list[str]:
    """Every step that one whole batch goes through, in order."""
    world = World(tmp_path)
    world.ready()
    seen: list[str] = []
    world.redock.batches.checkpoint = seen.append
    batch = world.everything()
    world.redock.batches.approve(batch.id)
    seen.append("|")
    world.redock.batches.undo(batch.id)
    world.redock.close()
    return seen


STEPS = 40
"""More than a batch has; the extra runs check that nothing was cut short."""


def cut_power(world: World, step: int, action: Callable[[], object]) -> bool:
    """Run until the given step, then stop dead. False if it finished first."""
    count = 0

    def checkpoint(_name: str) -> None:
        nonlocal count
        count += 1
        if count > step:
            raise PowerCut

    world.redock.batches.checkpoint = checkpoint
    try:
        action()
    except PowerCut:
        world.restart()
        return True
    world.redock.batches.checkpoint = lambda _name: None
    return False


def test_the_step_count_covers_a_whole_batch(tmp_path: Path) -> None:
    seen = steps(tmp_path)
    middle = seen.index("|")
    assert 15 < middle < STEPS and 5 < len(seen) - middle < STEPS


@pytest.mark.parametrize("step", range(STEPS))
@pytest.mark.parametrize("choice", ["continue", "undo"])
def test_stopping_while_applying(world: World, step: int, choice: str) -> None:
    files, ipod = world.files(), world.ipod()
    batch = world.everything()
    if cut_power(world, step, lambda: world.redock.batches.approve(batch.id)):
        assert world.status(batch) == "needs_recovery"
        assert world.redock.ipod.look()
        if choice == "continue":
            world.redock.batches.resume(batch.id)
    if choice == "continue":
        assert world.status(batch) == "applied", world.messages(batch)
        check_applied(world)
    # Undo has to work straight from the wreck, and after a repaired apply.
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert world.files() == files
    assert world.ipod() == ipod


@pytest.mark.parametrize("step", range(STEPS))
def test_stopping_while_undoing(world: World, step: int) -> None:
    files, ipod = world.files(), world.ipod()
    batch = world.everything()
    world.redock.batches.approve(batch.id)
    if cut_power(world, step, lambda: world.redock.batches.undo(batch.id)):
        assert world.status(batch) == "needs_recovery"
        assert world.redock.ipod.look()
        world.redock.batches.resume(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert world.files() == files
    assert world.ipod() == ipod


def test_nothing_resumes_by_itself(world: World) -> None:
    batch = world.everything()
    assert cut_power(world, 3, lambda: world.redock.batches.approve(batch.id))
    before = world.files(), world.ipod()
    world.restart()
    assert world.status(batch) == "needs_recovery"
    assert (world.files(), world.ipod()) == before


# --- Waiting for the iPod ------------------------------------------------------------


def edit(world: World, song: str, /, **changes: Any) -> Batch:
    return world.redock.batches.propose.edit_songs(
        "Edit", "claude", {world.songs()[song]: changes}
    )


def test_without_the_ipod_the_library_changes_and_the_ipod_waits(world: World) -> None:
    ipod = world.ipod()
    connected = world.gateway._connected
    assert connected
    world.gateway.disconnect()
    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "waiting_for_ipod"
    assert "Connect your iPod" in world.messages(batch)[0]
    assert read_audio(world.music / "Both one.mp3").genre == "Rock"
    world.gateway.connect(connected)
    assert world.ipod() == ipod
    world.redock.batches.resume(batch.id)
    assert world.status(batch) == "applied"
    assert ("Both one", "Artist", "Rock", 1, 20) in world.ipod()[0]


def test_undo_while_waiting_never_needs_the_ipod(world: World) -> None:
    files = world.files()
    world.gateway.disconnect()
    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.approve(batch.id)
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone" and world.files() == files


def test_itunes_blocks_ipod_writes(world: World) -> None:
    ipod = world.ipod()
    world.redock.batches._device._conflicting_apps = lambda: ["iTunes"]
    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "waiting_for_ipod"
    assert "Close iTunes" in world.messages(batch)[0]
    assert world.ipod() == ipod


def test_another_ipod_is_never_changed(world: World) -> None:
    batch = edit(world, "Both one", genre="Rock")
    connected = world.gateway._connected
    assert connected
    other = replace(connected, device=replace(connected.device, device_id="other"))
    world.gateway.connect(other)
    before = world.ipod()
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "waiting_for_ipod"
    assert world.ipod() == before


@pytest.mark.parametrize("ending", [OutcomeStatus.UNCHANGED, OutcomeStatus.RESTORED])
def test_a_failed_ipod_write_can_be_retried_or_undone(
    world: World, ending: OutcomeStatus
) -> None:
    files, ipod = world.files(), world.ipod()
    batch = edit(world, "Both one", genre="Rock")
    world.gateway.next_write = ending
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert world.messages(batch)[1]
    world.redock.batches.resume(batch.id)
    assert world.status(batch) == "applied"
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone"
    assert (world.files(), world.ipod()) == (files, ipod)


@pytest.mark.parametrize("choice", ["resume", "undo"])
def test_an_interrupted_ipod_write_waits_for_a_decision(world: World, choice: str) -> None:
    ipod = world.ipod()
    batch = edit(world, "Both one", genre="Rock")
    world.gateway.next_write = OutcomeStatus.NEEDS_RECOVERY
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "needs_recovery"
    getattr(world.redock.batches, choice)(batch.id)
    if choice == "resume":
        assert world.status(batch) == "applied", world.messages(batch)
    else:
        assert world.status(batch) == "undone", world.messages(batch)
        assert world.ipod() == ipod


# --- Things that changed in the meantime ----------------------------------------------


def test_a_song_changed_after_the_proposal_is_skipped(world: World) -> None:
    batch = world.redock.batches.propose.edit_songs(
        "Two",
        "claude",
        {
            world.songs()["Both one"]: {"genre": "Rock"},
            world.songs()["Both two"]: {"genre": "Rock"},
        },
    )
    path = world.music / "Both one.mp3"
    write_mp3(path, audio="different", title="Both one")
    theirs = path.read_bytes()
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert "changed after the proposal" in " ".join(world.messages(batch))
    assert path.read_bytes() == theirs
    assert read_audio(world.music / "Both two.mp3").genre == "Rock"
    assert ("Both one", "Artist", "Pop", 1, 20) in world.ipod()[0]


def test_undo_refuses_to_overwrite_a_later_change(world: World) -> None:
    first = edit(world, "Library edit", genre="Rock")
    world.redock.batches.approve(first.id)
    second = edit(world, "Library edit", genre="Jazz")
    world.redock.batches.approve(second.id)
    world.redock.batches.undo(first.id)
    assert world.status(first) == "undo_partial"
    assert "later change" in world.messages(first)[1]
    assert read_audio(world.music / "Library edit.mp3").genre == "Jazz"
    world.redock.batches.undo(second.id)
    world.redock.batches.resume(first.id)
    assert world.status(first) == "undone"
    assert read_audio(world.music / "Library edit.mp3").genre == "Pop"


def test_unticked_songs_are_left_alone(world: World) -> None:
    batch = world.everything()
    items = world.redock.batches.store.items(batch.id)
    world.redock.batches.select(batch.id, None, False)
    with pytest.raises(NotAllowedError, match="Tick at least one"):
        world.redock.batches.approve(batch.id)
    world.redock.batches.select(batch.id, [items[1].id], True)
    files, ipod = world.files(), world.ipod()
    world.redock.batches.approve(batch.id)
    changed = {name for name, data in world.files().items() if files.get(name) != data}
    assert changed == {"Library edit.mp3"} and world.ipod() == ipod


def test_a_decided_batch_cannot_be_decided_again(world: World) -> None:
    batch = edit(world, "Library edit", genre="Rock")
    world.redock.batches.reject(batch.id)
    for action in (
        world.redock.batches.approve,
        world.redock.batches.undo,
        world.redock.batches.resume,
        world.redock.batches.reject,
    ):
        with pytest.raises(NotAllowedError):
            action(batch.id)


def test_a_song_that_cannot_be_copied_stays_on_the_ipod(world: World) -> None:
    del world.gateway.files[105]
    ipod = world.ipod()
    batch = world.redock.batches.propose.sync("Sync", "you")
    world.redock.batches.select(batch.id, None, False)
    removal = next(
        i
        for i in world.redock.batches.store.items(batch.id)
        if i.kind == "ipod_remove" and i.device_track_id == 105
    )
    world.redock.batches.select(batch.id, [removal.id], True)
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert world.ipod() == ipod


# --- Sync ---------------------------------------------------------------------------


def test_sync_settles_everything_and_never_ticks_removals(world: World) -> None:
    batch = world.redock.batches.propose.sync("Sync", "you")
    items = world.redock.batches.store.items(batch.id)
    assert {(i.kind, i.selected) for i in items} == {("ipod_add", True), ("ipod_remove", False)}
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    assert world.redock.songs.compare().only_in_library == []
    assert len(world.redock.songs.compare().only_on_ipod) == 2


def test_sync_leaves_a_tag_the_library_lacks_for_the_owner_to_decide(world: World) -> None:
    connected = world.gateway._connected
    assert connected
    one, two, *rest = connected.tracks
    changed = (replace(one, year=1999), replace(two, genre="Old"), *rest)
    world.gateway.change_outside(replace(connected, tracks=changed))
    world.redock.ipod.look()
    batch = world.redock.batches.propose.sync("Sync", "you")
    edits = [i for i in world.redock.batches.store.items(batch.id) if i.kind == "ipod_edit"]
    assert [(i.title, i.after, i.selected) for i in edits] == [
        ("Both one", {"year": 0}, False),
        ("Both two", {"genre": "Pop"}, True),
    ]


def test_overlapping_batches_are_noticed(world: World) -> None:
    first = edit(world, "Both one", genre="Rock")
    second = edit(world, "Both one", genre="Jazz")
    other = edit(world, "Both two", genre="Jazz")
    assert world.redock.batches.store.overlapping(first.id) == [second.id]
    assert world.redock.batches.store.overlapping(other.id) == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"genre": "Pop"}, "already have"),
        ({"title": " "}, "needs a title"),
        ({"year": 99999}, "must be from 0"),
        ({"year": True}, "must be from 0"),
        ({"path": "x"}, "can't edit"),
        ({"title": "a\x00b"}, "can't be stored"),
        ({"title": "x" * 2000}, "up to"),
    ],
)
def test_bad_edits_are_refused_when_proposed(
    world: World, changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        edit(world, "Both one", **changes)
    assert world.redock.batches.store.all() == []
