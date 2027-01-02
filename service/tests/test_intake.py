"""Adding music: the same decisions as the owner's script, and files that are safe to use.

Set REDOCK_ADD_MUSIC to the path of `add_music.py` to compare with it.
"""

import functools
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
import pytest
from mutagen.apev2 import APEv2
from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3, TALB, TCON, TIT2, TPE1, TPE2
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4

from redock.engine.contract import TagChanges
from redock.intake import (
    Candidate,
    IntakeError,
    KnownSong,
    examine,
    prepare,
)
from redock.intake.matcher import Matcher, Sound
from redock.intake.names import target_for, target_problem
from redock.jobs.runner import JobCancelledError
from redock.library.audio import read_audio
from redock.matching.fingerprint import find_fpcalc, fingerprint
from redock.sample.music import make_cover

FFMPEG = shutil.which("ffmpeg")
FPCALC = find_fpcalc()
SCRIPT = os.environ.get("REDOCK_ADD_MUSIC")
TEXT_TAGS = ("title", "artist", "album", "album_artist", "genre")
RATE = 44_100
DAY = 86_400
HINDI = "तुम ही हो"

needs_tools = pytest.mark.skipif(
    FFMPEG is None or FPCALC is None, reason="FFmpeg and Chromaprint aren't installed"
)


@functools.lru_cache(maxsize=64)
def tune(seed: int, seconds: float, splice: bool = False) -> bytes:
    """Chords that differ for each seed. `splice` swaps a moment for another song."""
    random = np.random.default_rng(seed)
    note = np.arange(round(RATE * 0.4)) / RATE
    chords = []
    for _ in range(int(seconds / 0.4) + 1):
        pitches = 220 * 2 ** (random.integers(0, 36, 4) / 12)
        loudness = random.uniform(0.05, 0.2, 4)
        waves = loudness[:, None] * np.sin(2 * np.pi * pitches[:, None] * note)
        chords.append(waves.sum(axis=0) * np.exp(-2 * note))
    sound = np.concatenate(chords)[: round(seconds * RATE)]
    if splice:
        other = np.frombuffer(tune(seed + 1000, seconds), "<i2") / 32_000
        sound[RATE * 5 : RATE * 6] = other[RATE * 5 : RATE * 6]
    return bytes((sound * 32_000).astype("<i2").tobytes())


def make(
    path: Path, seed: int, *extra: str, seconds: float = 20, splice: bool = False, **tags: str
) -> Path:
    """Write a song with made-up audio. The file ending chooses the format."""
    path.parent.mkdir(parents=True, exist_ok=True)
    sound = bytes(2 * round(RATE * seconds)) if seed == 0 else tune(seed, seconds, splice)
    named = [part for name, value in tags.items() for part in ("-metadata", f"{name}={value}")]
    subprocess.run(
        [
            *(str(FFMPEG), "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1"),
            *("-i", "pipe:0", *named, *extra, str(path)),
        ],
        input=sound,
        check=True,
    )
    os.utime(path, (time.time() - DAY,) * 2)
    return path


def age(path: Path) -> None:
    os.utime(path, (time.time() - DAY,) * 2)


def known_song(library: Path, path: Path, track_id: int, *, heard: bool = True) -> KnownSong:
    assert FPCALC
    audio = read_audio(path)
    return KnownSong(
        track_id=track_id,
        path=path.relative_to(library).as_posix(),
        artist=audio.artist,
        album_artist=audio.album_artist,
        title=audio.title,
        genre=audio.genre,
        duration_ms=audio.duration_ms,
        bitrate_kbps=audio.bitrate_kbps,
        format=path.suffix[1:].lower(),
        fingerprint=fingerprint(FPCALC, path) if heard else None,
    )


def look(
    library: Path, known: list[KnownSong] | None = None, **options: Any
) -> dict[str, Candidate]:
    assert FPCALC
    options = {
        "now": time.time(),
        "progress": lambda done, total, message: None,
        "cancel": threading.Event(),
        "fpcalc": FPCALC,
    } | options
    found = examine(library / "new downloads", library, known or [], **options)
    return {song.source: song for song in found}


def snapshot(folder: Path) -> dict[str, tuple[str, int]]:
    return {
        str(path): (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
        for path in folder.rglob("*")
        if path.is_file()
    }


@pytest.fixture
def library(tmp_path: Path) -> Path:
    folder = tmp_path / "Music"
    (folder / "new downloads").mkdir(parents=True)
    return folder


@pytest.fixture
def inbox(library: Path) -> Path:
    return library / "new downloads"


# --- The same decisions as the script ---------------------------------------------


def build_varied(library: Path) -> None:
    """A library and an inbox with one of everything."""
    inbox = library / "new downloads"
    jobs: list[Callable[[], object]] = []

    def song(path: str, seed: int, *extra: str, **options: Any) -> None:
        jobs.append(lambda: make(library / path, seed, *extra, **options))

    def new(path: str, seed: int, *extra: str, **options: Any) -> None:
        song(f"new downloads/{path}", seed, *extra, **options)

    def tags(
        title: str, artist: str = "New Artist", album: str = "New Album", **more: str
    ) -> Any:
        return {"title": title, "artist": artist, "album": album, **more}

    singh = {"artist": "Arijit Singh", "album": "Aashiqui 2"}
    song("Arijit Singh/A2/1.mp3", 1, title=HINDI, genre="Bollywood", **singh)
    song("Arijit Singh/A2/2.mp3", 2, title="Two", genre="Bollywood", **singh)
    song("Arijit Singh/A2/3.m4a", 3, title="Three", genre="Pop", **singh)
    song("Short/Jingle.mp3", 4, seconds=5, **tags("Jingle!", "Brand"))
    song("Short/Hindi.mp3", 5, seconds=5, **tags("की", "Brand"))
    song("Taken/Album/Song.mp3", 6, **tags("Song", "Taken"))

    # Already there, at any quality and with any tags.
    new("again.flac", 1, **tags("Other name", "Someone"))
    new("again.m4a", 2, "-b:a", "96k", **tags("Two", "Arijit Singh"))
    new("longer.mp3", 1, seconds=26, **tags("Longer"))
    new("spliced.mp3", 2, splice=True, **tags("Spliced"))
    new("spliced and shorter.flac", 3, seconds=16, splice=True, **tags("Shorter"))
    # Too short to recognize by sound.
    new("jingle.flac", 44, seconds=5, **tags("JINGLE", "Brand"))
    new("hindi short.mp3", 45, seconds=5, **tags("का", "Brand"))
    new("jingle 2.mp3", 46, seconds=5, **tags("Jingle 2", "Brand"))
    new("jingle long.mp3", 47, seconds=8, **tags("Jingle", "Brand"))
    new("silent.mp3", 0, **tags("Silence"))
    new("silent 2.mp3", 0, seconds=30, **tags("More silence"))
    # Several copies of one new song: the best is added.
    new("copies/a 128.mp3", 10, "-b:a", "128k", **tags("Copy"))
    new("copies/b 320.mp3", 10, "-b:a", "320k", **tags("Copy"))
    new("copies/z.flac", 10, **tags("Copy"))
    new("copies/c.m4a", 10, **tags("Copy"))
    new("mp3 copies/a 128.mp3", 11, "-b:a", "128k", **tags("Copy 2"))
    new("mp3 copies/b 320.mp3", 11, "-b:a", "320k", **tags("Copy 2"))
    # An album with its own folders.
    new("Band/Record/01 One.flac", 12, **tags("One", "Band", genre="Rock"))
    new("Band/Record/02 Two.FLAC", 13, "-ar", "96000", **tags("Two", "Band", genre="Rock"))
    new("Band/Record/03 Three.mp3", 14, **tags("Three", "Band"))
    new("Band/_Extras/04 Four.m4a", 15, **tags("Four", "Band"))
    # Loose songs, and names that need cleaning.
    new("loose.flac", 16, **tags("Loose", "AC/DC", "What? Who: <me>...", TIDAL_DATA="{}"))
    new(f"{HINDI}.mp3", 17, **tags("नया", "अरिजीत सिंह", "आशिकी"))
    new("usual.mp3", 18, **tags("Usual", "ARIJIT SINGH; Tulsi Kumar", "B", genre="Jazz"))
    new("several.flac", 19, **tags("Several", " One;Two ; ;Three", "C", genre="Pop;Rock"))
    new("band.m4a", 20, **tags("Group", "X;Y", "D", album_artist="Y;X"))
    new("odd artist.mp3", 21, **tags("Odd", ";Hidden", "E"))
    # Names already in use, by the library, another new song, or in different case.
    new("Taken/Album/Song.flac", 22, **tags("Different", "Taken"))
    new("dual/same.flac", 23, **tags("Dual"))
    new("dual/same.mp3", 24, **tags("Dual 2"))
    new("Case - Test/One.mp3", 25, "-b:a", "320k", **tags("Case", "Case", "Test"))
    new("ONE.mp3", 26, "-b:a", "64k", **tags("Case 2", "CASE", "TEST"))
    # Tags that are missing or stored unusually.
    new("no title.mp3", 27, artist="A", album="B")
    new("nothing.flac", 28)
    new("blank.m4a", 29, **tags(" ", "A", " "))
    for name, seed in (("split 3.mp3", 30), ("split 4.mp3", 31), ("old.mp3", 32)):
        new(name, seed)
    new("ape.mp3", 33)
    new("split.flac", 34, **tags("Split"))
    new("split.m4a", 35, **tags("Split"))
    new("underscore.flac", 36, **tags("Underscore"))
    # Damaged.
    new("cut.flac", 37, **tags("Cut"))
    new("cut.mp3", 38, **tags("Cut 2", album="Cut"))
    new("cut.m4a", 39, **tags("Cut 3"))
    # Skipped.
    new("_Originals/old.flac", 40, **tags("Old"))
    new("x.converting.mp3", 41, **tags("Half"))
    new("busy.mp3", 42, **tags("Busy"))
    with ThreadPoolExecutor(4) as pool:
        for done in [pool.submit(job) for job in jobs]:
            done.result()

    for version in (3, 4):
        split = ID3()
        split.add(TIT2(encoding=3, text=[f"Split {version}"]))
        split.add(TPE1(encoding=3, text=["A", "B"]))
        split.add(TPE2(encoding=3, text=["C", "D"]))
        split.add(TALB(encoding=3, text=["AC/DC"]))
        split.add(TCON(encoding=3, text=["Pop", "Rock"]))
        split.save(inbox / f"split {version}.mp3", v2_version=version, v23_sep=None)
    old = inbox / "old.mp3"
    ID3(old).delete(old)
    old.write_bytes(
        old.read_bytes()
        + b"TAG"
        + b"Old".ljust(30, b"\0")
        + b"Older".ljust(30, b"\0")
        + b"Oldest".ljust(30, b"\0")
        + bytes(34)
        + b"\x11"
    )
    ape = inbox / "ape.mp3"
    ID3(ape).delete(ape)
    items = APEv2()
    items.update({"Title": "Ape", "Artist": "P;Q", "Album": "R", "Album Artist": "S"})
    items.save(ape)
    flac = FLAC(inbox / "split.flac")
    flac.update({"artist": ["A", "B"], "albumartist": ["C", "D"], "genre": ["Pop", "Rock"]})
    flac.save()
    flac = FLAC(inbox / "underscore.flac")
    flac["album_artist"] = "Underscore"
    flac.save()
    m4a: Any = MP4(inbox / "split.m4a")
    m4a["\xa9ART"] = ["A", "B"]
    m4a.save()
    for name in ("cut.flac", "cut.mp3", "cut.m4a"):
        path = inbox / name
        path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    (inbox / "web page.mp3").write_bytes(b"<html>Not found</html>" * 500)
    (inbox / "empty.flac").touch()
    (inbox / "Band/Record/cover.jpg").write_bytes(make_cover("cover", 60))
    (inbox / "Band/Record/01 One.lrc").write_text("[00:01.00]la", encoding="utf-8")
    (inbox / "Band/Record/notes.txt").write_text("notes", encoding="utf-8")
    for path in inbox.rglob("*.*"):
        age(path)
    os.utime(inbox / "busy.mp3")


def run_script(library: Path, *options: str) -> str:
    assert SCRIPT
    done = subprocess.run(
        [sys.executable, SCRIPT, "--library", str(library), "--genre", "Unknown", *options],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    return done.stdout


def read_report(text: str) -> tuple[dict[str, str], dict[str, str]]:
    """The script's report, as {target: genre} and {held file: decision}."""
    added: dict[str, str] = {}
    held: dict[str, str] = {}
    heading = ""
    lines = text.splitlines()
    for number, line in enumerate(lines):
        if found := re.fullmatch(r"([A-Z/ ]+): \d+", line):
            heading = found[1]
        elif line.startswith("  - ") and heading in ("WOULD ADD", "ADDED"):
            target, _, genre = line[4:].rpartition("  [")
            added[PurePosixPath(target.replace("\\", "/")).as_posix()] = genre[:-1]
        elif line.startswith("  - "):
            reason = lines[number + 1].strip()
            held[line[4:].replace("\\", "/")] = (
                "problem"
                if heading == "PROBLEMS"
                else "duplicate"
                if reason.startswith("same recording")
                else "similar"
            )
    return added, held


@needs_tools
@pytest.mark.skipif(not SCRIPT, reason="REDOCK_ADD_MUSIC isn't set")
def test_decisions_and_files_match_the_script(library: Path, tmp_path: Path) -> None:
    build_varied(library)
    songs = [
        path
        for path in sorted(library.rglob("*.*"))
        if path.is_file() and "new downloads" not in path.parts
    ]
    known = [known_song(library, path, i) for i, path in enumerate(songs, 1)]
    before = snapshot(library)
    found = look(library, known, default_genre="Unknown")
    assert snapshot(library) == before

    report = run_script(library, "--preview")
    added, held = read_report(report)
    assert "Skipping 1 songs" in report
    assert {
        s: c.decision for s, c in found.items() if c.decision not in ("add", "busy")
    } == held
    assert [s for s, c in found.items() if c.decision == "busy"] == ["busy.mp3"]
    adding = [song for song in found.values() if song.decision == "add"]
    # The one agreed difference: the script keeps only the first of several artists.
    several = {"split 3.mp3", "split 4.mp3"}

    def their_target(song: Candidate) -> str:
        return song.target.replace("C, D - ", "C - ") if song.source in several else song.target

    assert several <= {song.source for song in adding}
    assert sorted(map(their_target, adding)) == sorted(added)
    # The inbox really did cover everything.
    assert set(held.values()) == {"duplicate", "similar", "problem"}
    assert len(added) > 20
    assert len(held) > 15

    # Then let the script really add a copy, and compare the files.
    theirs = tmp_path / "Theirs"
    shutil.copytree(library, theirs)
    really, now_held = read_report(run_script(theirs))
    assert set(now_held) - set(held) == {"cut.flac"}  # noticed only when converting
    assert FFMPEG

    def compare(song: Candidate) -> str:
        made = tmp_path / "Made" / song.target
        source = library / "new downloads" / song.source
        if song.source in ("cut.flac", "cut.mp3"):
            with pytest.raises(IntakeError):
                prepare(source, made, song, ffmpeg=Path(FFMPEG or ""))
            return ""
        prepare(source, made, song, ffmpeg=Path(FFMPEG or ""))
        ours, other = read_audio(made), read_audio(theirs / their_target(song))
        # Redock joins several values with "; ", and the script with ";".
        if song.source in several:
            assert (ours.artist, ours.album_artist, ours.genre) == ("A, B", "C, D", "Pop, Rock")
            assert (other.artist, other.album_artist, other.genre) == ("A", "C", "Pop")
        names = ("title", "album") if song.source in several else TEXT_TAGS
        for name in names:
            one, two = (getattr(audio, name).replace("; ", ";") for audio in (ours, other))
            if one != two:
                return f"{song.source}: {name} is {one!r}, but the script has {two!r}"
        if ours.audio_hash != other.audio_hash:
            return f"{song.source}: different audio"
        return ""

    with ThreadPoolExecutor(4) as pool:
        assert [problem for problem in pool.map(compare, adding) if problem] == []
    assert (
        set(really) == set(added) - {"New Artist - New Album/cut.mp3"}
        or len(really) == len(added) - 1
    )


@needs_tools
@pytest.mark.parametrize("ending", ["flac", "mp3", "m4a"])
def test_fpcalc_hears_what_the_script_hears(tmp_path: Path, ending: str) -> None:
    """The script fingerprints with FFmpeg, and Redock with fpcalc."""
    assert FFMPEG
    assert FPCALC
    muxers = subprocess.run([FFMPEG, "-v", "error", "-muxers"], capture_output=True).stdout
    if b" chromaprint " not in muxers:
        pytest.skip("this FFmpeg can't fingerprint, and Redock doesn't need it to")
    path = make(tmp_path / f"a.{ending}", 1, seconds=40)
    raw = subprocess.run(
        [
            *(FFMPEG, "-v", "error", "-t", "120", "-i", str(path), "-map", "0:a:0"),
            *("-f", "chromaprint", "-fp_format", "raw", "-"),
        ],
        capture_output=True,
        check=True,
    ).stdout
    script, ours = np.frombuffer(raw, "<u4"), fingerprint(FPCALC, path)
    assert len(script) == len(ours)
    assert np.bitwise_count(script ^ ours).sum() / (32 * len(ours)) < 0.001


# --- Deciding ---------------------------------------------------------------------


@needs_tools
def test_new_song_says_what_will_happen(library: Path, inbox: Path) -> None:
    make(inbox / "a.flac", 1, title="T", artist="A; B", album="C", genre="Pop")
    song = look(library)["a.flac"]
    assert (song.decision, song.reason, song.convert) == ("add", "", True)
    assert song.target == "A - C/a.mp3"
    assert song.tags == TagChanges(artist="A, B", album_artist="A")
    assert (song.title, song.artist, song.album) == ("T", "A, B", "C")
    assert song.duration_ms == 20_000
    assert song.format == "flac"
    assert song.size == (inbox / "a.flac").stat().st_size


@needs_tools
@pytest.mark.parametrize("version", [3, 4])
def test_every_artist_of_an_mp3_is_kept(library: Path, inbox: Path, version: int) -> None:
    """The script keeps only the first of several separate values."""
    path = make(inbox / "a.mp3", 1, title="T", artist="x", album="C")
    tags = ID3(path)
    tags.setall("TPE1", [TPE1(encoding=3, text=["अरिजीत", "Two", "Three"])])
    tags.setall("TCON", [TCON(encoding=3, text=["Pop", "Rock"])])
    if version == 3:
        tags.update_to_v23()
    tags.save(path, v2_version=version, v23_sep=None)
    os.utime(path, (time.time() - DAY,) * 2)
    song = look(library)["a.mp3"]
    assert song.artist == "अरिजीत, Two, Three"
    assert (song.tags.artist, song.tags.album_artist) == ("अरिजीत, Two, Three", "अरिजीत")
    assert song.tags.genre is None, "both genres are already there"
    assert song.target == "अरिजीत - C/a.mp3"
    made = inbox.parent / "made.mp3"
    prepare(path, made, song, ffmpeg=Path(FFMPEG or ""))
    after = read_audio(made)
    assert (after.artist, after.genre) == ("अरिजीत, Two, Three", "Pop, Rock")


@needs_tools
def test_tidy_tags_are_left_alone(library: Path, inbox: Path) -> None:
    make(inbox / "a.mp3", 1, title="T", artist="A", album="C", album_artist="A", genre="Pop")
    assert look(library)["a.mp3"].tags == TagChanges()


@needs_tools
def test_genre_comes_from_the_artist_then_the_song_then_the_default(
    library: Path, inbox: Path
) -> None:
    artists = {"usual.mp3": "Known", "own.mp3": "New", "none.mp3": "Newer"}
    for seed, (name, artist) in enumerate(artists.items(), 1):
        genre = {} if name == "none.mp3" else {"genre": "Jazz"}
        make(inbox / name, seed, title=name, artist=artist, album="A", **genre)
    old = known_song(
        library,
        make(library / "k.mp3", 9, title="K", artist="KNOWN;X", album="A", genre="Rock"),
        1,
    )
    genres = {n: s.tags.genre for n, s in look(library, [old], default_genre="Pop").items()}
    assert genres == {"usual.mp3": "Rock", "own.mp3": None, "none.mp3": "Pop"}


@needs_tools
def test_match_names_the_song_it_matches(library: Path, inbox: Path) -> None:
    old = known_song(
        library, make(library / "Old/k.mp3", 1, title="K", artist="A", album="B"), 7
    )
    make(inbox / "same.flac", 1, title="T", artist="A", album="B")
    make(inbox / "longer.flac", 1, seconds=26, title="T", artist="A", album="B")
    found = look(library, [old])
    same, longer = found["same.flac"], found["longer.flac"]
    assert (same.decision, same.match_track_id) == ("duplicate", 7)
    assert (longer.decision, longer.match_track_id) == ("similar", 7)
    assert "Old/k.mp3" in same.reason
    assert same.target == "A - B/same.mp3"  # so "add anyway" works
    assert same.tags.album_artist == "A"


@needs_tools
def test_library_song_nobody_listened_to_still_counts(library: Path, inbox: Path) -> None:
    path = make(library / "k.mp3", 1, title="K", artist="A", album="B")
    make(inbox / "same.mp3", 1, title="T", artist="A", album="B")
    found = look(library, [known_song(library, path, 7, heard=False)])
    assert found["same.mp3"].decision == "duplicate"


@needs_tools
def test_best_new_copy_wins_and_the_other_points_to_it(library: Path, inbox: Path) -> None:
    for name, rate in (("a.mp3", "128k"), ("b.mp3", "320k")):
        make(inbox / name, 1, "-b:a", rate, title="T", artist="A", album="B")
    found = look(library)
    assert found["b.mp3"].decision == "add"
    assert (found["a.mp3"].decision, found["a.mp3"].match_track_id) == ("duplicate", None)
    assert "b.mp3" in found["a.mp3"].reason


@needs_tools
def test_missing_tags_are_named(library: Path, inbox: Path) -> None:
    make(inbox / "a.mp3", 1, artist="A")
    song = look(library)["a.mp3"]
    assert (song.decision, song.target) == ("problem", "")
    assert "title or album" in song.reason


@needs_tools
def test_damaged_files_are_problems(library: Path, inbox: Path) -> None:
    (inbox / "page.mp3").write_bytes(b"<html>" * 999)
    (inbox / "empty.m4a").touch()
    # FFmpeg plays this, but its tags can't be edited under this name.
    shutil.move(make(inbox / "x.m4a", 1, title="T", artist="A", album="B"), inbox / "x.mp3")
    for path in inbox.iterdir():
        age(path)
    found = look(library)
    assert {s.decision for s in found.values()} == {"problem"}
    assert len(found) == 3
    assert all(s.reason for s in found.values())


@needs_tools
def test_recent_files_wait_without_being_read(library: Path, inbox: Path) -> None:
    path = inbox / "a.mp3"
    path.write_bytes(b"half a download")
    now = path.stat().st_mtime
    assert look(library, now=now + 119)["a.mp3"].decision == "busy"
    assert look(library, now=now + 121)["a.mp3"].decision == "problem"


@needs_tools
def test_file_that_changes_while_being_read_waits(
    library: Path, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = make(inbox / "a.mp3", 1, title="T", artist="A", album="B")

    def grows(fpcalc: Path, audio: Path) -> Any:
        os.utime(path)
        return fingerprint(fpcalc, audio)

    monkeypatch.setattr("redock.intake.decide.fingerprint", grows)
    assert look(library)["a.mp3"].decision == "busy"


@needs_tools
def test_sidecars_go_with_album_folders_only(library: Path, inbox: Path) -> None:
    make(inbox / "Album/a.mp3", 1, title="T", artist="A", album="B")
    make(inbox / "loose.mp3", 2, title="T", artist="A", album="B")
    for name in ("Album/cover.jpg", "Album/a.lrc", "Album/a.txt", "Album/old.png", "loose.lrc"):
        (inbox / name).write_bytes(b"x")
    (library / "Album").mkdir()
    (library / "Album/old.png").write_bytes(b"already there")
    found = look(library)
    assert found["Album/a.mp3"].sidecars == ("Album/a.lrc", "Album/cover.jpg")
    assert found["loose.mp3"].sidecars == ()


@needs_tools
def test_folders_redock_ignores_are_refused(library: Path, inbox: Path) -> None:
    # The song would be added, then never listed.
    make(inbox / "new downloads/a.mp3", 1, title="T", artist="A", album="B")
    make(inbox / "b.mp3", 2, title="T", artist=".38 Special", album="B")
    make(inbox / "Album/...Baby.mp3", 3, title="T", artist="A", album="B")
    found = look(library)
    assert {song.decision for song in found.values()} == {"problem"}


def link(link: Path, target: Path) -> None:
    if sys.platform == "win32" and target.is_dir():
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
        return
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Windows doesn't allow links here")


@needs_tools
def test_linked_folders_are_not_followed(library: Path, inbox: Path, tmp_path: Path) -> None:
    make(tmp_path / "Private/a.mp3", 1, title="T", artist="A", album="B")
    link(inbox / "Album", tmp_path / "Private")
    assert look(library) == {}


@needs_tools
def test_linked_files_are_not_followed(library: Path, inbox: Path, tmp_path: Path) -> None:
    link(inbox / "a.mp3", make(tmp_path / "a.mp3", 1, title="T", artist="A", album="B"))
    assert look(library) == {}


@needs_tools
def test_song_cant_leave_through_a_linked_library_folder(
    library: Path, inbox: Path, tmp_path: Path
) -> None:
    (tmp_path / "Elsewhere").mkdir()
    link(library / "Album", tmp_path / "Elsewhere")
    make(inbox / "Album/a.mp3", 1, title="T", artist="A", album="B")
    assert look(library)["Album/a.mp3"].decision == "problem"


@needs_tools
def test_cancel_stops(library: Path, inbox: Path) -> None:
    make(inbox / "a.mp3", 1, title="T", artist="A", album="B")
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(JobCancelledError):
        look(library, cancel=cancel)


def test_nothing_is_decided_without_chromaprint(library: Path, tmp_path: Path) -> None:
    # Every duplicate would look new.
    with pytest.raises(IntakeError, match="Chromaprint"):
        look_without_tools(library / "new downloads", library, tmp_path / "missing.exe")


@pytest.mark.parametrize("inbox", [".", ".."])
def test_inbox_cant_contain_the_library(library: Path, inbox: str) -> None:
    with pytest.raises(IntakeError, match="can't be your library"):
        look_without_tools(library / inbox, library, Path(sys.executable))


def test_missing_inbox_is_explained(library: Path) -> None:
    with pytest.raises(IntakeError, match="couldn't open the folder"):
        look_without_tools(library / "nowhere", library, Path(sys.executable))


def look_without_tools(inbox: Path, library: Path, fpcalc: Path) -> list[Candidate]:
    return examine(
        inbox,
        library,
        [],
        fpcalc=fpcalc,
        now=0,
        progress=lambda done, total, message: None,
        cancel=threading.Event(),
    )


# --- Names ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("artist", "album", "folder"),
    [
        ("AC/DC", "What?", "AC_DC - What_"),
        ("..", "..", ".. -"),
        ("../../Windows", "C:\\x", ".._.._Windows - C__x"),
        ("A", "B:stream", "A - B_stream"),
        ("A", "B...", "A - B"),
        ("अरिजीत", "आशिकी", "अरिजीत - आशिकी"),
    ],
)
def test_loose_songs_get_a_clean_folder(artist: str, album: str, folder: str) -> None:
    assert target_for(PurePosixPath("a.FLAC"), artist, album) == PurePosixPath(folder, "a.mp3")


@pytest.mark.parametrize(
    "target",
    [
        "../a.mp3",
        "A/../../a.mp3",
        "/a.mp3",
        "C:/a.mp3",
        "A/a.mp3:hidden",
        "CON/a.mp3",
        "A/nul.mp3",
        "A/Com1 .x.mp3",
        "A/LPT².mp3",
        "A./a.mp3",
        "A /a.mp3",
        "A/a\nb.mp3",
        "A\\..\\..\\a.mp3",
        ".redock-trash/a.mp3",
        "A/_Originals/a.mp3",
        "A" * 256 + "/a.mp3",
        "/".join(["A" * 100] * 3) + "/a.mp3",
    ],
)
def test_unsafe_targets_are_refused(library: Path, target: str) -> None:
    assert target_problem(library.resolve(), PurePosixPath(target))


@pytest.mark.parametrize("target", ["Con Air/a.mp3", "A/Auxiliary.mp3", "A/5.1 mix.mp3"])
def test_ordinary_targets_are_fine(library: Path, target: str) -> None:
    assert not target_problem(library.resolve(), PurePosixPath(target))


# --- Matching by sound ------------------------------------------------------------


def sound(values: Any, title: str = "", duration_ms: int = 20_000) -> Sound:
    return Sound(title, "A", duration_ms, np.asarray(values, np.uint32))


def noise(seed: int, length: int = 150) -> Any:
    return np.random.default_rng(seed).integers(0, 2**32, length, dtype=np.uint32)


def test_limits_are_one_and_twelve_percent() -> None:
    def changed(bits: int) -> Any:
        """Change this many bits, leaving most values whole so they can be found."""
        values = noise(1).copy()
        for bit in range(bits):
            values[bit // 32] ^= np.uint32(1 << bit % 32)
        return values

    matcher = Matcher([sound(noise(1))], 1)
    for bits, expected in ((47, "duplicate"), (48, "similar"), (575, "similar"), (576, None)):
        found = matcher.find(sound(changed(bits)))  # out of 4,800
        assert (found and found[0]) == expected
    assert matcher.find(sound(noise(1), duration_ms=21_999)) == ("duplicate", 0)
    assert matcher.find(sound(noise(1), duration_ms=22_000)) == ("similar", 0)


def test_only_accepted_songs_are_found() -> None:
    matcher = Matcher([sound(noise(1)), sound(noise(2))], 1)
    assert matcher.find(sound(noise(2))) is None
    matcher.accept(1)
    assert matcher.find(sound(noise(2))) == ("duplicate", 1)


def test_later_start_is_found() -> None:
    matcher = Matcher([sound(noise(1))], 1)
    assert matcher.find(sound(noise(1)[40:])) == ("duplicate", 0)
    assert matcher.find(sound(np.concatenate([noise(3, 20), noise(1)]))) == ("duplicate", 0)


def test_short_songs_compare_tags() -> None:
    matcher = Matcher([sound([], "Jingle!", 5_000)], 1)
    assert matcher.find(sound([], "JINGLE", 6_999)) == ("duplicate", 0)
    assert matcher.find(sound([], "Jingle", 7_000)) is None
    assert matcher.find(sound([], "Other", 5_000)) is None


def test_no_songs_match_nothing() -> None:
    assert Matcher([], 0).find(sound(noise(1))) is None


# --- Preparing --------------------------------------------------------------------


@pytest.fixture
def flac(inbox: Path) -> Path:
    path = make(
        inbox / "a.flac",
        1,
        *("-ar", "96000"),
        title=HINDI,
        artist="A; B",
        album="C",
        genre="(4) Friends",
        date="2013-04-05",
        track="3",
        disc="1",
        composer="D",
        TIDAL_DATA="secret",
    )
    audio = FLAC(path)
    for kind, name in ((4, "back"), (3, "front")):
        picture = Picture()
        picture.type, picture.mime, picture.data = kind, "image/jpeg", make_cover(name, 60)
        picture.width = picture.height = 60
        audio.add_picture(picture)
    audio["tidal_data"] = "secret"
    audio.save()
    os.utime(path, (time.time() - DAY,) * 2)
    return path


@pytest.fixture
def untouched(inbox: Path) -> Iterator[None]:
    """Checks that the original files are exactly as they were."""
    before = snapshot(inbox)
    yield
    assert snapshot(inbox) == before


@needs_tools
def test_flac_becomes_a_320_kbps_mp3_with_everything(
    library: Path, flac: Path, untouched: None, tmp_path: Path
) -> None:
    assert FFMPEG
    target = tmp_path / "out/a.mp3"
    made = prepare(flac, target, look(library)["a.flac"], ffmpeg=Path(FFMPEG))
    audio, original = read_audio(target), read_audio(flac)
    assert (
        replace(
            original,
            audio_hash=made.audio_hash,
            artist="A, B",
            album_artist="A",
            duration_ms=audio.duration_ms,
            bitrate_kbps=320,
        )
        == audio
    )
    assert audio.title == HINDI
    assert audio.genre == "(4) Friends"  # not genre number 4
    assert audio.artwork == make_cover("front", 60)
    assert abs(audio.duration_ms - 20_000) < 500
    info: Any = MP3(target).info
    assert info.sample_rate == 48_000
    assert b"secret" not in target.read_bytes()
    assert made.sha256 == hashlib.sha256(target.read_bytes()).hexdigest()
    assert made.size == target.stat().st_size
    assert list(target.parent.iterdir()) == [target]


@needs_tools
def test_genre_that_is_only_a_number_doesnt_stop_a_song(
    library: Path, inbox: Path, tmp_path: Path
) -> None:
    assert FFMPEG
    path = make(inbox / "a.flac", 1, title="T", artist="A", album="C", genre="17")
    prepare(path, tmp_path / "a.mp3", look(library)["a.flac"], ffmpeg=Path(FFMPEG))
    assert read_audio(tmp_path / "a.mp3").title == "T"


@needs_tools
@pytest.mark.parametrize("ending", ["mp3", "m4a"])
def test_other_songs_are_copied_with_clean_tags(
    library: Path, inbox: Path, ending: str, tmp_path: Path
) -> None:
    assert FFMPEG
    path = make(inbox / f"a.{ending}", 1, title="T", artist="A;B", album="C")
    before = snapshot(inbox)
    target = tmp_path / f"b.{ending}"
    made = prepare(path, target, look(library)[path.name], ffmpeg=Path(FFMPEG))
    audio = read_audio(target)
    assert (audio.artist, audio.album_artist, audio.title) == ("A, B", "A", "T")
    assert made.audio_hash == audio.audio_hash == read_audio(path).audio_hash
    assert snapshot(inbox) == before


@needs_tools
@pytest.mark.parametrize("ending", ["flac", "mp3"])
def test_song_that_stops_early_is_refused(
    library: Path, inbox: Path, ending: str, tmp_path: Path
) -> None:
    assert FFMPEG
    path = make(inbox / f"a.{ending}", 1, title="T", artist="A", album="C")
    path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    os.utime(path, (time.time() - DAY,) * 2)
    before = snapshot(inbox)
    song = look(library)[path.name]
    assert song.decision == "add"  # like the script, which only reads the header here
    with pytest.raises(IntakeError, match="Download it again"):
        prepare(path, tmp_path / "out/a.mp3", song, ffmpeg=Path(FFMPEG))
    assert list((tmp_path / "out").iterdir()) == []
    assert snapshot(inbox) == before


@needs_tools
def test_mp3_without_a_length_is_accepted(library: Path, inbox: Path, tmp_path: Path) -> None:
    assert FFMPEG
    tags = {"title": "T", "artist": "A", "album": "C"}
    path = make(inbox / "a.mp3", 1, "-write_xing", "0", "-q:a", "4", **tags)
    prepare(path, tmp_path / "a.mp3", look(library)["a.mp3"], ffmpeg=Path(FFMPEG))


@needs_tools
def test_existing_file_is_never_replaced(
    library: Path, flac: Path, untouched: None, tmp_path: Path
) -> None:
    assert FFMPEG
    target = tmp_path / "a.mp3"
    target.write_bytes(b"mine")
    with pytest.raises(IntakeError, match="already exists"):
        prepare(flac, target, look(library)["a.flac"], ffmpeg=Path(FFMPEG))
    assert target.read_bytes() == b"mine"


@needs_tools
def test_song_changed_since_it_was_checked_is_refused(
    library: Path, flac: Path, tmp_path: Path
) -> None:
    assert FFMPEG
    song = look(library)["a.flac"]
    os.utime(flac)
    with pytest.raises(IntakeError, match="changed"):
        prepare(flac, tmp_path / "a.mp3", song, ffmpeg=Path(FFMPEG))
    flac.unlink()
    with pytest.raises(IntakeError, match="moved or deleted"):
        prepare(flac, tmp_path / "a.mp3", song, ffmpeg=Path(FFMPEG))
    assert not (tmp_path / "a.mp3").exists()


@needs_tools
def test_missing_ffmpeg_is_explained(
    library: Path, inbox: Path, flac: Path, tmp_path: Path
) -> None:
    make(inbox / "b.mp3", 2, title="T", artist="A;B", album="C")
    found = look(library)
    for name in ("a.flac", "b.mp3"):
        target = tmp_path / "out" / "x.mp3"
        with pytest.raises(IntakeError, match="FFmpeg"):
            prepare(inbox / name, target, found[name], ffmpeg=tmp_path / "no.exe")
        assert list(target.parent.iterdir()) == []
