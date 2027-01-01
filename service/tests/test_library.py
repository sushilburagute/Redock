import shutil
from pathlib import Path
from typing import Any

import pytest
from mutagen.apev2 import APEv2
from mutagen.id3 import ID3, TIT2

from redock.db.database import Database, NewerDatabaseError
from redock.jobs.runner import JobCancelledError, JobFailedError
from redock.library import scan as scan_module
from redock.library.audio import UnreadableAudioError, read_audio
from redock.library.scan import Library
from redock.sample.music import make_cover, write_mp3
from tests.helpers import FakeDrives, quiet_job


@pytest.fixture
def db(tmp_path: Path) -> Database:
    return Database(tmp_path / "redock.db")


@pytest.fixture
def music(tmp_path: Path) -> Path:
    folder = tmp_path / "drive" / "Music"
    for n in range(1, 4):
        write_mp3(
            folder / "Artist" / f"{n}.mp3",
            audio=f"song {n}",
            title=f"गीत {n}",
            artist="Artist",
            duration_ms=180_000 + n * 1000,
            bitrate_kbps=256,
            cover=make_cover("x"),
        )
    return folder


@pytest.fixture
def drives(music: Path) -> FakeDrives:
    return FakeDrives(ssd=music.parent)


@pytest.fixture
def library(db: Database, drives: FakeDrives, music: Path) -> Library:
    library = Library(db, drives)
    library.choose(music)
    return library


def tracks(db: Database) -> dict[str, dict[str, Any]]:
    return {r["path"]: dict(r) for r in db.read().execute("SELECT * FROM track")}


def test_reads_tags_length_and_cover(library: Library, db: Database) -> None:
    library.scan(quiet_job())
    song = tracks(db)["Artist/2.mp3"]
    assert (song["title"], song["artist"]) == ("गीत 2", "Artist")
    assert abs(song["duration_ms"] - 182_000) < 50
    assert song["bitrate_kbps"] == 256
    assert song["artwork_hash"]


def test_an_unchanged_scan_opens_no_songs(
    library: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    library.scan(quiet_job())

    def refuse(path: Path) -> None:
        raise AssertionError(f"opened {path}")

    monkeypatch.setattr(scan_module, "read_audio", refuse)
    assert library.scan(quiet_job()) == "Found 3 songs. 0 were new or changed."


def test_scanning_never_changes_the_music(library: Library, music: Path) -> None:
    def state() -> dict[Path, tuple[bytes, int]]:
        return {
            p: (p.read_bytes(), p.stat().st_mtime_ns) for p in music.rglob("*") if p.is_file()
        }

    before = state()
    library.scan(quiet_job())
    library.scan(quiet_job())
    assert state() == before


def test_audio_hash_ignores_every_kind_of_tag(music: Path) -> None:
    path = music / "Artist" / "1.mp3"
    original = read_audio(path).audio_hash
    tags = ID3(path)
    tags.add(TIT2(encoding=3, text=["Another name"]))
    tags.save(path, v1=2)
    assert read_audio(path).audio_hash == original
    ape = APEv2()
    ape["Title"] = "Yet another"
    ape.save(path)
    assert read_audio(path).audio_hash == original
    assert read_audio(music / "Artist" / "2.mp3").audio_hash != original


def test_a_moved_and_retagged_song_stays_the_same_song(
    library: Library, db: Database, music: Path
) -> None:
    library.scan(quiet_job())
    before = tracks(db)["Artist/1.mp3"]["id"]
    moved = music / "Elsewhere" / "one.mp3"
    moved.parent.mkdir()
    (music / "Artist" / "1.mp3").rename(moved)
    tags = ID3(moved)
    tags.add(TIT2(encoding=3, text=["New"]))
    tags.save(moved)
    library.scan(quiet_job())
    after = tracks(db)
    assert len(after) == 3
    assert after["Elsewhere/one.mp3"]["id"] == before
    assert after["Elsewhere/one.mp3"]["title"] == "New"


def test_a_copy_is_a_second_song(library: Library, db: Database, music: Path) -> None:
    library.scan(quiet_job())
    shutil.copy(music / "Artist" / "1.mp3", music / "copy.mp3")
    library.scan(quiet_job())
    assert len(tracks(db)) == 4


def test_a_deleted_file_is_marked_and_can_return(
    library: Library, db: Database, music: Path, tmp_path: Path
) -> None:
    library.scan(quiet_job())
    shutil.move(music / "Artist" / "3.mp3", tmp_path / "3.mp3")
    library.scan(quiet_job())
    assert tracks(db)["Artist/3.mp3"]["missing_since"]
    shutil.move(tmp_path / "3.mp3", music / "Artist" / "3.mp3")
    library.scan(quiet_job())
    assert tracks(db)["Artist/3.mp3"]["missing_since"] is None


def test_an_unplugged_drive_loses_nothing(
    library: Library, db: Database, drives: FakeDrives
) -> None:
    library.scan(quiet_job())
    drives.volumes.clear()
    root = library.root()
    assert root and not root.online
    with pytest.raises(JobFailedError, match="isn't connected"):
        library.scan(quiet_job())
    assert all(t["missing_since"] is None for t in tracks(db).values())


def test_unplugging_during_a_scan_loses_nothing(
    library: Library, db: Database, drives: FakeDrives, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unplugged(path: Path) -> None:
        drives.volumes.clear()
        raise OSError("device not ready")

    monkeypatch.setattr(scan_module, "read_audio", unplugged)
    with pytest.raises(JobFailedError, match="unplugged"):
        library.scan(quiet_job())
    assert tracks(db) == {}


def test_the_library_follows_its_drive_to_a_new_letter(
    library: Library, db: Database, drives: FakeDrives, music: Path, tmp_path: Path
) -> None:
    # Two folders stand in for two drive letters, so the path below each is the same.
    library.scan(quiet_job())
    new = tmp_path / "other"
    shutil.move(music.parent, new)
    drives.volumes = {new: "ssd"}
    relative = music.relative_to(music.anchor)
    (new / relative.parent).mkdir(parents=True)
    shutil.move(new / "Music", new / relative)
    root = library.root()
    assert root and root.online and root.path == new / relative
    library.scan(quiet_job())
    assert len(tracks(db)) == 3
    assert all(t["missing_since"] is None for t in tracks(db).values())


def test_skips_the_inbox_trash_and_hidden_files(
    library: Library, db: Database, music: Path
) -> None:
    for folder in ("New Downloads", ".redock-trash", "_Duplicates", ".hidden"):
        write_mp3(music / folder / "x.mp3", audio=folder)
    write_mp3(music / "._resource.mp3", audio="mac")
    (music / "cover.jpg").write_bytes(b"jpg")
    library.scan(quiet_job())
    assert len(tracks(db)) == 3


def test_damaged_and_unsupported_files_are_listed(
    library: Library, db: Database, music: Path
) -> None:
    (music / "bad.mp3").write_bytes(b"nope" * 100)
    (music / "bad.m4a").write_bytes(b"\0\0\0\x18ftypM4A nope")
    (music / "old.wav").write_bytes(b"RIFF")
    library.scan(quiet_job())
    found = tracks(db)
    assert "damaged" in found["bad.mp3"]["problem"]
    assert "damaged" in found["bad.m4a"]["problem"]
    assert "WAV" in found["old.wav"]["problem"] and not found["old.wav"]["supported"]


def test_choosing_an_ipod_as_the_library_is_refused(library: Library, music: Path) -> None:
    (music / "iPod_Control").mkdir()
    with pytest.raises(ValueError, match="on an iPod"):
        library.choose(music)


def test_cancelling_a_scan(library: Library) -> None:
    job = quiet_job()
    job.cancel.set()
    with pytest.raises(JobCancelledError):
        library.scan(job)


def test_an_empty_file_is_damaged_not_a_crash(tmp_path: Path) -> None:
    for name in ("a.mp3", "a.m4a", "a.flac"):
        (tmp_path / name).touch()
        with pytest.raises(UnreadableAudioError):
            read_audio(tmp_path / name)


def test_a_newer_database_is_left_alone(tmp_path: Path) -> None:
    db = Database(tmp_path / "x.db")
    db.read().execute("PRAGMA user_version = 999")
    db.close()
    with pytest.raises(NewerDatabaseError):
        Database(tmp_path / "x.db")


def test_a_failed_change_saves_nothing(db: Database) -> None:
    with pytest.raises(RuntimeError), db.write() as connection:
        connection.execute("INSERT INTO setting VALUES ('a', 'b')")
        raise RuntimeError
    assert db.setting("a") is None
