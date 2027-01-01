"""After something goes wrong: what the owner is told to do, and that doing it works."""

import logging
import shutil
import threading
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from redock.batches import convert, service
from redock.batches.service import find_ffmpeg
from redock.batches.store import Batch
from redock.engine.contract import DeviceGoneError, EditRating, EngineError, OutcomeStatus
from redock.logs import redact, start_logging
from redock.recovery import next_steps
from redock.sample.videos import make_video
from redock.status import read_status
from redock.support import describe, write_support_file
from tests.test_batches import PowerCut, World, edit

needs_ffmpeg = pytest.mark.skipif(find_ffmpeg() is None, reason="FFmpeg isn't installed")
CONNECT = "Connect your iPod with its cable, and wait until Redock shows it."
FINISH = "Choose Continue to finish, or Undo to take it all back."
AGAIN = "Choose Try again to finish, or Undo to take it all back."


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    world.ready()
    yield world
    world.redock.close()


def steps(world: World, batch: Batch, *apps: str) -> list[str]:
    now = world.redock.batches.store.get(batch.id)
    assert now
    return next_steps(world.redock, now, world.redock.batches.store.items(batch.id), apps)


def unplug(world: World) -> Any:
    connected = world.gateway._connected
    world.gateway.disconnect()
    world.redock.ipod.look()
    return connected


def plug_in(world: World, library: Any) -> None:
    world.gateway.connect(library)
    world.redock.ipod.look()


# --- Each failure -------------------------------------------------------------------


def test_an_unplugged_ipod(world: World) -> None:
    library = unplug(world)
    batch = edit(world, "Both one", genre="Rock")
    assert steps(world, batch) == [], "nothing has gone wrong yet"
    world.redock.batches.approve(batch.id)
    assert steps(world, batch) == [CONNECT, FINISH]
    plug_in(world, library)
    assert steps(world, batch) == [FINISH], "a step that is done goes away"
    world.redock.batches.resume(batch.id)
    assert world.status(batch) == "applied"
    assert steps(world, batch) == []


def test_unplugged_in_the_middle_of_writing(world: World) -> None:
    world.gateway.next_write = DeviceGoneError("gone")
    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "waiting_for_ipod"
    unplug(world)
    assert steps(world, batch) == [CONNECT, FINISH]


def test_a_crash(world: World) -> None:
    def stop(name: str) -> None:
        if name == "ipod_recorded":
            raise PowerCut

    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.checkpoint = stop
    with pytest.raises(PowerCut):
        world.redock.batches.approve(batch.id)
    world.restart()
    world.redock.ipod.look()
    assert world.status(batch) == "needs_recovery"
    assert steps(world, batch) == [FINISH]
    assert steps(world, batch, "iTunes")[0].startswith("Close iTunes")
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone"


def test_another_ipod_is_connected(world: World) -> None:
    library = unplug(world)
    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.approve(batch.id)
    plug_in(world, replace(library, device=replace(library.device, device_id="other")))
    assert steps(world, batch)[0].startswith("This change is for another iPod")


def test_a_full_ipod(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    library = world.gateway._connected
    assert library
    plug_in(world, replace(library, device=replace(library.device, free_bytes=100_000_000)))
    batch = world.redock.batches.propose.sync("Sync", "you")
    # It filled up after the check that comes before approving.
    monkeypatch.setattr(world.redock.batches, "_ipod_free", lambda: None)
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    first, *_, last = steps(world, batch)
    assert first.startswith("Make ") and first.endswith("more room on the iPod.")
    assert last == AGAIN


def test_a_missing_or_full_music_drive(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def cut(_name: str) -> None:
        raise PowerCut

    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.checkpoint = cut
    with pytest.raises(PowerCut):
        world.redock.batches.approve(batch.id)
    world.restart()
    world.redock.ipod.look()
    full = shutil.disk_usage(world.folder)._replace(free=0)
    with monkeypatch.context() as patched:
        patched.setattr(shutil, "disk_usage", lambda _path: full)
        assert "Free 1.0 GB on your music drive." in steps(world, batch)
    world.music.rename(world.music.with_name("Away"))
    assert steps(world, batch)[0] == "Connect the drive with your music."


def test_a_song_that_cannot_be_read(world: World) -> None:
    batch = world.redock.batches.propose.sync("Sync", "you")
    (world.music / "Library only.mp3").unlink()
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert steps(world, batch) == [
        "Read the reason beside each one below, and fix what you can.",
        AGAIN,
    ]


def test_a_failure_while_undoing_names_the_right_button(world: World) -> None:
    batch = edit(world, "Both one", genre="Rock")
    world.redock.batches.approve(batch.id)
    world.gateway.next_write = EngineError("No.")
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undo_partial"
    assert steps(world, batch)[-1] == "Choose Continue undoing."


# --- Videos keep what was already made ------------------------------------------------


@needs_ffmpeg
def test_finished_videos_outlive_an_interruption(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    ffmpeg = find_ffmpeg()
    assert ffmpeg
    videos = world.folder / "videos"
    for name in ("One", "Two"):
        make_video(videos / f"{name}.mkv", ffmpeg, "testsrc2=size=320x240:rate=15", 1)
    world.redock.videos.add_folder(videos)
    batch = world.redock.videos.send([v.id for v in world.redock.videos.all()], "screen")
    copies = world.folder / "data" / "converting"
    real, made, library = convert.make, [], world.gateway._connected

    def make_then_unplug(*arguments: Any, **options: Any) -> None:
        real(*arguments, **options)
        made.append(options["title"])
        world.gateway.disconnect()

    monkeypatch.setattr(convert, "make", make_then_unplug)
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "waiting_for_ipod"
    assert len(list(copies.iterdir())) == len(made) == 2

    (copies / "unfinished x.m4v").write_bytes(b"cut short")
    world.restart()
    assert len(list(copies.iterdir())) == 2, "only finished ones are kept"
    monkeypatch.setattr(service.shutil, "disk_usage", lambda _: (0, 0, 0))
    assert (
        world.redock.batches.short_for_videos(world.redock.batches.store.items(batch.id)) == 0
    )
    monkeypatch.undo()
    monkeypatch.setattr(convert, "make", make_then_unplug)
    assert library
    plug_in(world, library)
    world.redock.batches.resume(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    assert len(made) == 2, "nothing was converted twice"
    assert not copies.exists()


@needs_ffmpeg
def test_kept_videos_go_when_the_change_does(world: World) -> None:
    ffmpeg = find_ffmpeg()
    assert ffmpeg
    videos = world.folder / "videos"
    make_video(videos / "One.mkv", ffmpeg, "testsrc2=size=320x240:rate=15", 1)
    world.redock.videos.add_folder(videos)
    world.gateway.next_write = EngineError("No.")
    batch = world.redock.videos.send([world.redock.videos.all()[0].id], "screen")
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert len(list((world.folder / "data" / "converting").iterdir())) == 1
    world.redock.batches.delete(batch.id)
    assert not (world.folder / "data" / "converting").exists()


# --- Safe to unplug -------------------------------------------------------------------


def test_safe_to_unplug_only_after_ejecting(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def safe() -> bool:
        ipod = read_status(world.redock).ipod
        assert ipod
        return ipod.safe_to_unplug

    library = world.gateway._connected

    def refuse() -> None:
        raise EngineError("The iPod couldn't be ejected.")

    with monkeypatch.context() as patched:
        patched.setattr(world.gateway, "eject", refuse)
        with pytest.raises(EngineError):
            world.redock.ipod.eject()
    assert not safe()
    world.redock.ipod.eject()
    assert safe()
    world.redock.ipod.look()
    assert safe(), "looking and finding nothing changes nothing"
    plug_in(world, library)
    assert not safe()
    unplug(world)
    assert not safe(), "pulling the cable isn't ejecting, even if it was ejected before"


def test_an_ipod_that_cannot_be_read_is_not_safe_to_unplug(world: World) -> None:
    library = world.gateway._connected
    world.redock.ipod.eject()
    assert library
    world.gateway.connect(library)
    world.gateway.load(library.device.device_id)
    world.gateway.next_write = OutcomeStatus.NEEDS_RECOVERY
    world.gateway.apply_edits([EditRating(101, 100)], lambda _: None, threading.Event())
    world.redock.ipod.look()
    assert world.redock.ipod.interrupted
    assert not world.redock.ipod.ejected


# --- The support file -----------------------------------------------------------------


def test_the_support_file_helps_without_saying_who(world: World, tmp_path: Path) -> None:
    library = world.gateway._connected
    assert library
    named = replace(library, device=replace(library.device, name="Asha's iPod"))
    plug_in(world, named)
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    try:
        start_logging(world.folder / "data")
        log = logging.getLogger("redock.test")
        log.warning("Couldn't read %s on Asha's iPod", world.music / "Both one.mp3")
        log.warning(
            "Drive USBSTOR\\DISK&VEN_APPLE\\000A27001BC8EE01&0, serial number: 8K123ABCXYZ"
        )
        log.warning("Authorization: Bearer abcdef123456")
        saved = write_support_file(world.redock, tmp_path)
        again = write_support_file(world.redock, tmp_path)
    finally:
        for handler in set(root.handlers) - set(handlers):
            root.removeHandler(handler)
            handler.close()
        root.setLevel(level)
    assert saved != again
    text = saved.read_text(encoding="utf-8")
    for private in ("Asha", "000A27", "8K123", "abcdef", str(world.music), str(Path.home())):
        assert private not in text, private
    for useful in ("Redock ", "Database version", "ffmpeg: ", "GB free", "<music folder>"):
        assert useful in text, useful


def test_a_serial_number_never_reaches_the_log_page() -> None:
    assert redact("id 000a27001bc8ee01 here") == "id (serial number) here"
    assert redact("the serial is unknown") == "the serial is unknown"


def test_where_a_support_file_cannot_go(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError, match="doesn't exist"):
        write_support_file(world.redock, tmp_path / "nowhere")
    real = Path.is_dir
    monkeypatch.setattr(Path, "is_dir", lambda p: p.name == "iPod_Control" or real(p))
    with pytest.raises(ValueError, match="on an iPod"):
        write_support_file(world.redock, tmp_path)


def test_a_support_file_before_anything_is_set_up(tmp_path: Path) -> None:
    world = World(tmp_path)
    try:
        assert "Library: not chosen" in describe(world.redock)
    finally:
        world.redock.close()
