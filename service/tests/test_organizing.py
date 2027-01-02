"""Duplicates and playlists as batches, including a stop at every step."""

import os
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from redock.batches.store import Batch
from redock.engine.contract import DevicePlaylist
from redock.playlists.reading import same_path
from redock.playlists.service import Followed
from redock.playlists.store import Playlist
from redock.sample.music import write_mp3
from redock.spotify.matching import SpotifySong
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


# --- Following a Spotify playlist, and exporting ----------------------------------------

URI = "spotify:playlist:37i9dQZF1DX0000000"


def spotify(title: str, seconds: int, artist: str = "Artist") -> SpotifySong:
    return SpotifySong(
        uri=f"spotify:track:{title.replace(' ', '')}",
        title=title,
        artist=artist,
        duration_ms=seconds * 1000,
    )


SONGS = [
    spotify("Both one", 185),
    spotify("Nowhere", 100),
    spotify("Both two", 240),  # the length is wrong, so it needs a look
    spotify("Library only", 195),
]


def follow(world: World, songs: list[SpotifySong], *, complete: bool = True) -> Followed:
    made = world.redock.playlists.follow_spotify("claude", URI, "Gym", songs, complete=complete)
    if made.batch:
        world.redock.batches.approve(made.batch.id)
        assert world.status(made.batch) == "applied", world.messages(made.batch)
    return made


def test_a_spotify_playlist_is_made_from_songs_the_owner_has(world: World) -> None:
    made = follow(world, SONGS)
    assert (made.matched, made.check, made.missing) == (2, 1, 1)
    assert dict(world.ipod()[1])["Gym"] == ["Both one", "Library only"]
    gym = named(world, "Gym")
    assert [u["title"] for u in gym.unmatched] == ["Nowhere", "Both two"]
    again = follow(world, SONGS)
    assert again.batch is None


def test_an_answer_is_remembered_and_used(world: World) -> None:
    follow(world, SONGS)
    gym = named(world, "Gym")
    two = number(world, "Both two")
    batch = world.redock.playlists.answer(gym.id, SONGS[2].uri, two)
    assert batch
    world.redock.batches.approve(batch.id)
    assert playlists(world)["Gym"] == ["Both one", "Library only", "Both two"]
    assert [u["title"] for u in named(world, "Gym").unmatched] == ["Nowhere"]
    follow(world, SONGS)
    assert playlists(world)["Gym"] == ["Both one", "Both two", "Library only"]
    assert world.redock.playlists.answer(gym.id, SONGS[1].uri, None) is None


def test_updating_keeps_songs_added_by_hand(world: World) -> None:
    follow(world, SONGS)
    gym, propose = named(world, "Gym"), world.redock.batches.propose
    mine = propose.entries([world.songs()["Library edit"]])
    batch = propose.playlist("x", "you", gym.id, "Gym", [*gym.songs, *mine])
    world.redock.batches.approve(batch.id)
    follow(world, [SONGS[3]])
    assert playlists(world)["Gym"] == ["Library only", "Library edit"]


def test_a_playlist_claude_could_not_fully_read_loses_nothing(world: World) -> None:
    follow(world, SONGS)
    follow(world, [SONGS[3]], complete=False)
    assert sorted(playlists(world)["Gym"]) == ["Both one", "Library only"]


def test_export_uses_relative_paths_and_replaces_only_its_own_file(
    world: World, tmp_path: Path
) -> None:
    folder = world.music / "Playlists"
    folder.mkdir()
    (folder / "Mix.m3u8").write_text("#EXTM3U\nsomeone else's\n")
    mix = named(world, "Mix")
    for _ in range(2):
        written = world.redock.playlists.export(mix.id, folder)
        assert written.name == "Mix (2).m3u8"
    lines = written.read_text(encoding="utf-8").splitlines()
    assert lines[3:5] == ["#EXTINF:185,Artist - Both one", os.path.join("..", "Both one.mp3")]
    assert (folder / lines[4]).resolve() == (world.music / "Both one.mp3").resolve()
    assert (folder / "Mix.m3u8").read_text() == "#EXTM3U\nsomeone else's\n"
    with pytest.raises(ValueError, match="doesn't exist"):
        world.redock.playlists.export(mix.id, tmp_path / "nowhere")


def test_songs_kept_apart_stop_being_listed(world: World) -> None:
    write_mp3(world.music / "copy.mp3", audio="Both one", title="Both one", artist="Artist")
    world.redock.scan()
    (group,) = world.redock.duplicates()
    world.redock.keep_apart(list(group.song_ids))
    assert world.redock.duplicates() == []


# --- Playlist files from other programs -------------------------------------------------


def found(world: World, filename: str, text: str) -> tuple[str, list[tuple[str, bool]]]:
    titles = {int(i[1:]): title for title, i in world.songs().items() if i[0] == "m"}
    name, songs = world.redock.playlists.find(filename, text)
    return name, [(titles.get(s.track_id or 0, ""), s.sure) for s in songs]


def test_an_exported_playlist_comes_back_the_same(world: World, tmp_path: Path) -> None:
    written = world.redock.playlists.export(named(world, "Mix").id, tmp_path)
    name, songs = found(world, written.name, written.read_text(encoding="utf-8"))
    assert name == "Mix"
    mine = [s.title for s in named(world, "Mix").songs if s.track_id]
    assert songs == [(title, True) for title in mine]


def test_a_playlist_file_finds_songs_by_path_or_by_name(world: World) -> None:
    text = "E:\\Old drive\\Both two.mp3\r\n#EXTINF:185,Artist - Both one\r\nx.mp3\r\n"
    # The first path doesn't prove which song it is, but its name does.
    assert found(world, "My list.m3u", text)[0] == "My list"
    assert found(world, "My list.m3u", text)[1][1] == ("Both one", True)
    csv = "\ufeffTrack Name,Artist Name(s),Duration (ms)\nBoth one,Artist,185000\nNope,Who,1\n"
    assert found(world, "Gym.csv", csv) == ("Gym", [("Both one", True), ("", False)])
    itunes = "Name\tArtist\tTime\nBoth two\tArtist\t\nLibrary only\tArtist\t900\n"
    assert found(world, "a.txt", itunes)[1] == [("Both two", True), ("Library only", False)]
    pls = "[playlist]\nFile1=x.mp3\nTitle1=Artist - Both one\nLength1=185\n"
    assert found(world, "a.pls", pls)[1] == [("Both one", True)]


@pytest.mark.parametrize(
    ("filename", "text", "why"),
    [
        ("a.exe", "x", "Choose an"),
        ("a.m3u", "#EXTM3U\n", "no songs"),
        ("a.csv", "a,b\n1,2", "column"),
    ],
)
def test_other_files_are_explained(world: World, filename: str, text: str, why: str) -> None:
    with pytest.raises(ValueError, match=why):
        world.redock.playlists.find(filename, text)


def test_the_same_file_name_in_two_folders_needs_the_folder() -> None:
    library = {1: "A/One/01 Intro.mp3", 2: "A/Two/01 Intro.mp3", 3: "B/Solo.mp3"}
    wanted = ["D:\\Music\\A\\Two\\01 intro.MP3", "01 Intro.mp3", "Solo.mp3", "Z/Solo.mp3", ""]
    assert same_path(wanted, library) == [2, None, 3, None, None]


def test_new_plays_are_kept_at_each_read(world: World) -> None:
    connected = world.gateway._connected
    assert connected
    played = replace(connected.tracks[0], play_count=connected.tracks[0].play_count + 4)
    world.gateway.change_outside(replace(connected, tracks=(played, *connected.tracks[1:])))
    world.redock.ipod.look()
    world.redock.ipod.look()
    rows = world.redock.db.read().execute("SELECT title, plays FROM listening").fetchall()
    assert [tuple(row) for row in rows] == [(played.title, 4)]


def test_playlists_read_before_the_library_find_their_songs_later(world: World) -> None:
    before = named(world, "Mix").songs
    with world.redock.db.write() as db:
        db.execute("UPDATE playlist_song SET track_id = NULL")
    world.redock.ipod.relink()
    assert named(world, "Mix").songs == before
