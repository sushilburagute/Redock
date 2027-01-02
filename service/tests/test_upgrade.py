"""Opening a database made by any earlier Redock, with the owner's things still in it."""

import sqlite3
from pathlib import Path

import pytest

from redock.batches.store import BatchStore
from redock.config import Config
from redock.core import Redock
from redock.db.database import MIGRATIONS, Database
from redock.engine.fake import FakeGateway
from tests.helpers import FakeDrives

SCRIPTS = sorted(MIGRATIONS.glob("*.sql"))


def made_by(version: int, path: Path) -> None:
    """A database as the Redock with this many migrations left it."""
    with sqlite3.connect(path) as db:
        for script in SCRIPTS[:version]:
            db.executescript(script.read_text(encoding="utf-8"))
        db.execute(f"PRAGMA user_version = {version}")
        db.execute("INSERT INTO setting (key, value) VALUES ('claude_token', 'kept')")
        db.execute(
            "INSERT INTO device VALUES ('d', 'iPod', 'MB147', 'Classic', '1.1.2', 'f', 1)"
        )
        if version >= 2:
            db.execute("INSERT INTO batch (title, source, created) VALUES ('Old', 'claude', 1)")
            db.execute(
                "INSERT INTO batch_item (batch_id, kind, title, artist, after, library_state, "
                "ipod_state) VALUES (1, 'ipod_add', 'Song', 'Artist', '{}', 'none', 'original')"
            )
        if version >= 3:
            db.execute("INSERT INTO playlist (id, name, created) VALUES ('p', 'Mix', 1)")
    db.close()


@pytest.mark.parametrize("version", range(1, len(SCRIPTS) + 1))
def test_an_older_database_is_brought_up_to_date(tmp_path: Path, version: int) -> None:
    path = tmp_path / "redock.db"
    made_by(version, path)
    database = Database(path)
    try:
        now = database.read().execute("PRAGMA user_version").fetchone()[0]
        assert now == len(SCRIPTS)
        assert database.read().execute("PRAGMA foreign_key_check").fetchall() == []
        assert database.read().execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert database.setting("claude_token") == "kept"
        store = BatchStore(database)
        assert [b.title for b in store.all()] == (["Old"] if version >= 2 else [])
        if version >= 2:
            assert [i.title for i in store.items(1)] == ["Song"]
    finally:
        database.close()

    kept = tmp_path / "redock-before-update.db"
    assert kept.exists() == (version < len(SCRIPTS)), "only a change is worth a copy"
    if kept.exists():
        with sqlite3.connect(kept) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == version
            assert db.execute("SELECT value FROM setting").fetchone()[0] == "kept"
        db.close()

    redock = Redock(Config(data_dir=tmp_path), FakeGateway(), drives=FakeDrives())
    try:
        assert redock.claude_token() == "kept"
        assert redock.songs.all() == []
        assert len(redock.batches.playlists.all()) == (1 if version >= 3 else 0)
    finally:
        redock.close()
