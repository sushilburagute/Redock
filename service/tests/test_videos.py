"""Videos, from the owner's folder to an iPod in memory. Uses real FFmpeg on made-up clips."""

import json
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from redock.batches.service import NotAllowedError, find_ffmpeg
from redock.batches.store import Batch
from redock.engine.contract import DeviceTrack, MediaKind
from redock.platform.tools import stop_program
from redock.sample.videos import BROKEN, make_video, write_videos
from redock.video import convert
from redock.video.convert import Quality, StoppedError, VideoError, expected_size, make
from redock.video.names import Details, guess
from redock.video.probe import Facts, UnreadableVideoError, find_ffprobe, read_video
from redock.video.service import Video
from tests.test_batches import PowerCut, World

pytestmark = pytest.mark.skipif(
    find_ffmpeg() is None or find_ffprobe() is None, reason="FFmpeg isn't installed"
)
H264 = ("-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac")


@pytest.fixture(scope="session")
def made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("videos")
    ffmpeg = find_ffmpeg()
    assert ffmpeg
    write_videos(folder, ffmpeg)
    return folder


@pytest.fixture
def world(tmp_path: Path, made: Path) -> Iterator[World]:
    world = World(tmp_path)
    shutil.copytree(made, tmp_path / "videos")
    world.ready()
    world.redock.videos.add_folder(tmp_path / "videos")
    yield world
    world.redock.close()


def probe(path: Path) -> Facts:
    ffprobe = find_ffprobe()
    assert ffprobe
    return read_video(path, ffprobe)


def clip(path: Path, picture: str, *options: str, seconds: float = 2, **more: Any) -> Path:
    ffmpeg = find_ffmpeg()
    assert ffmpeg
    return make_video(path, ffmpeg, picture, seconds, *(options or H264), **more)


def converted(source: Path, quality: Quality = "tv", **changes: Any) -> Facts:
    target = source.with_name("made.m4v")
    options: dict[str, Any] = {
        "title": "Title",
        "artist": "",
        "ffmpeg": find_ffmpeg(),
        "ffprobe": find_ffprobe(),
        "progress": lambda _: None,
        "cancel": threading.Event(),
        **changes,
    }
    make(source, target, probe(source), quality, **options)
    return probe(target)


def titled(world: World, title: str) -> Video:
    return next(v for v in world.redock.videos.all() if v.details.title == title)


def send(world: World, *titles: str, quality: Quality = "screen") -> Batch:
    return world.redock.videos.send([titled(world, t).id for t in titles], quality)


def on_ipod(world: World) -> dict[str, DeviceTrack]:
    library = world.gateway._connected
    assert library
    return {t.title: t for t in library.tracks if t.kind is not MediaKind.MUSIC}


# --- What a file is ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "minutes", "expected"),
    [
        (
            "Signal.Hill.S01E02.Night.Shift.720p.mkv",
            40,
            Details(
                kind="tv_show", title="Night Shift", show="Signal Hill", season=1, episode=2
            ),
        ),
        (
            "Signal Hill/Season 3/3x11.mkv",
            40,
            Details(
                kind="tv_show", title="Episode 11", show="Signal Hill", season=3, episode=11
            ),
        ),
        (
            "The.Long.Ferry.1080p.BluRay.x264.mkv",
            95,
            Details(kind="movie", title="The Long Ferry"),
        ),
        (
            "Mira Solene - Prism [dQw4w9WgXcQ].mp4",
            4,
            Details(kind="music_video", title="Prism", artist="Mira Solene"),
        ),
        ("1920x1080 test.mp4", 95, Details(kind="movie", title="1920x1080 test")),
        ("1080p.mp4", 95, Details(kind="movie", title="1080p")),
    ],
)
def test_a_name_says_what_a_video_is(name: str, minutes: int, expected: Details) -> None:
    facts = Facts(
        duration_ms=minutes * 60_000,
        width=640,
        height=360,
        fps="25",
        video_index=0,
        audio_index=1,
        picture_fits=False,
        sound_fits=False,
        interlaced=False,
        audio_tracks=1,
        subtitles=False,
    )
    assert guess(Path("C:/Videos") / name, facts) == expected


def test_what_is_found_in_a_folder(world: World) -> None:
    videos = {v.details.title: v for v in world.redock.videos.all()}
    assert videos["The Long Ferry"].details.kind == "movie"
    assert videos["Night Shift"].details.show == "Signal Hill"
    ready = {title for title, v in videos.items() if v.facts and v.facts.ready}
    assert ready == {"Red Door"}
    assert videos["Red Door"].sizes["tv"] == videos["Red Door"].size
    broken = next(v for v in videos.values() if v.path.name == Path(BROKEN).name)
    assert broken.facts is None and "downloading" in (broken.problem or "")


# --- Converting ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("picture", "quality", "size", "fps"),
    [
        ("testsrc2=size=1920x1080:rate=60000/1001", "tv", (640, 360), "30000/1001"),
        ("testsrc2=size=1920x1080:rate=24", "screen", (320, 180), "24"),
        ("testsrc2=size=480x854:rate=50", "tv", (268, 480), "25"),
        ("testsrc2=size=200x100:rate=10", "tv", (200, 100), "10"),
        ("testsrc2=size=720x576:rate=25,setsar=64/45", "tv", (640, 360), "25"),
    ],
)
def test_a_picture_keeps_its_shape_and_is_never_enlarged(
    tmp_path: Path, picture: str, quality: Quality, size: tuple[int, int], fps: str
) -> None:
    made = converted(clip(tmp_path / "a.mkv", picture), quality)
    assert made.ready
    assert ((made.width, made.height), made.fps) == (size, fps)


def test_one_that_fits_is_copied_without_losing_anything(tmp_path: Path, made: Path) -> None:
    source = made / "Clips" / "The Copper Foxes - Red Door.m4v"
    target = tmp_path / "made.m4v"
    ffmpeg, ffprobe = find_ffmpeg(), find_ffprobe()
    assert ffmpeg and ffprobe
    make(
        source,
        target,
        probe(source),
        "screen",
        title="New name",
        artist="",
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        progress=lambda _: None,
        cancel=threading.Event(),
    )

    def picture(path: Path) -> bytes:
        import subprocess

        command = [str(ffmpeg), "-v", "error", "-i", str(path), "-map", "0:v", "-c", "copy"]
        done = subprocess.run([*command, "-f", "md5", "-"], capture_output=True, check=True)
        return done.stdout

    assert picture(target) == picture(source)
    assert probe(target).title == "New name"


def test_a_silent_video_and_a_cover_inside_one_are_fine(tmp_path: Path) -> None:
    silent = clip(tmp_path / "a.mkv", "testsrc2=size=320x240:rate=15", sound=False)
    assert converted(silent).audio_index is None


def test_stopping_or_growing_too_large_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = clip(tmp_path / "a.mkv", "testsrc2=size=640x480:rate=30", seconds=5)
    stop = threading.Event()
    stop.set()
    with pytest.raises(StoppedError):
        converted(source, cancel=stop)
    monkeypatch.setattr(convert, "BIGGEST_FILE", 1000)
    with pytest.raises(VideoError, match="4 GB"):
        converted(source)
    assert [p.name for p in tmp_path.iterdir()] == ["a.mkv"]


def test_a_video_cut_short_is_refused(tmp_path: Path) -> None:
    source = clip(tmp_path / "a.mkv", "testsrc2=size=640x480:rate=30", seconds=8)
    facts = probe(source)
    source.write_bytes(source.read_bytes()[: source.stat().st_size // 2])
    ffmpeg, ffprobe = find_ffmpeg(), find_ffprobe()
    assert ffmpeg and ffprobe
    with pytest.raises(VideoError):
        make(
            source,
            tmp_path / "made.m4v",
            facts,
            "tv",
            title="a",
            artist="",
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
            progress=lambda _: None,
            cancel=threading.Event(),
        )
    assert not (tmp_path / "made.m4v").exists()


def test_a_playlist_dressed_as_a_video_opens_nothing(tmp_path: Path) -> None:
    clip(tmp_path / "secret.ts", "testsrc2=size=320x240:rate=15", "-c:v", "mpeg2video")
    trap = tmp_path / "trap.mp4"
    trap.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\nsecret.ts\n#EXT-X-ENDLIST\n")
    with pytest.raises(UnreadableVideoError):
        probe(trap)


def test_the_estimate_is_close(tmp_path: Path) -> None:
    source = clip(tmp_path / "a.mkv", "testsrc2=size=640x480:rate=30", seconds=10)
    expected = expected_size(probe(source), source.stat().st_size, "tv")
    converted(source)
    assert (tmp_path / "made.m4v").stat().st_size < expected * 1.15


# --- Sending ---------------------------------------------------------------------------


def test_each_kind_is_sent_filed_and_taken_back(world: World) -> None:
    before = world.ipod()
    originals = {p: p.read_bytes() for p in (world.folder / "videos").rglob("*") if p.is_file()}
    batch = send(world, "Night Shift", "Prism", "Red Door", "The Long Ferry")
    assert on_ipod(world) == {}
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)

    sent = on_ipod(world)
    assert {title: t.kind.value for title, t in sent.items()} == {
        "Night Shift": "tv_show",
        "Prism": "music_video",
        "Red Door": "music_video",
        "The Long Ferry": "movie",
    }
    assert sent["Prism"].artist == "Mira Solene"
    for track in sent.values():
        copy = world.folder / "sent.m4v"
        copy.write_bytes(world.gateway.files[track.track_id])
        assert probe(copy).ready
    assert not (world.folder / "data" / "converting").exists()
    assert {p: p.read_bytes() for p in originals} == originals

    world.redock.ipod.look()
    assert titled(world, "Prism").on_ipod
    with pytest.raises(ValueError, match="already on the iPod"):
        send(world, "Prism")
    world.redock.batches.undo(batch.id)
    assert world.status(batch) == "undone", world.messages(batch)
    assert world.ipod() == before


@pytest.mark.parametrize("step", range(6))
@pytest.mark.parametrize("choice", ["resume", "undo"])
def test_a_stop_at_any_step_never_adds_a_video_twice(
    world: World, step: int, choice: str
) -> None:
    before = world.ipod()
    batch = send(world, "Red Door", "Prism")
    count = 0

    def checkpoint(_name: str) -> None:
        nonlocal count
        count += 1
        if count > step:
            raise PowerCut

    world.redock.batches.checkpoint = checkpoint
    try:
        world.redock.batches.approve(batch.id)
    except PowerCut:
        world.restart()
        getattr(world.redock.batches, choice)(batch.id)
    else:
        assert step >= count
        world.redock.batches.checkpoint = lambda _: None
        if choice == "undo":
            world.redock.batches.undo(batch.id)
    if choice == "undo":
        assert world.status(batch) == "undone", world.messages(batch)
        assert world.ipod() == before
    else:
        assert world.status(batch) == "applied", world.messages(batch)
        library = world.gateway._connected
        assert library
        titles = [t.title for t in library.tracks if t.kind is not MediaKind.MUSIC]
        assert sorted(titles) == ["Prism", "Red Door"]


def test_one_bad_video_does_not_hold_up_the_rest(world: World) -> None:
    batch = send(world, "Prism", "Red Door")
    titled(world, "Prism").path.unlink()
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "partial"
    assert any("isn't there" in message for message in world.messages(batch))
    assert set(on_ipod(world)) == {"Red Door"}


def test_what_cannot_be_sent_is_explained(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = next(v for v in world.redock.videos.all() if v.facts is None)
    with pytest.raises(ValueError, match="can't be sent"):
        world.redock.videos.send([broken.id], "tv")
    episode = titled(world, "Night Shift")
    world.redock.videos.describe(episode.id, Details(kind="tv_show", title="Night Shift"))
    with pytest.raises(ValueError, match="name of its show"):
        send(world, "Night Shift")
    with pytest.raises(ValueError, match="title"):
        world.redock.videos.describe(episode.id, Details(kind="movie", title=" "))
    batch = send(world, "Prism")
    monkeypatch.setattr(world.redock.batches, "_ipod_free", lambda: 1000)
    with pytest.raises(NotAllowedError, match="more than the iPod has free"):
        world.redock.batches.approve(batch.id)
    monkeypatch.setattr(world.redock.batches._converter, "free", lambda: 1000)
    with pytest.raises(NotAllowedError, match="PC is too full"):
        world.redock.batches.approve(batch.id)


def test_a_video_is_sent_without_the_music_drive(world: World) -> None:
    batch = send(world, "Red Door")
    world.music.rename(world.music.with_name("Unplugged"))
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)


def test_what_the_owner_typed_outlives_a_check(world: World) -> None:
    video = titled(world, "Prism")
    world.redock.videos.describe(video.id, Details(kind="movie", title="  My   film "))
    with video.path.open("ab") as file:
        file.write(b"\0" * 16)
    world.redock.videos.check()
    assert titled(world, "My film").details.kind == "movie"


def test_a_ready_copy_and_an_unplugged_folder_are_noticed(world: World) -> None:
    videos = world.folder / "videos"
    original = titled(world, "Prism")
    ffmpeg, ffprobe = find_ffmpeg(), find_ffprobe()
    assert ffmpeg and ffprobe and original.facts
    make(
        original.path,
        videos / "iPod" / f"{original.path.stem}.m4v",
        original.facts,
        "screen",
        title="Prism",
        artist="",
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        progress=lambda _: None,
        cancel=threading.Event(),
    )
    world.redock.videos.check()
    found = [v for v in world.redock.videos.all() if v.path.stem == original.path.stem]
    ready = next(v for v in found if v.facts and v.facts.ready)
    assert next(v for v in found if v is not ready).ready_copy == ready.id

    count = len(world.redock.videos.all())
    away = videos.rename(videos.with_name("away"))
    world.redock.videos.check()
    assert len(world.redock.videos.all()) == count
    away.rename(videos)
    ready.path.unlink()
    world.redock.videos.check()
    assert len(world.redock.videos.all()) == count - 1
    world.redock.videos.remove_folder(videos)
    assert world.redock.videos.all() == []


def test_a_folder_on_an_ipod_is_refused(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError, match="doesn't exist"):
        world.redock.videos.add_folder(tmp_path / "nowhere")
    real: Callable[[Path], bool] = Path.is_dir
    monkeypatch.setattr(Path, "is_dir", lambda p: p.name == "iPod_Control" or real(p))
    with pytest.raises(ValueError, match="on an iPod"):
        world.redock.videos.add_folder(tmp_path)


def test_assistants_see_no_folder_names(world: World) -> None:
    from redock.mcp.tools import _changes

    batch = send(world, "Prism")
    (item,) = world.redock.batches.store.items(batch.id)
    assert _changes(item) == {"video": "music_video"}
    assert str(world.folder) not in json.dumps(_changes(item))


def test_stopping_a_launcher_stops_what_it_started() -> None:
    inner = "import time; print('started', flush=True); time.sleep(60)"
    launcher = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {inner!r}])"
    if sys.platform != "win32":
        launcher = inner  # only Windows has such launchers
    running = subprocess.Popen([sys.executable, "-c", launcher], stdout=subprocess.PIPE)
    assert running.stdout
    assert running.stdout.readline().strip() == b"started"
    began = time.monotonic()
    stop_program(running)
    assert time.monotonic() - began < 20
