"""SQLite access: one connection per thread, one writer at a time."""

import contextlib
import logging
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger(__name__)

MIGRATIONS = Path(__file__).parent / "migrations"


class NewerDatabaseError(Exception):
    """The database was written by a newer Redock."""


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._local = threading.local()
        self._write_lock = threading.RLock()
        self._open: list[sqlite3.Connection] = []
        self.revision = 0
        """Goes up after every write, so that what was read before can be kept until then."""
        self._migrate()

    def read(self) -> sqlite3.Connection:
        connection: sqlite3.Connection | None = getattr(self._local, "connection", None)
        if connection is None:
            connection = sqlite3.connect(
                self._path, isolation_level=None, check_same_thread=False, timeout=10
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA synchronous = NORMAL")
            self._local.connection = connection
            self._open.append(connection)
        return connection

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """A transaction that is saved as a whole or not at all."""
        connection = self.read()
        with self._write_lock:
            if connection.in_transaction:
                yield connection
                return
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")
            self.revision += 1

    def setting(self, key: str) -> str | None:
        row = self.read().execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
        return None if row is None else str(row["value"])

    def set_setting(self, key: str, value: str) -> None:
        with self.write() as db:
            db.execute(
                "INSERT INTO setting (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def close(self) -> None:
        for connection in self._open:
            connection.close()
        self._open.clear()
        self._local = threading.local()

    def _migrate(self) -> None:
        scripts = sorted(MIGRATIONS.glob("*.sql"))
        connection = self.read()
        version: int = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > len(scripts):
            self.close()
            raise NewerDatabaseError(
                "Redock's data was saved by a newer version. Update Redock to open it."
            )
        if 0 < version < len(scripts):
            self._keep_copy(connection)
        for number, script in enumerate(scripts[version:], start=version + 1):
            # executescript can't join an open transaction, so the script carries its own.
            sql = script.read_text(encoding="utf-8")
            connection.executescript(
                f"BEGIN IMMEDIATE;\n{sql}\nPRAGMA user_version = {number};\nCOMMIT;"
            )

    def _keep_copy(self, connection: sqlite3.Connection) -> None:
        """Keeps the data as the older Redock left it. That one can't open it afterwards."""
        kept = self._path.with_name(f"{self._path.stem}-before-update.db")
        fresh = kept.with_suffix(".new")
        try:
            fresh.unlink(missing_ok=True)
            connection.execute("VACUUM INTO ?", (str(fresh),))
            fresh.replace(kept)
        except (sqlite3.Error, OSError):
            # Each step of the change is saved whole or not at all, so it's safe without.
            log.warning("No copy was kept of the data from before the update", exc_info=True)
            with contextlib.suppress(OSError):
                fresh.unlink(missing_ok=True)
