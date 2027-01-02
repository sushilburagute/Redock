"""What every gateway must do. Runs against the fake and the real engine."""

import io
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from PIL import Image

from redock.engine.contract import (
    DeletePlaylist,
    DeviceGoneError,
    DeviceLibrary,
    EditArtwork,
    EditRating,
    EditTags,
    EngineError,
    Outcome,
    OutcomeStatus,
    Progress,
    PutPlaylist,
    RemoveTrack,
    TagChanges,
)
from tests.engine.rig import Rig


def png(color: str = "navy") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (400, 400), color).save(buffer, "PNG")
    return buffer.getvalue()


def ignore(_progress: Progress) -> None:
    pass


def apply(rig: Rig, *edits: object) -> Outcome:
    return rig.gateway.apply_edits(edits, ignore, Event())  # type: ignore[arg-type]


def reload(rig: Rig) -> DeviceLibrary:
    return rig.gateway.load(rig.device_id)


def content(library: DeviceLibrary) -> tuple[object, ...]:
    """Leave out free space, which on a simulated iPod is this PC's."""
    return library.tracks, library.playlists, library.fingerprint


def test_discover_and_load_agree(rig: Rig) -> None:
    (device,) = rig.gateway.discover()
    library = reload(rig)
    assert device.device_id == rig.device_id == library.device.device_id
    assert device.supported
    assert device.problem is None
    assert library.tracks
    assert library.fingerprint


def test_loading_twice_gives_the_same_library(rig: Rig) -> None:
    first = reload(rig)
    second = reload(rig)
    assert first.tracks == second.tracks
    assert first.playlists == second.playlists
    assert first.fingerprint == second.fingerprint


def test_loading_an_unknown_ipod_fails(rig: Rig) -> None:
    with pytest.raises(DeviceGoneError):
        rig.gateway.load("not-an-ipod")


def test_unplugged_ipod_disappears(rig: Rig) -> None:
    rig.unplug()
    assert rig.gateway.discover() == []
    with pytest.raises(DeviceGoneError):
        reload(rig)


def test_unplugging_after_load_refuses_a_write(rig: Rig) -> None:
    track = reload(rig).tracks[0]
    rig.unplug()
    with pytest.raises(DeviceGoneError):
        apply(rig, EditRating(track.track_id, 60))


def test_writing_before_loading_is_refused(rig: Rig) -> None:
    with pytest.raises(EngineError):
        apply(rig, EditRating(1, 60))
    with pytest.raises(EngineError):
        rig.gateway.preview_edits([EditRating(1, 60)])


def test_preview_lists_exactly_what_changes(rig: Rig) -> None:
    library = reload(rig)
    first, second = library.tracks[:2]
    preview = rig.gateway.preview_edits(
        [EditTags(first.track_id, TagChanges(title="New title")), RemoveTrack(second.track_id)]
    )
    assert preview.problems == ()
    assert preview.edited_track_ids == {first.track_id}
    assert preview.removed_track_ids == {second.track_id}
    assert preview.playlist_ids == {
        item.playlist_id
        for item in library.playlists
        if second.track_id in item.track_ids and not item.smart
    }
    assert reload(rig).tracks == library.tracks


def test_preview_leaves_out_edits_that_change_nothing(rig: Rig) -> None:
    track = reload(rig).tracks[0]
    preview = rig.gateway.preview_edits(
        [EditTags(track.track_id, TagChanges(title=track.title))]
    )
    assert preview.edited_track_ids == frozenset()


def test_only_the_edited_fields_change(rig: Rig) -> None:
    before = reload(rig)
    track = before.tracks[0]
    outcome = apply(
        rig,
        EditTags(track.track_id, TagChanges(title="पहला गाना", year=2001)),
        EditRating(track.track_id, 80),
    )
    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    after = reload(rig)
    assert after.fingerprint != before.fingerprint
    changed = after.tracks[0]
    assert (changed.title, changed.year, changed.rating) == ("पहला गाना", 2001, 80)
    assert (changed.artist, changed.album, changed.play_count, changed.location) == (
        track.artist,
        track.album,
        track.play_count,
        track.location,
    )
    assert [t.track_id for t in after.tracks] == [t.track_id for t in before.tracks]


def test_artwork_can_be_set_and_removed(rig: Rig) -> None:
    track = reload(rig).tracks[0]
    apply(rig, EditArtwork(track.track_id, png()))
    assert reload(rig).tracks[0].has_artwork
    apply(rig, EditArtwork(track.track_id, None))
    assert not reload(rig).tracks[0].has_artwork


def test_removing_a_song_takes_it_out_of_playlists(rig: Rig) -> None:
    before = reload(rig)
    track = before.tracks[0]
    assert apply(rig, RemoveTrack(track.track_id)).status is OutcomeStatus.SAVED
    after = reload(rig)
    assert {t.track_id for t in before.tracks} - {t.track_id for t in after.tracks} == {
        track.track_id
    }
    assert all(track.track_id not in item.track_ids for item in after.playlists)
    assert [p.name for p in after.playlists] == [p.name for p in before.playlists]


def test_playlists_can_be_created_changed_and_deleted(rig: Rig) -> None:
    before = reload(rig)
    first, second = (track.track_id for track in before.tracks[:2])
    assert (
        apply(rig, PutPlaylist(None, "Road trip", (second, first))).status
        is OutcomeStatus.SAVED
    )
    known = {item.playlist_id for item in before.playlists}
    (created,) = [p for p in reload(rig).playlists if p.playlist_id not in known]
    assert (created.name, created.track_ids, created.smart) == (
        "Road trip",
        (second, first),
        False,
    )

    apply(rig, PutPlaylist(created.playlist_id, "लंबा सफ़र", (first, second, first)))
    (changed,) = [p for p in reload(rig).playlists if p.playlist_id == created.playlist_id]
    assert (changed.name, changed.track_ids) == ("लंबा सफ़र", (first, second, first))

    apply(rig, DeletePlaylist(created.playlist_id))
    assert reload(rig).playlists == before.playlists


def test_several_writes_work_without_reloading(rig: Rig) -> None:
    track = reload(rig).tracks[0]
    for title in ("One", "Two"):
        outcome = apply(rig, EditTags(track.track_id, TagChanges(title=title)))
        assert outcome.status is OutcomeStatus.SAVED, outcome.message
    assert reload(rig).tracks[0].title == "Two"


@pytest.mark.parametrize(
    "edit",
    [
        lambda track_id: EditRating(track_id, 101),
        lambda track_id: EditTags(track_id, TagChanges(title="  ")),
        lambda track_id: EditTags(track_id, TagChanges(year=-1)),
        lambda track_id: EditArtwork(track_id, b"not an image"),
        lambda track_id: PutPlaylist(None, "", (track_id,)),
        lambda _: RemoveTrack(987654),
        lambda _: PutPlaylist(None, "Missing song", (987654,)),
        lambda _: DeletePlaylist(987654),
    ],
)
def test_edits_that_cannot_work_are_explained_and_refused(rig: Rig, edit: object) -> None:
    before = reload(rig)
    bad = edit(before.tracks[0].track_id)  # type: ignore[operator]
    assert rig.gateway.preview_edits([bad]).problems
    with pytest.raises(EngineError):
        apply(rig, bad)
    assert content(reload(rig)) == content(before)


def test_a_song_cannot_be_edited_and_removed_at_once(rig: Rig) -> None:
    track_id = reload(rig).tracks[0].track_id
    assert rig.gateway.preview_edits([EditRating(track_id, 20), RemoveTrack(track_id)]).problems


def test_a_write_is_refused_when_the_ipod_changed_since_load(rig: Rig) -> None:
    track = reload(rig).tracks[0]
    rig.change_outside()
    with pytest.raises(EngineError, match="changed"):
        apply(rig, EditRating(track.track_id, 20))


def test_stopping_early_changes_nothing(rig: Rig) -> None:
    before = reload(rig)
    cancel = Event()
    cancel.set()
    outcome = rig.gateway.apply_edits(
        [EditTags(before.tracks[0].track_id, TagChanges(title="Never"))], ignore, cancel
    )
    assert outcome.status is OutcomeStatus.UNCHANGED
    assert content(reload(rig)) == content(before)


def test_empty_batches_do_nothing(rig: Rig) -> None:
    before = reload(rig)
    assert apply(rig).status is OutcomeStatus.UNCHANGED
    assert rig.gateway.add_files([], ignore, Event()).status is OutcomeStatus.UNCHANGED
    assert content(reload(rig)) == content(before)


def test_other_ipods_load_but_cannot_be_changed(unsupported_rig: Rig) -> None:
    (device,) = unsupported_rig.gateway.discover()
    assert not device.supported
    library = reload(unsupported_rig)
    assert library.tracks
    with pytest.raises(EngineError, match="Classic 6th gen"):
        apply(unsupported_rig, EditRating(library.tracks[0].track_id, 20))
    with pytest.raises(EngineError, match="Classic 6th gen"):
        unsupported_rig.gateway.add_files([], ignore, Event())


def test_recovering_without_an_interruption_is_refused(rig: Rig) -> None:
    reload(rig)
    with pytest.raises(EngineError):
        rig.gateway.recover("no-such-journal", keep_current=False)


def test_eject_lets_go_of_the_ipod(rig: Rig) -> None:
    reload(rig)
    rig.gateway.eject()
    assert rig.gateway.discover() == []
    with pytest.raises(EngineError):
        rig.gateway.eject()


def test_closing_twice_is_harmless(rig: Rig) -> None:
    reload(rig)
    rig.gateway.close()
    rig.gateway.close()


def test_calls_from_several_threads_take_turns(rig: Rig) -> None:
    library = reload(rig)
    ids = [track.track_id for track in library.tracks[:3]]
    with ThreadPoolExecutor(6) as pool:
        writes = [pool.submit(apply, rig, EditRating(track_id, 40)) for track_id in ids]
        looks = [pool.submit(rig.gateway.discover) for _ in range(3)]
        assert all(item.result().status is OutcomeStatus.SAVED for item in writes)
        assert all(len(item.result()) == 1 for item in looks)
    assert [track.rating for track in reload(rig).tracks[:3]] == [40, 40, 40]


def test_backups_are_measured_where_the_engine_keeps_them() -> None:
    from iOpenPod.app.backups.archive import BACKUP_REPOSITORY_DIRECTORY

    from redock.engine.contract import BACKUPS_FOLDER

    assert BACKUPS_FOLDER == BACKUP_REPOSITORY_DIRECTORY
