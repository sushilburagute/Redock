"""Batches through the real engine, on a simulated iPod with a signed database.

These follow the plan's real iPod checklist, so the same steps can be trusted there.
"""

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from iOpenPod.app.services.media_tools import find_media_tool

from redock.batches.store import Batch
from redock.config import Config
from redock.core import Redock
from redock.engine.contract import EditPlays, EditRating, PutPlaylist
from redock.jobs.runner import Job, JobContext
from redock.library.audio import read_audio
from redock.sample.music import make_cover, write_mp3
from tests.engine.virtual_ipod import VirtualIPod
from tests.helpers import FakeDrives

pytestmark = pytest.mark.skipif(
    find_media_tool("ffmpeg") is None or find_media_tool("ffprobe") is None,
    reason="FFmpeg is needed to add songs",
)


class PowerCut(BaseException):
    pass


class World:
    def __init__(self, ipod: VirtualIPod, folder: Path, song: Path) -> None:
        self.ipod, self.folder = ipod, folder
        self.music = folder / "ssd" / "Music"
        (found,) = ipod.gateway.discover()
        self.device_id = found.device_id
        for track in ipod.gateway.load(self.device_id).tracks[:3]:
            write_mp3(
                self.music / f"{track.track_id}.mp3",
                audio=str(track.track_id),
                duration_ms=track.duration_ms,
                title=track.title,
                artist=track.artist,
                album=track.album,
                album_artist=track.album_artist,
                genre=track.genre,
                year=track.year,
                track_number=track.track_number,
                disc_number=track.disc_number,
                compilation=track.compilation,
                composer=track.composer,
                cover=make_cover("original"),
            )
        self.test_song = self.music / "Test song.mp3"
        self.test_song.write_bytes(song.read_bytes())
        self.start()
        self.redock.choose_library(self.music)
        assert self.redock.ipod.look(), self.redock.ipod.problem

    def start(self) -> None:
        self.redock = Redock(
            Config(data_dir=self.folder / "redock"),
            self.ipod.gateway,
            drives=FakeDrives(ssd=self.folder / "ssd"),
        )

        def now(
            kind: str, work: Callable[[JobContext], str], *, always_new: bool = False
        ) -> Job:
            work(JobContext(lambda *_: None, threading.Event()))
            return Job(1, kind, "done")

        self.redock.jobs.start = now  # type: ignore[method-assign]
        self.redock.batches._device._conflicting_apps = list

    def id(self, title: str) -> str:
        return next(s.id for s in self.redock.songs.all() if s.title == title)

    def songs(self) -> list[tuple[Any, ...]]:
        """Everything the owner sees on the iPod, song by song."""
        return sorted(
            (
                t.title,
                t.artist,
                t.album,
                t.album_artist,
                t.composer,
                t.genre,
                t.year,
                t.track_number,
                t.play_count,
                t.rating,
                t.has_artwork,
            )
            for t in self.ipod.gateway.load(self.device_id).tracks
        )

    def playlists(self) -> list[tuple[str, list[str]]]:
        library = self.ipod.gateway.load(self.device_id)
        names = {t.track_id: t.title for t in library.tracks}
        return [(p.name, [names[i] for i in p.track_ids]) for p in library.playlists]

    def files(self) -> dict[str, bytes]:
        return {
            p.relative_to(self.music).as_posix(): p.read_bytes()
            for p in self.music.rglob("*")
            if p.is_file() and ".redock-trash" not in p.parts
        }

    def check(self, batch: Batch, status: str) -> None:
        now = self.redock.batches.store.get(batch.id)
        assert now
        notes = [i.message for i in self.redock.batches.store.items(batch.id) if i.message]
        assert now.status == status, (now.message, notes)
        self.ipod.assert_signed()


@pytest.fixture
def world(ipod: VirtualIPod, tmp_path: Path, test_song: Path) -> World:
    return World(ipod, tmp_path, test_song)


@pytest.fixture(scope="session")
def test_song(tmp_path_factory: pytest.TempPathFactory) -> Path:
    import subprocess

    path = tmp_path_factory.mktemp("song") / "song.mp3"
    subprocess.run(
        [
            *(str(find_media_tool("ffmpeg")), "-v", "error", "-f", "lavfi", "-i"),
            *("sine=440:duration=3", "-b:a", "128k", "-metadata", "title=Test song"),
            *("-metadata", "artist=Redock", "-metadata", "album=Testing", str(path)),
        ],
        check=True,
    )
    return path


def test_the_checklist_add_edit_undo_remove(world: World) -> None:
    batches = world.redock.batches
    songs, files, playlists = world.songs(), world.files(), world.playlists()

    added = batches.propose.sync("Add", "you")
    batches.approve(added.id)
    world.check(added, "applied")
    assert next(s for s in world.songs() if s not in songs)[0] == "Test song"
    assert world.redock.songs.compare().only_in_library == []

    cover = batches.images.add(make_cover("new"))
    edit = batches.propose.edit_songs(
        "Edit", "you", {world.id("Test song"): {"title": "Renamed", "genre": "Test"}}, cover
    )
    batches.approve(edit.id)
    world.check(edit, "applied")
    changed = next(s for s in world.songs() if s[1] == "Redock")
    assert (changed[0], changed[5], changed[10]) == ("Renamed", "Test", True)
    assert read_audio(world.test_song).title == "Renamed"

    batches.undo(edit.id)
    world.check(edit, "undone")
    assert world.files() == files
    assert next(s for s in world.songs() if s[1] == "Redock")[:1] == ("Test song",)

    batches.undo(added.id)
    world.check(added, "undone")
    assert (world.songs(), world.playlists(), world.files()) == (songs, playlists, files)
    # And it can be added again afterwards.
    again = batches.propose.sync("Add again", "you")
    batches.approve(again.id)
    world.check(again, "applied")


def test_songs_itunes_put_there_are_edited_and_put_back(world: World) -> None:
    batches = world.redock.batches
    songs, files = world.songs(), world.files()
    titles = [read_audio(p).title for p in sorted(world.music.glob("*.mp3"))][:3]
    linked = [t for t in titles if t != "Test song"]
    batch = batches.propose.edit_songs(
        "Edit",
        "claude",
        {world.id(t): {"album_artist": "Someone", "year": 1999} for t in linked},
        batches.images.add(make_cover("new")),
    )
    batches.approve(batch.id)
    world.check(batch, "applied")
    assert sum(s[3] == "Someone" and s[6] == 1999 for s in world.songs()) == len(linked)
    untouched = [s for s in songs if s[0] not in linked]
    assert [s for s in world.songs() if s[0] not in linked] == untouched
    batches.undo(batch.id)
    world.check(batch, "undone")
    assert (world.songs(), world.files()) == (songs, files)


def test_removing_the_only_copy_saves_it_and_undo_brings_it_back(world: World) -> None:
    batches, gateway = world.redock.batches, world.ipod.gateway
    added = batches.propose.sync("Add", "you")
    batches.approve(added.id)
    library = gateway.load(world.device_id)
    track = next(t for t in library.tracks if t.title == "Test song")
    mix = next(p for p in library.playlists if not p.smart)
    order = (*mix.track_ids[:1], track.track_id, *mix.track_ids[1:])
    gateway.apply_edits(
        [
            EditPlays(track.track_id, 7),
            EditRating(track.track_id, 80),
            PutPlaylist(mix.playlist_id, mix.name, order),
        ],
        lambda _: None,
        threading.Event(),
    )
    original = world.test_song.read_bytes()
    world.test_song.unlink()
    world.redock.scan()
    assert world.redock.ipod.look()
    songs, playlists = world.songs(), world.playlists()

    batch = batches.propose.sync("Remove", "you")
    removal = next(i for i in batches.store.items(batch.id) if i.title == "Test song")
    assert not removal.selected
    batches.select(batch.id, None, False)
    batches.select(batch.id, [removal.id], True)
    batches.approve(batch.id)
    world.check(batch, "applied")
    assert "Test song" not in {s[0] for s in world.songs()}
    copied = list(world.music.rglob("Test song.mp3"))
    assert [read_audio(p).audio_hash for p in copied] == [_hash(original, world.folder)]

    batches.undo(batch.id)
    world.check(batch, "undone")
    assert world.playlists() == playlists
    assert world.songs() == songs


def _hash(data: bytes, folder: Path) -> str:
    path = folder / "original.mp3"
    path.write_bytes(data)
    return read_audio(path).audio_hash


STEPS = 18


@pytest.mark.parametrize("step", range(STEPS))
@pytest.mark.parametrize("choice", ["continue", "undo"])
def test_a_power_cut_at_every_step(world: World, step: int, choice: str) -> None:
    songs, files = world.songs(), world.files()
    propose = world.redock.batches.propose
    title = next(s.title for s in world.redock.songs.all() if s.in_library and s.on_ipod)
    batch = propose.sync("Both", "you")
    edit = propose.edit_songs("x", "you", {world.id(title): {"genre": "Cut"}})
    with world.redock.db.write() as db:
        db.execute("DELETE FROM batch_item WHERE kind = 'ipod_remove'")
        db.execute("UPDATE batch_item SET batch_id = ? WHERE batch_id = ?", (batch.id, edit.id))
    count = 0

    def checkpoint(_name: str) -> None:
        nonlocal count
        count += 1
        if count > step:
            raise PowerCut

    world.redock.batches.checkpoint = checkpoint
    try:
        world.redock.batches.approve(batch.id)
        cut = False
    except PowerCut:
        cut = True
        world.redock.close()
        world.start()
        assert world.redock.ipod.look()
    world.redock.batches.checkpoint = lambda _name: None
    assert cut or step > 8
    if choice == "continue":
        if cut:
            world.redock.batches.resume(batch.id)
        world.check(batch, "applied")
        assert sum(s[5] == "Cut" for s in world.songs()) == 1
        assert sum(s[0] == "Test song" for s in world.songs()) == 1
    world.redock.batches.undo(batch.id)
    world.check(batch, "undone")
    assert (world.songs(), world.files()) == (songs, files)


def test_duplicates_and_playlists_on_the_real_engine(world: World) -> None:
    """Remove a song, keep another in its place, and make, change and delete playlists."""
    batches, gateway = world.redock.batches, world.ipod.gateway
    batches.approve(batches.propose.sync("Add", "you").id)
    linked = [s for s in world.redock.songs.all() if s.in_library and s.on_ipod]
    test_song = next(s for s in linked if s.title == "Test song")
    kept, other = [s for s in linked if s.title != "Test song"][:2]
    propose = batches.propose
    made = propose.playlist(
        "Make",
        "you",
        None,
        "रात Mix",
        propose.entries([test_song.id, other.id, test_song.id, kept.id]),
    )
    batches.approve(made.id)
    world.check(made, "applied")
    assert dict(world.playlists())["रात Mix"] == [
        "Test song",
        other.title,
        "Test song",
        kept.title,
    ]
    assert world.redock.ipod.look()
    names = [p.name for p in batches.playlists.all()]
    assert sorted(names) == ["Road trip", "रात Mix"], "the iPod's smart playlist stays there"
    songs, playlists, files = world.songs(), world.playlists(), world.files()

    numbers = int(kept.id[1:]), int(test_song.id[1:])
    removal = propose.remove_duplicates("Remove", "you", [(numbers[0], [numbers[1]])])
    road_trip = next(p for p in batches.playlists.all() if p.name == "Road trip")
    gone = propose.delete_playlist("x", "you", road_trip.id)
    with world.redock.db.write() as db:
        db.execute(
            "UPDATE batch_item SET batch_id = ? WHERE batch_id = ?", (removal.id, gone.id)
        )
    batches.approve(removal.id)
    world.check(removal, "applied")
    assert "Test song" not in {s[0] for s in world.songs()}
    now = dict(world.playlists())
    assert now["रात Mix"] == [kept.title, other.title, kept.title, kept.title]
    assert "Road trip" not in now and "Five stars" in now

    batches.undo(removal.id)
    world.check(removal, "undone")
    assert world.songs() == songs
    assert sorted(world.playlists()) == sorted(playlists)
    assert world.files() == files
    assert world.redock.ipod.look()
    assert len(batches.playlists.all()) == 2
    assert gateway.discover()[0].problem is None


@pytest.mark.parametrize("cut", [None, "ipod_recorded", "ipod_saved"])
def test_videos_are_filed_kept_as_made_and_taken_back(
    world: World, cut: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The engine must accept Redock's copy as it is, and not convert it a second time."""
    from redock.batches import convert
    from redock.sample.videos import make_video

    ffmpeg = find_media_tool("ffmpeg")
    assert ffmpeg
    folder = world.folder / "videos"
    for name in ("Signal Hill S01E02 Night Shift.mkv", "Mira Solene - Night Glass.mkv"):
        picture = "testsrc2=size=854x480:rate=30000/1001"
        make_video(
            *(folder / name, Path(str(ffmpeg)), picture, 2),
            *("-c:v", "libx264", "-preset", "ultrafast", "-c:a", "ac3"),
        )
    made: dict[str, bytes] = {}
    real = convert.make

    def keep(source: Path, target: Path, *rest: Any, **options: Any) -> None:
        real(source, target, *rest, **options)
        made[options["title"]] = target.read_bytes()

    monkeypatch.setattr(convert, "make", keep)
    before = world.songs()
    world.redock.videos.add_folder(folder)
    ids = [video.id for video in world.redock.videos.all()]
    batch = world.redock.videos.send(ids, "screen")

    def checkpoint(name: str) -> None:
        if name == cut:
            raise PowerCut

    world.redock.batches.checkpoint = checkpoint
    if cut:
        with pytest.raises(PowerCut):
            world.redock.batches.approve(batch.id)
        world.redock.db.close()
        world.start()
        world.redock.batches.resume(batch.id)
    else:
        world.redock.batches.approve(batch.id)
    world.check(batch, "applied")
    tracks = world.ipod.gateway.load(world.device_id).tracks
    sent = {t.title: t for t in tracks if t.title in made}
    assert {title: t.kind.value for title, t in sent.items()} == {
        "Night Shift": "tv_show",
        "Night Glass": "music_video",
    }
    assert len([t for t in tracks if t.title in made]) == 2, "none is there twice"
    for title, track in sent.items():
        assert (world.ipod.root / track.location).read_bytes() == made[title]
    world.redock.batches.undo(batch.id)
    world.check(batch, "undone")
    assert world.songs() == before
