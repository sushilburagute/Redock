"""What Redock takes up on the computer, and clearing only what it can make again."""

import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from redock.config import APP_ID, Config
from redock.storage import CACHES
from tests.test_app import Rig

PROTECTED = ("undo", "images", "converting", "ipod-databases", "logs", "engine", "kept")


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    rig = Rig(tmp_path, None, songs=12)
    with rig.client:
        rig.send("PUT", "/library", {"path": str(rig.music)})
        rig.settle()
        yield rig


def put(path: Path, size: int, *, age: float = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    os.utime(path, (time.time() - age,) * 2)
    return path


def sizes(storage: Any, part: str = "places") -> dict[str, int]:
    return {place["kind"]: place["size_bytes"] for place in storage[part]}


def test_every_file_is_counted_once(rig: Rig) -> None:
    data = rig.redock.config.data_dir
    for number, name in enumerate((*CACHES, *PROTECTED), start=1):
        put(data / name / "deeper" / "file", 1000 * number)
    put(data / "redock-before-update.db", 5000)
    shown = rig.get("/storage")
    found = sizes(shown)
    assert [found[name] for name in CACHES] == [1000, 2000, 3000]
    assert (found["undo"], found["proposed_covers"]) == (4000, 5000)
    assert found["other"] == 9000 + 10_000
    assert found["database"] > 5000
    assert shown["cache_bytes"] == 6000
    everything = sum(p.stat().st_size for p in data.rglob("*") if p.is_file())
    assert shown["total_bytes"] == sum(found.values()) == everything
    assert shown["folder"] == str(data) and shown["free_bytes"] > 0


def test_clearing_the_cache_takes_only_the_cache(rig: Rig) -> None:
    data = rig.redock.config.data_dir
    song = next(s for s in rig.get("/tracks")["songs"] if s["has_artwork"])
    cover = f"/api/v1/media/{song['id'][1:]}/cover/small?{rig.get('/media-key')['query']}"
    assert rig.client.get(cover).status_code == 200
    made = rig.get("/storage")["cache_bytes"]
    assert made > 0
    kept = [put(data / name / "file", 10) for name in PROTECTED]
    being_written = put(data / "covers" / "new.webp.tmp", 7)
    put(data / "covers" / "forgotten.webp.tmp", 100, age=3600)
    songs = rig.get("/tracks")
    music = {p: p.read_bytes() for p in rig.music.rglob("*") if p.is_file()}

    cleared = rig.send("DELETE", "/storage/cache").json()
    assert cleared == {"freed_bytes": made + 100, "left": 0}
    assert rig.get("/storage")["cache_bytes"] == 7
    assert being_written.exists() and all(path.exists() for path in kept)
    assert rig.get("/tracks") == songs
    assert {p: p.read_bytes() for p in rig.music.rglob("*") if p.is_file()} == music
    assert rig.client.get(cover).status_code == 200  # made again


def test_a_file_in_use_is_left(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    busy = put(rig.redock.config.data_dir / "lookups" / "busy", 50)
    put(rig.redock.config.data_dir / "lookups" / "free", 20)
    unlink = os.unlink

    def refuse(path: str) -> None:
        if Path(path) == busy:
            raise PermissionError
        unlink(path)

    monkeypatch.setattr("redock.storage.os.unlink", refuse)
    assert rig.send("DELETE", "/storage/cache").json() == {"freed_bytes": 20, "left": 1}


def test_trash_and_backups_are_shown_apart(rig: Rig, tmp_path: Path) -> None:
    put(rig.music / ".redock-trash" / "1" / "song.mp3", 300)
    backups = tmp_path / "backups"
    put(backups / "v4" / "objects" / "a", 400)
    put(backups / "holiday.jpg", 9999)  # the owner's own
    rig.redock.db.set_setting("backup_folder", str(backups))
    shown = rig.get("/storage")
    assert sizes(shown, "elsewhere") == {"trash": 300, "backups": 400}
    assert "trash" not in sizes(shown)
    rig.drives.volumes.clear()
    assert "trash" not in sizes(rig.get("/storage"), "elsewhere")


def test_the_windows_own_data_counts_only_for_the_real_app(tmp_path: Path) -> None:
    from redock.core import Redock
    from redock.engine.fake import FakeGateway
    from tests.helpers import FakeDrives

    window = put(tmp_path / APP_ID / "EBWebView" / "theme", 60).parents[1]
    config = Config(data_dir=tmp_path / "data", window_dirs=(window, tmp_path / "gone"))
    redock = Redock(config, FakeGateway(None), drives=FakeDrives())
    found = {place.kind: place for place in redock.storage.here()}
    assert (found["window"].size, found["window"].path) == (60, window)
    redock.close()


def test_the_window_id_matches_the_app() -> None:
    import json

    conf = Path(__file__).parents[2] / "apps/desktop/src-tauri/tauri.conf.json"
    assert json.loads(conf.read_text(encoding="utf-8"))["identifier"] == APP_ID
