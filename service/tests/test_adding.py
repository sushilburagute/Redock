"""Adding new music as a batch: real audio, every stop point, and undo."""

import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from redock.batches.store import Batch
from redock.engine.contract import DeviceTrack
from redock.library.audio import read_audio
from redock.matching.fingerprint import find_fpcalc
from tests.test_batches import World, cut_power

FFMPEG = shutil.which("ffmpeg")
pytestmark = pytest.mark.skipif(
    FFMPEG is None or find_fpcalc() is None, reason="FFmpeg and Chromaprint are needed"
)


def make(path: Path, notes: int, **tags: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sound = "+".join(
        f"0.2*sin(2*PI*{220 + (notes * 37 + i * 61) % 700}*t)"
        f"*between(mod(t\\,6)\\,{i}\\,{i + 1})"
        for i in range(6)
    )
    given = [part for k, v in tags.items() for part in ("-metadata", f"{k}={v}")]
    subprocess.run(
        [
            *(str(FFMPEG), "-v", "error", "-f", "lavfi"),
            *("-i", f"aevalsrc={sound}:s=44100:d=20", "-ac", "2", *given, str(path)),
        ],
        check=True,
    )


@pytest.fixture(scope="session")
def songs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("inbox")
    album = {"artist": "New Band", "album": "Arrival", "album_artist": "New Band"}
    make(folder / "Arrival" / "01 One.flac", 1, title="One", track="1", **album)
    make(folder / "Arrival" / "02 दो.flac", 2, title="दो", track="2", **album)
    (folder / "Arrival" / "cover.jpg").write_bytes(b"a cover")
    (folder / "Arrival" / "01 One.lrc").write_text("[00:01.00]words")
    make(folder / "loose.mp3", 3, title="Loose", artist="Solo; Guest", album="Single")
    make(folder / "again.mp3", 1, title="One", **album)
    make(folder / "untagged.mp3", 4, title="Nameless")
    return folder


@pytest.fixture
def world(tmp_path: Path, songs: Path) -> Iterator[World]:
    world = World(tmp_path)
    world.ready()
    connect(world, songs)
    yield world
    world.redock.close()


def connect(world: World, songs: Path) -> None:
    inbox = world.music / "new downloads"
    shutil.copytree(songs, inbox)
    earlier = time.time() - 600
    for path in inbox.rglob("*"):
        os.utime(path, (earlier, earlier))
    world.redock.recognizer.fpcalc = find_fpcalc()


def check(world: World) -> dict[str, str]:
    world.redock.recognizer.fpcalc = find_fpcalc()
    world.redock.intake.check()
    found = world.redock.intake.checked()
    assert found
    return {song.source: song.decision for song in found.songs}


def propose(world: World) -> Batch:
    ready = [source for source, decision in check(world).items() if decision == "add"]
    return world.redock.intake.add(ready)


def state(world: World) -> Any:
    return world.files(), world.ipod()


def check_added(world: World) -> None:
    files = world.files()
    new = {name for name in files if name.startswith(("Arrival/", "Solo - Single/"))}
    assert new == {
        "Arrival/01 One.mp3",
        "Arrival/02 दो.mp3",
        "Arrival/cover.jpg",
        "Arrival/01 One.lrc",
        "Solo - Single/loose.mp3",
    }
    kept = {name for name in files if name.startswith("new downloads/")}
    assert kept == {
        "new downloads/_Originals/Arrival/01 One.flac",
        "new downloads/_Originals/Arrival/02 दो.flac",
        "new downloads/_Originals/loose.mp3",
        "new downloads/again.mp3",
        "new downloads/untagged.mp3",
    }
    song = read_audio(world.music / "Solo - Single/loose.mp3")
    assert (song.artist, song.album_artist) == ("Solo, Guest", "Solo")
    titles = [t.title for t in on_ipod(world)]
    assert sorted(t for t in titles if t in ("One", "दो", "Loose")) == ["Loose", "One", "दो"]


def on_ipod(world: World) -> tuple[DeviceTrack, ...]:
    connected = world.gateway._connected
    assert connected
    return connected.tracks


def test_the_folder_is_sorted_out(world: World) -> None:
    before = state(world)
    assert check(world) == {
        "Arrival/01 One.flac": "add",
        "Arrival/02 दो.flac": "add",
        "loose.mp3": "add",
        "again.mp3": "duplicate",
        "untagged.mp3": "problem",
    }
    assert state(world) == before


def test_songs_are_added_everywhere_and_can_be_taken_back(world: World) -> None:
    before = state(world)
    batch = propose(world)
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    check_added(world)
    assert world.redock.songs.compare().different == []
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert state(world) == before
    again = propose(world)
    world.redock.batches.approve(again.id)
    assert world.status(again) == "applied", world.messages(again)
    check_added(world)


@pytest.mark.parametrize("step", range(32))
@pytest.mark.parametrize("choice", ["continue", "undo"])
def test_stopping_while_adding(world: World, step: int, choice: str) -> None:
    before = state(world)
    batch = propose(world)
    if cut_power(world, step, lambda: world.redock.batches.approve(batch.id)):
        assert world.status(batch) == "needs_recovery"
        assert world.redock.ipod.look()
        if choice == "continue":
            world.redock.batches.resume(batch.id)
    if choice == "continue":
        assert world.status(batch) == "applied", world.messages(batch)
        check_added(world)
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert state(world) == before


@pytest.mark.parametrize("step", range(24))
def test_stopping_while_taking_back(world: World, step: int) -> None:
    before = state(world)
    batch = propose(world)
    world.redock.batches.approve(batch.id)
    if cut_power(world, step, lambda: world.redock.batches.undo(batch.id)):
        assert world.redock.ipod.look()
        world.redock.batches.resume(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert state(world) == before


def test_a_duplicate_can_be_added_anyway_beside_the_first(world: World) -> None:
    first = propose(world)
    world.redock.batches.approve(first.id)
    assert check(world)["again.mp3"] == "duplicate"
    batch = world.redock.intake.add(["again.mp3"])
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    assert (world.music / "New Band - Arrival" / "again.mp3").is_file()


def test_setting_aside_moves_only_what_will_not_be_added(world: World) -> None:
    check(world)
    with pytest.raises(ValueError, match="Only duplicates"):
        world.redock.intake.set_aside(["loose.mp3"])
    assert world.redock.intake.set_aside(["again.mp3", "untagged.mp3"]) == 2
    inbox = world.music / "new downloads"
    assert (inbox / "_Duplicates/again.mp3").is_file()
    assert (inbox / "_Problems/untagged.mp3").is_file()
    assert set(check(world)) == {"Arrival/01 One.flac", "Arrival/02 दो.flac", "loose.mp3"}


def test_an_edit_made_after_adding_survives_undo(world: World) -> None:
    batch = propose(world)
    world.redock.batches.approve(batch.id)
    path = world.music / "Solo - Single/loose.mp3"
    path.write_bytes(path.read_bytes() + b"\0")
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undo_partial"
    assert path.is_file() and "edited since" in " ".join(world.messages(batch))


def test_an_old_list_is_refused(world: World) -> None:
    with pytest.raises(ValueError, match="out of date"):
        world.redock.intake.add(["loose.mp3"])
    check(world)
    with pytest.raises(ValueError, match="can't be added"):
        world.redock.intake.add(["untagged.mp3"])
    (world.music / "new downloads" / "loose.mp3").write_bytes(b"changed")
    batch = world.redock.intake.add(["loose.mp3"])
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert "changed after it was checked" in " ".join(world.messages(batch))
