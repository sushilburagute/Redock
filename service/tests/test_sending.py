"""What is sent to the iPod, what is taken away, and what the owner is told about it."""

import logging
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from redock.batches.convert import why_convert
from redock.batches.service import NotAllowedError
from redock.library.audio import read_audio
from redock.logs import read_log, redact, start_logging
from redock.sample.music import write_mp3
from tests.test_batches import World

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="FFmpeg isn't installed"
)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    yield world
    world.redock.close()


def tone(path: Path, *options: str, title: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    source = "sine=frequency=300:duration=4:sample_rate=44100"
    tags = ["-metadata", f"title={title}", "-metadata", "artist=Artist", "-metadata", "album=A"]
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, *options, *tags]
    subprocess.run([*command, str(path)], check=True)


@needs_ffmpeg
def test_songs_the_ipod_cannot_play_are_sent_as_mp3(world: World) -> None:
    tone(world.music / "Lossless.flac", title="Lossless")
    tone(world.music / "Plain.m4a", "-c:a", "aac", title="Plain")
    tone(world.music / "Sharp.m4a", "-c:a", "alac", "-ar", "96000", title="Sharp")
    before = world.files()
    world.ready()
    batch = world.redock.batches.propose.sync("Sync", "you")
    items = {i.title: i for i in world.redock.batches.store.items(batch.id)}
    assert items["Lossless"].after["convert"] == "FLAC"
    assert items["Sharp"].after["convert"] == "high-resolution Apple Lossless"
    assert items["Plain"].after == items["Library only"].after == {}

    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    device = world.gateway._connected
    assert device
    kinds = {t.title: Path(t.location).suffix for t in device.tracks}
    assert (kinds["Lossless"], kinds["Sharp"], kinds["Plain"]) == (".mp3", ".mp3", ".m4a")
    sent = world.folder / "sent.mp3"
    sent.write_bytes(
        world.gateway.files[next(t.track_id for t in device.tracks if t.title == "Lossless")]
    )
    assert read_audio(sent).title == "Lossless"
    assert world.files() == before, "the library keeps its own files"
    assert not (world.folder / "data" / "converting").exists()
    # The MP3 on the iPod still counts as the same song.
    again = world.redock.batches.propose.sync("Sync", "you")
    assert {i.kind for i in world.redock.batches.store.items(again.id)} == {"ipod_remove"}


@needs_ffmpeg
def test_a_song_that_cannot_be_converted_does_not_hold_up_the_rest(world: World) -> None:
    tone(world.music / "Lossless.flac", title="Lossless")
    world.ready()
    batch = world.redock.batches.propose.sync("Sync", "you")
    broken = world.music / "Lossless.flac"
    broken.write_bytes(broken.read_bytes()[:9000])
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert any("couldn't be converted" in message for message in world.messages(batch))
    assert "Library only" in {title for title, *_ in world.ipod()[0]}


def test_what_cannot_fit_is_refused_before_anything_starts(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.ready()
    batch = world.redock.batches.propose.sync("Sync", "you")
    monkeypatch.setattr(world.redock.batches, "_ipod_free", lambda: 1000)
    with pytest.raises(NotAllowedError, match="more than the iPod has free"):
        world.redock.batches.approve(batch.id)
    assert world.status(batch) == "proposed"


def test_ordinary_songs_are_left_as_they_are(tmp_path: Path) -> None:
    write_mp3(tmp_path / "a.mp3", audio="a")
    assert why_convert(tmp_path / "a.mp3") == ""
    (tmp_path / "b.m4a").write_bytes(b"not music")
    assert why_convert(tmp_path / "b.m4a") == ""


def test_songs_are_removed_everywhere_and_can_come_back(world: World) -> None:
    folder = world.music / "Redock test"
    write_mp3(folder / "Inner" / "Test.mp3", audio="t", title="Test", artist="Artist")
    world.ready()
    files, ipod, songs = world.files(), world.ipod(), world.songs()
    ids = [int(songs[title][1:]) for title in ("Test", "Both one")]
    batch = world.redock.batches.propose.remove_songs("Remove", "you", ids)
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    assert not folder.exists()
    assert "Both one" not in {title for title, *_ in world.ipod()[0]}
    assert dict(world.ipod()[1])["Mix"] == ["iPod only", "iPod only", "Both two"]
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert (world.files(), world.ipod()) == (files, ipod)


def test_a_change_can_be_deleted_unless_it_is_half_done(world: World) -> None:
    world.ready()
    batches = world.redock.batches
    batch = batches.propose.edit_songs(
        "x", "you", {world.songs()["Both one"]: {"genre": "New"}}
    )
    batches.approve(batch.id)
    assert (world.folder / "data" / "undo" / str(batch.id)).exists()
    batches.store.update(batch.id, status="needs_recovery")
    with pytest.raises(NotAllowedError, match="Finish this or undo it first"):
        batches.delete(batch.id)
    batches.store.update(batch.id, status="applied")
    batches.delete(batch.id)
    assert batches.store.get(batch.id) is None
    assert batches.store.items(batch.id) == []
    assert not (world.folder / "data" / "undo" / str(batch.id)).exists()
    assert read_audio(world.music / "Both one.mp3").genre == "New", "the change itself stays"


def test_the_log_says_what_happened_without_saying_who(tmp_path: Path) -> None:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    try:
        start_logging(tmp_path)
        log = logging.getLogger("iPodDB")
        for _ in range(3):
            log.warning("Retained Unknown Data: artifact=%s", "iTunesDB")
        log.warning("Reading %s with Bearer abc.DEF-123", Path.home() / "Music")
        text = read_log(tmp_path)
        assert text.count("Retained Unknown Data") == 1
        assert "abc.DEF" not in text
        assert str(Path.home()) not in text
        assert "~" in text
        assert len(read_log(tmp_path, 1).splitlines()) == 1
    finally:
        for handler in set(root.handlers) - set(handlers):
            root.removeHandler(handler)
            handler.close()
        root.setLevel(level)
    assert redact("GET /x?token=abc123&a=1") == "GET /x?token=…&a=1"
