"""Editing songs that iTunes put on the iPod, which has no sync history."""

import io
from collections.abc import Callable
from dataclasses import replace
from threading import Event

import pytest
from iPodDB.library import LibrarySnapshot, Track
from PIL import Image

from redock.engine.contract import (
    DeviceEdit,
    DeviceLibrary,
    EditArtwork,
    EditRating,
    EditTags,
    EngineError,
    Outcome,
    OutcomeStatus,
    Progress,
    RemoveTrack,
    TagChanges,
)
from redock.engine.edits import plan_edits
from redock.engine.iopenpod import changes
from redock.engine.iopenpod.guard import UnapprovedWriteError
from tests.engine.virtual_ipod import PLAY_COUNTS, VirtualIPod


def load(ipod: VirtualIPod) -> DeviceLibrary:
    (found,) = ipod.gateway.discover()
    return ipod.gateway.load(found.device_id)


def apply(ipod: VirtualIPod, *edits: DeviceEdit) -> Outcome:
    return ipod.gateway.apply_edits(edits, lambda _: None, Event())


def songs(snapshot: LibrarySnapshot) -> dict[int, Track]:
    return {track.track_id: track for track in snapshot.tracks}


def picture(color: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (600, 600), color).save(buffer, "JPEG")
    return buffer.getvalue()


def center(image: bytes | None) -> tuple[int, ...]:
    assert image is not None
    with Image.open(io.BytesIO(image)) as opened:
        pixel = opened.getpixel((opened.width // 2, opened.height // 2))
    assert isinstance(pixel, tuple)
    return pixel


def test_one_title_and_cover_change_and_nothing_else(ipod: VirtualIPod) -> None:
    assert not list(ipod.root.glob("**/*iOpenPod*"))
    before = songs(ipod.library().snapshot)
    media = ipod.media()
    library = load(ipod)
    edited, *others = library.tracks
    covers = {t.track_id: ipod.gateway.artwork(t.track_id) for t in others}

    outcome = apply(
        ipod,
        EditTags(edited.track_id, TagChanges(title="बदला हुआ शीर्षक")),
        EditArtwork(edited.track_id, picture("yellow")),
    )

    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    ipod.assert_signed()
    after = songs(ipod.library().snapshot)
    assert after.keys() == before.keys()
    for track_id, track in before.items():
        if track_id != edited.track_id:
            assert after[track_id] == track
    old, new = before[edited.track_id], after[edited.track_id]
    assert new.title == "बदला हुआ शीर्षक"
    assert replace(new, title=old.title, artwork_id=old.artwork_id, ipod=old.ipod) == old
    assert (new.play_count, new.rating) == (old.play_count, old.rating)
    assert ipod.media() == media

    reread = load(ipod)
    assert reread.tracks[1:] == tuple(others)
    assert reread.playlists == library.playlists
    red, green, blue = center(ipod.gateway.artwork(edited.track_id))
    assert (red > 200, green > 200, blue < 80) == (True, True, True)
    assert {t.track_id: ipod.gateway.artwork(t.track_id) for t in others} == covers


def test_removing_one_song_deletes_its_file_and_nothing_else(ipod: VirtualIPod) -> None:
    before = songs(ipod.library().snapshot)
    media = ipod.media()
    removed = load(ipod).tracks[2]

    outcome = apply(ipod, RemoveTrack(removed.track_id))

    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    ipod.assert_signed()
    after = songs(ipod.library().snapshot)
    del before[removed.track_id]
    assert after == before
    assert media.keys() - ipod.media().keys() == {removed.location}
    del media[removed.location]
    assert ipod.media() == media


def test_waiting_plays_survive_an_edit(ipod: VirtualIPod) -> None:
    ipod.write_play_counts([(3, 80), (0, None)] + [(1, None)] * 10)
    library = load(ipod)
    assert library.tracks[0].pending_plays == 3

    outcome = apply(ipod, EditTags(library.tracks[1].track_id, TagChanges(title="Edited")))

    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    ipod.assert_signed()
    assert not (ipod.root / PLAY_COUNTS).exists()
    after = load(ipod)
    assert after.tracks[1].title == "Edited"
    for was, now in zip(library.tracks, after.tracks, strict=True):
        assert (now.play_count, now.rating) == (was.play_count, was.rating)
        assert now.pending_plays == 0


def test_removing_a_song_keeps_plays_with_the_right_songs(ipod: VirtualIPod) -> None:
    """`Play Counts` lists songs by position, so a removal could shift them."""
    ipod.write_play_counts([(number, None) for number in range(12)])
    library = load(ipod)
    assert apply(ipod, RemoveTrack(library.tracks[0].track_id)).status is OutcomeStatus.SAVED
    plays = {track.track_id: track.play_count for track in load(ipod).tracks}
    assert plays == {t.track_id: t.play_count for t in library.tracks[1:]}


def test_an_album_shares_one_cover(ipod: VirtualIPod) -> None:
    cover = picture("white")
    tracks = load(ipod).tracks[:4]
    outcome = apply(ipod, *(EditArtwork(track.track_id, cover) for track in tracks))
    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    ipod.assert_signed()
    load(ipod)
    for track in tracks:
        assert min(center(ipod.gateway.artwork(track.track_id))) > 230


def test_an_old_sort_name_does_not_outlive_its_artist(ipod: VirtualIPod) -> None:
    track = load(ipod).tracks[0]
    assert songs(ipod.library().snapshot)[track.track_id].metadata.sort_artist
    apply(ipod, EditTags(track.track_id, TagChanges(artist="Somebody Else")))
    saved = songs(ipod.library().snapshot)[track.track_id]
    assert (saved.artist, saved.metadata.sort_artist) == ("Somebody Else", "")


def test_the_real_result_matches_the_plan(ipod: VirtualIPod) -> None:
    """The fake applies edits with the same plan, so this ties the two together."""
    library = load(ipod)
    first, second, third = library.tracks[:3]
    edits: list[DeviceEdit] = [
        EditTags(first.track_id, TagChanges(album="Other", compilation=True, disc_number=2)),
        EditRating(second.track_id, 40),
        RemoveTrack(third.track_id),
    ]
    want = plan_edits(library, edits).result
    assert apply(ipod, *edits).status is OutcomeStatus.SAVED
    have = load(ipod)
    assert have.tracks == want.tracks
    assert [p for p in have.playlists if not p.smart] == [
        p for p in want.playlists if not p.smart
    ]


@pytest.mark.parametrize(
    "tamper",
    [
        lambda s: replace(s, tracks=s.tracks[:-1]),
        lambda s: replace(s, tracks=(*s.tracks[:-1], replace(s.tracks[-1], title="Oops"))),
        lambda s: replace(
            s,
            tracks=(
                *s.tracks[:-1],
                replace(s.tracks[-1], metadata=replace(s.tracks[-1].metadata, comment="!")),
            ),
        ),
        lambda s: replace(
            s,
            playlists=tuple(
                replace(p, entries=p.entries[:1]) if p.name == "Road trip" else p
                for p in s.playlists
            ),
        ),
    ],
    ids=["extra removal", "extra edit", "hidden field", "playlist"],
)
def test_a_change_nobody_asked_for_is_refused(
    ipod: VirtualIPod,
    monkeypatch: pytest.MonkeyPatch,
    tamper: Callable[[LibrarySnapshot], LibrarySnapshot],
) -> None:
    track = load(ipod).tracks[0]
    before = ipod.files()
    build = changes.build_request

    def tampered(*args: object) -> object:
        request = build(*args)  # type: ignore[arg-type]
        return replace(request, snapshot=tamper(request.snapshot), delete_omissions=True)

    monkeypatch.setattr(changes, "build_request", tampered)
    with pytest.raises(UnapprovedWriteError, match="approved"):
        apply(ipod, EditRating(track.track_id, 20))
    assert ipod.files() == before


def test_new_plays_since_loading_stop_a_write(ipod: VirtualIPod) -> None:
    track = load(ipod).tracks[0]
    ipod.write_play_counts([(1, None)] * 12)
    before = ipod.files()
    with pytest.raises(EngineError, match="changed"):
        apply(ipod, EditRating(track.track_id, 20))
    assert ipod.files() == before


@pytest.mark.parametrize("label", ["Building the new library", "Writing to the iPod"])
def test_stopping_before_the_save_leaves_the_ipod_alone(ipod: VirtualIPod, label: str) -> None:
    track = load(ipod).tracks[0]
    before = ipod.files()
    cancel = Event()

    def stop(progress: Progress) -> None:
        if progress.label == label:
            cancel.set()

    outcome = ipod.gateway.apply_edits(
        [EditTags(track.track_id, TagChanges(title="Never"))], stop, cancel
    )
    assert cancel.is_set()
    assert outcome.status is OutcomeStatus.UNCHANGED, outcome.message
    assert ipod.files() == before


def test_a_broken_progress_display_does_not_stop_a_write(ipod: VirtualIPod) -> None:
    track = load(ipod).tracks[0]

    def broken(_progress: Progress) -> None:
        raise RuntimeError("display failed")

    outcome = ipod.gateway.apply_edits([EditRating(track.track_id, 20)], broken, Event())
    assert outcome.status is OutcomeStatus.SAVED


def test_writes_leave_no_recovery_files_behind(ipod: VirtualIPod) -> None:
    track = load(ipod).tracks[0]
    apply(ipod, EditRating(track.track_id, 20))
    assert not list(ipod.root.glob(".iopenpod-recovery/*/*"))
    assert not [p for p in (ipod.data_dir / "recovery").rglob("*") if p.is_file()]
