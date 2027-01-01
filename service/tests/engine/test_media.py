"""Real audio and video files, made by FFmpeg, on a simulated iPod."""

import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from functools import cache
from pathlib import Path
from threading import Event

import pytest
from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1
from mutagen.mp4 import MP4, MP4Cover
from storage.media_processing import find_media_tool

from redock.engine.contract import (
    DeviceLibrary,
    EditTags,
    EngineError,
    MediaKind,
    NewFile,
    Outcome,
    OutcomeStatus,
    RemoveTrack,
    TagChanges,
    VideoDetails,
)
from tests.engine.test_editing import picture, songs
from tests.engine.virtual_ipod import VirtualIPod

pytestmark = pytest.mark.skipif(
    find_media_tool("ffmpeg") is None or find_media_tool("ffprobe") is None,
    reason="FFmpeg isn't installed",
)
TONE = ("-f", "lavfi", "-i", "sine=frequency=440:duration=2")
VIDEO = ("-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=15")
H264 = ("-c:v", "libx264", "-profile:v", "baseline", "-pix_fmt", "yuv420p", "-c:a", "aac")


@cache
def _made(name: str, arguments: tuple[str, ...], folder: Path) -> Path:
    path = folder / name
    subprocess.run(
        [str(find_media_tool("ffmpeg")), "-v", "error", "-y", *arguments, str(path)],
        check=True,
        timeout=60,
    )
    return path


@pytest.fixture(scope="session")
def originals(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("media")


@pytest.fixture
def mp3(originals: Path, tmp_path: Path) -> Path:
    made = _made("a.mp3", (*TONE, "-c:a", "libmp3lame", "-b:a", "128k"), originals)
    path = Path(shutil.copy(made, tmp_path / "Ek Gaana.mp3"))
    tags = ID3()
    tags.add(TIT2(text="एक गाना"))
    tags.add(TPE1(text="Anaya Sen"))
    tags.add(TALB(text="New Songs"))
    tags.add(APIC(mime="image/jpeg", type=3, data=picture("red")))
    tags.save(path)
    return path


@pytest.fixture
def m4a(originals: Path, tmp_path: Path) -> Path:
    path = Path(
        shutil.copy(_made("a.m4a", (*TONE, "-c:a", "aac"), originals), tmp_path / "Tone.m4a")
    )
    tags = MP4(path)
    tags["\xa9nam"] = ["Tone"]
    tags["covr"] = [MP4Cover(picture("blue"), MP4Cover.FORMAT_JPEG)]
    tags.save()
    return path


@pytest.fixture
def video(originals: Path, tmp_path: Path) -> Path:
    made = _made("a.m4v", (*VIDEO, *TONE, *H264, "-shortest"), originals)
    return Path(shutil.copy(made, tmp_path / "Pilot.m4v"))


def load(ipod: VirtualIPod) -> DeviceLibrary:
    (found,) = ipod.gateway.discover()
    return ipod.gateway.load(found.device_id)


def add(ipod: VirtualIPod, files: Sequence[NewFile]) -> Outcome:
    return ipod.gateway.add_files(files, lambda _: None, Event())


def test_songs_and_a_video_are_added_read_edited_and_removed(
    ipod: VirtualIPod, mp3: Path, m4a: Path, video: Path
) -> None:
    (mp3.parent / "cover.jpg").write_bytes(picture("green"))
    (mp3.parent / "Not approved.mp3").write_bytes(mp3.read_bytes())
    sources = {path: path.read_bytes() for path in (mp3, m4a, video)}
    before = load(ipod)
    raw_before = songs(ipod.library().snapshot)
    media_before = ipod.media()

    outcome = add(
        ipod,
        [
            NewFile(key="mp3", path=mp3),
            NewFile(key="m4a", path=m4a),
            NewFile(
                key="video",
                path=video,
                video=VideoDetails(
                    kind=MediaKind.TV_SHOW, show="Signal Hill", season=1, episode=2
                ),
            ),
        ],
    )

    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    assert outcome.message == ""
    ipod.assert_signed()
    after = load(ipod)
    assert after.tracks[: len(before.tracks)] == before.tracks
    assert after.playlists == before.playlists
    raw = songs(ipod.library().snapshot)
    assert all(
        replace(raw[key], ipod=None) == replace(track, ipod=None)
        for key, track in raw_before.items()
    )
    assert outcome.added.keys() == {"mp3", "m4a", "video"}
    added = {t.track_id: t for t in after.tracks[len(before.tracks) :]}
    assert set(added) == set(outcome.added.values())
    song = added[outcome.added["mp3"]]
    assert (song.title, song.artist, song.album) == ("एक गाना", "Anaya Sen", "New Songs")
    assert song.kind is MediaKind.MUSIC
    assert song.has_artwork
    assert 1800 < song.duration_ms < 2300
    assert added[outcome.added["m4a"]].title == "Tone"
    episode = raw[outcome.added["video"]]
    assert added[outcome.added["video"]].kind is MediaKind.TV_SHOW
    assert (episode.show, episode.season_number, episode.episode_number) == (
        "Signal Hill",
        1,
        2,
    )
    for path, content in sources.items():
        assert path.read_bytes() == content
    assert (ipod.root / song.location).read_bytes() == sources[mp3]
    assert (ipod.root / added[outcome.added["m4a"]].location).read_bytes() == sources[m4a]

    edits = [
        EditTags(track_id, TagChanges(title=f"Edited {key}"))
        for key, track_id in outcome.added.items()
    ]
    assert ipod.gateway.apply_edits(edits, lambda _: None, Event()).status is (
        OutcomeStatus.SAVED
    )
    ipod.assert_signed()
    titles = {track.title for track in load(ipod).tracks}
    assert {"Edited mp3", "Edited m4a", "Edited video"} <= titles

    removals = [RemoveTrack(track_id) for track_id in outcome.added.values()]
    removed = ipod.gateway.apply_edits(removals, lambda _: None, Event())
    assert removed.status is OutcomeStatus.SAVED, removed.message
    ipod.assert_signed()
    assert load(ipod).tracks == before.tracks
    assert ipod.media() == media_before


def test_waiting_plays_survive_adding_a_song(ipod: VirtualIPod, mp3: Path) -> None:
    ipod.write_play_counts([(2, 60)] * 12)
    before = load(ipod)
    outcome = add(ipod, [NewFile(key="a", path=mp3)])
    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    ipod.assert_signed()
    for was, now in zip(before.tracks, load(ipod).tracks[:12], strict=True):
        assert (now.play_count, now.rating, now.pending_plays) == (
            was.play_count,
            was.rating,
            0,
        )


def test_one_bad_file_stops_the_whole_addition(
    ipod: VirtualIPod, mp3: Path, tmp_path: Path
) -> None:
    load(ipod)
    before = ipod.files()
    bad = tmp_path / "Broken.mp3"
    bad.write_bytes(b"this is not music" * 200)
    outcome = add(ipod, [NewFile(key="good", path=mp3), NewFile(key="bad", path=bad)])
    assert outcome.status is OutcomeStatus.UNCHANGED
    assert "Broken.mp3" in outcome.message
    assert "Ek Gaana" not in outcome.message
    assert ipod.files() == before


def test_files_that_cannot_be_added_are_refused(
    ipod: VirtualIPod, mp3: Path, tmp_path: Path
) -> None:
    load(ipod)
    before = ipod.files()
    text = tmp_path / "notes.txt"
    text.write_text("not music")
    for files in (
        [NewFile(key="a", path=tmp_path / "missing.mp3")],
        [NewFile(key="a", path=text)],
        [NewFile(key="a", path=mp3), NewFile(key="b", path=mp3)],
        [NewFile(key="a", path=mp3, video=VideoDetails(kind=MediaKind.MOVIE))],
    ):
        with pytest.raises(EngineError):
            add(ipod, files)
    assert ipod.files() == before


def test_the_same_file_is_not_added_twice(ipod: VirtualIPod, mp3: Path) -> None:
    load(ipod)
    assert add(ipod, [NewFile(key="a", path=mp3)]).status is OutcomeStatus.SAVED
    with pytest.raises(EngineError, match="already on the iPod"):
        add(ipod, [NewFile(key="a", path=mp3)])
    assert len(load(ipod).tracks) == 13


def test_stopping_an_addition_leaves_the_ipod_alone(ipod: VirtualIPod, mp3: Path) -> None:
    load(ipod)
    before = ipod.files()
    cancel = Event()
    outcome = ipod.gateway.add_files(
        [NewFile(key="a", path=mp3)], lambda _: cancel.set(), cancel
    )
    assert outcome.status is OutcomeStatus.UNCHANGED, outcome.message
    assert ipod.files() == before


def test_missing_ffmpeg_is_explained(ipod: VirtualIPod, mp3: Path) -> None:
    ipod.gateway._find_tool = lambda _name: None
    load(ipod)
    outcome = add(ipod, [NewFile(key="a", path=mp3)])
    assert outcome.status is OutcomeStatus.UNCHANGED
    assert "FFmpeg" in outcome.message
