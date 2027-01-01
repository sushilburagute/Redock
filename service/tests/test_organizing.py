"""Duplicates and playlists as batches, including a stop at every step."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from redock.batches.store import Batch
from redock.engine.contract import DevicePlaylist
from redock.playlists.store import Playlist
from tests.test_batches import World, cut_power

MIX, OLD = 2**62, 2**62 + 1


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    connected = world.gateway._connected
    assert connected
    old = DevicePlaylist(playlist_id=OLD, name="Old", track_ids=(101, 106))
    world.gateway.change_outside(replace(connected, playlists=(*connected.playlists, old)))
    world.ready()
    yield world
    world.redock.close()


def number(world: World, title: str) -> int:
    return int(world.songs()[title][1:])


def playlists(world: World) -> dict[str, list[str]]:
    return {p.name: [s.title for s in p.songs] for p in world.redock.batches.playlists.all()}


def named(world: World, name: str) -> Playlist:
    return next(p for p in world.redock.batches.playlists.all() if p.name == name)


def state(world: World) -> Any:
    return world.files(), world.ipod(), playlists(world)


def organize(world: World) -> Batch:
    """Remove "Both two", keeping "Both one", and change three playlists."""
    propose, ids = world.redock.batches.propose, world.songs()
    with world.redock.db.write() as db:
        # Give the song that goes the higher rating, so the other one inherits it.
        db.execute("UPDATE device_track SET rating = 100 WHERE track_id = 102")
    first = propose.remove_duplicates(
        "All", "you", [(number(world, "Both one"), [number(world, "Both two")])]
    )
    new = propose.playlist(
        "x", "you", None, "New", propose.entries([ids["Library only"], ids["Both one"]])
    )
    gone = propose.delete_playlist("x", "you", named(world, "Old").id)
    with world.redock.db.write() as db:
        for other in (new, gone):
            db.execute(
                "UPDATE batch_item SET batch_id = ? WHERE batch_id = ?", (first.id, other.id)
            )
    return first


def check_organized(world: World) -> None:
    assert "Both two.mp3" not in world.files()
    assert playlists(world) == {
        "Mix": ["iPod only", "Both one", "iPod only", "Both one"],
        "New": ["Library only", "Both one"],
    }
    songs, on_ipod = world.ipod()
    assert [s[0] for s in songs] == ["Both one", "Library only", "iPod only", "iPod only two"]
    assert songs[0][4] == 100
    assert sorted(on_ipod) == sorted(
        (name, titles) for name, titles in playlists(world).items()
    )


def test_playlists_on_the_ipod_are_taken_in(world: World) -> None:
    assert playlists(world) == {
        "Mix": ["iPod only", "Both one", "iPod only", "Both two"],
        "Old": ["Both one", "iPod only two"],
    }
    world.redock.ipod.look()
    assert len(playlists(world)) == 2


def test_organize_then_undo(world: World) -> None:
    before = state(world)
    batch = organize(world)
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)
    check_organized(world)
    world.redock.ipod.look()
    check_organized(world)
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert state(world) == before
    world.redock.ipod.look()
    assert state(world) == before


@pytest.mark.parametrize("step", range(40))
@pytest.mark.parametrize("choice", ["continue", "undo"])
def test_stopping_while_organizing(world: World, step: int, choice: str) -> None:
    before = state(world)
    batch = organize(world)
    if cut_power(world, step, lambda: world.redock.batches.approve(batch.id)):
        assert world.status(batch) == "needs_recovery"
        assert world.redock.ipod.look()
        if choice == "continue":
            world.redock.batches.resume(batch.id)
    if choice == "continue":
        assert world.status(batch) == "applied", world.messages(batch)
        check_organized(world)
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    world.redock.ipod.look()
    assert state(world) == before


@pytest.mark.parametrize("step", range(40))
def test_stopping_while_undoing(world: World, step: int) -> None:
    before = state(world)
    batch = organize(world)
    world.redock.batches.approve(batch.id)
    if cut_power(world, step, lambda: world.redock.batches.undo(batch.id)):
        assert world.redock.ipod.look()
        world.redock.batches.resume(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    world.redock.ipod.look()
    assert state(world) == before


def test_without_the_ipod_everything_waits_and_then_catches_up(world: World) -> None:
    connected = world.gateway._connected
    assert connected
    world.gateway.disconnect()
    batch = organize(world)
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "waiting_for_ipod"
    world.gateway.connect(connected)
    world.redock.ipod.look()
    assert "Old" not in playlists(world)  # the iPod still has it, but it is on its way out
    world.redock.batches.resume_waiting()
    assert world.status(batch) == "applied", world.messages(batch)
    check_organized(world)


def test_waiting_changes_are_sent_in_order(world: World) -> None:
    connected = world.gateway._connected
    assert connected
    world.gateway.disconnect()
    propose, ids = world.redock.batches.propose, world.songs()
    mine = named(world, "Mix")
    for songs in (["Both one"], ["Both two", "Both one"]):
        batch = propose.playlist(
            "x", "you", mine.id, "Mix", propose.entries([ids[s] for s in songs])
        )
        world.redock.batches.approve(batch.id)
    world.gateway.connect(connected)
    world.redock.batches.resume_waiting()
    assert dict(world.ipod()[1])["Mix"] == ["Both two", "Both one"]


def test_a_playlist_changed_on_both_sides_is_not_overwritten(world: World) -> None:
    propose, ids = world.redock.batches.propose, world.songs()
    mine = named(world, "Mix")
    batch = propose.playlist("x", "you", mine.id, "Mix", propose.entries([ids["Both one"]]))
    connected = world.gateway._connected
    assert connected
    theirs = replace(connected.playlists[0], track_ids=(102, 102))
    world.gateway.change_outside(replace(connected, playlists=(theirs, connected.playlists[1])))
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert "changed on the iPod too" in world.messages(batch)[1]
    assert dict(world.ipod()[1])["Mix"] == ["Both two", "Both two"]


def test_a_playlist_changed_only_on_the_ipod_is_brought_up_to_date(world: World) -> None:
    connected = world.gateway._connected
    assert connected
    theirs = replace(connected.playlists[0], track_ids=(102, 101))
    world.gateway.change_outside(replace(connected, playlists=(theirs, connected.playlists[1])))
    world.redock.ipod.look()
    assert playlists(world)["Mix"] == ["Both two", "Both one"]


def test_repeats_and_order_survive_a_sync(world: World) -> None:
    propose, ids = world.redock.batches.propose, world.songs()
    order = ["Both two", "Both one", "Both two", "Both two", "Library only"]
    batch = propose.playlist("x", "you", None, "रात", propose.entries([ids[s] for s in order]))
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied"
    assert dict(world.ipod()[1])["रात"] == order
    assert playlists(world)["रात"] == order


def test_the_trash_keeps_the_file_until_the_owner_empties_it(world: World) -> None:
    original = (world.music / "Both two.mp3").read_bytes()
    batch = organize(world)
    world.redock.batches.approve(batch.id)
    trash = world.music / ".redock-trash"
    (kept,) = trash.rglob("*.mp3")
    assert kept.read_bytes() == original
    kept.unlink()
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undo_partial"
    assert "no longer in Redock's trash" in " ".join(world.messages(batch))


@pytest.mark.parametrize(
    ("kept", "removed", "message"),
    [
        (1, [1], "both kept and removed"),
        (1, [2, 2], "both kept and removed"),
        (1, [999], "gone"),
    ],
)
def test_nonsense_groups_are_refused(
    world: World, kept: int, removed: list[int], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        world.redock.batches.propose.remove_duplicates("x", "you", [(kept, removed)])
