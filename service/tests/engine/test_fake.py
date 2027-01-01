from pathlib import Path
from threading import Event

import pytest

from redock.engine.contract import EditRating, EngineError, MediaKind, NewFile, OutcomeStatus
from redock.engine.fake import FakeGateway, sample_library


def test_sample_library_is_repeatable_and_varied() -> None:
    library = sample_library(300, seed=7)
    assert library == sample_library(300, seed=7)
    assert library != sample_library(300, seed=8)
    assert len(library.tracks) == 300
    assert len({track.track_id for track in library.tracks}) == 300
    assert any("\u0900" <= letter <= "\u097f" for t in library.tracks for letter in t.title)
    assert any(", " in track.artist for track in library.tracks)
    assert {True, False} == {track.has_artwork for track in library.tracks}
    assert any(track.pending_plays for track in library.tracks)
    assert {track.kind for track in library.tracks} >= {MediaKind.MUSIC, MediaKind.MOVIE}


def test_no_library_means_no_ipod() -> None:
    gateway = FakeGateway()
    assert gateway.discover() == []
    gateway.connect(sample_library(10))
    assert len(gateway.discover()) == 1


def test_a_write_saves_waiting_plays() -> None:
    library = sample_library(50)
    gateway = FakeGateway(library)
    gateway.load(library.device.device_id)
    gateway.apply_edits([EditRating(library.tracks[0].track_id, 20)], lambda _: None, Event())
    after = gateway.load(library.device.device_id)
    assert [t.play_count for t in after.tracks] == [t.play_count for t in library.tracks]
    assert not any(track.pending_plays for track in after.tracks)


@pytest.mark.parametrize("keep_current", [True, False])
def test_interrupted_write_can_be_recovered(keep_current: bool) -> None:
    library = sample_library(10)
    gateway = FakeGateway(library)
    gateway.load(library.device.device_id)
    gateway.next_write = OutcomeStatus.NEEDS_RECOVERY
    edit = EditRating(library.tracks[0].track_id, 20)
    outcome = gateway.apply_edits([edit], lambda _: None, Event())
    assert outcome.journal is not None
    with pytest.raises(EngineError, match="interrupted"):
        gateway.apply_edits([edit], lambda _: None, Event())
    gateway.recover(outcome.journal, keep_current=keep_current)
    rating = gateway.load(library.device.device_id).tracks[0].rating
    assert rating == (20 if keep_current else library.tracks[0].rating)


def test_added_files_come_back_by_key(tmp_path: Path) -> None:
    song = tmp_path / "Song.mp3"
    song.write_bytes(b"")
    library = sample_library(10)
    gateway = FakeGateway(library)
    gateway.load(library.device.device_id)
    outcome = gateway.add_files([NewFile(key="a", path=song)], lambda _: None, Event())
    after = gateway.load(library.device.device_id)
    assert outcome.added == {"a": after.tracks[-1].track_id}
    assert after.tracks[-1].title == "Song"
    with pytest.raises(EngineError):
        gateway.add_files(
            [NewFile(key="b", path=tmp_path / "gone.mp3")], lambda _: None, Event()
        )
