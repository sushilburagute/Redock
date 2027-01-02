"""Finds the library folder and keeps Redock's list of its songs up to date.

A scan only reads. Files that are gone are marked missing, never forgotten, and a
library on an unplugged drive is left exactly as it was.
"""

import os
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from redock.db.database import Database
from redock.jobs.runner import JobContext, JobFailedError
from redock.library.audio import (
    LISTED_ONLY,
    SUPPORTED,
    AudioFile,
    UnreadableAudioError,
    read_audio,
)
from redock.platform.drives import Drives, drive_root
from redock.platform.files import steady_name
from redock.platform.words import SYSTEM

SKIPPED_FOLDERS = frozenset(
    {"new downloads", ".redock-trash", "_originals", "_duplicates", "_problems"}
)
READERS = 4
SAVE_EVERY = 50


@dataclass(frozen=True, slots=True)
class LibraryRoot:
    id: int
    path: Path
    online: bool
    last_scan: int | None


@dataclass(frozen=True, slots=True)
class FoundFile:
    relative: str
    size: int
    mtime_ns: int
    added: int
    """When the file came to be here, in Unix time."""


def _found(relative: str, stat: os.stat_result) -> FoundFile:
    # A copied file keeps its old change time and an edited one its old birth time, so the
    # earlier of the two is the best guess at when the owner got the song.
    born = getattr(stat, "st_birthtime", stat.st_mtime)
    return FoundFile(relative, stat.st_size, stat.st_mtime_ns, int(min(born, stat.st_mtime)))


class Library:
    def __init__(self, database: Database, drives: Drives) -> None:
        self._db = database
        self._drives = drives
        self.changing = threading.RLock()
        """Held while files are changed, so a scan never sees one halfway."""

    def root(self) -> LibraryRoot | None:
        """The library folder, found again if its drive has a new letter."""
        row = self._db.read().execute("SELECT * FROM library_root").fetchone()
        if row is None:
            return None
        path, volume = Path(row["path"]), row["volume_id"]
        online = self._is_there(path, volume)
        if not online:
            was = drive_root(path)
            for drive in self._drives.roots():
                moved = drive / path.relative_to(was)
                if drive != was and self._is_there(moved, volume):
                    with self._db.write() as db:
                        db.execute(
                            "UPDATE library_root SET path = ? WHERE id = ?",
                            (str(moved), row["id"]),
                        )
                    path, online = moved, True
                    break
        return LibraryRoot(row["id"], path, online, row["last_scan"])

    def choose(self, path: Path) -> LibraryRoot:
        """Use another folder. Choosing the same one again keeps everything known about it."""
        if not path.is_absolute() or not path.is_dir():
            raise ValueError("That folder doesn't exist. Choose another one.")
        if (path / "iPod_Control").exists():
            raise ValueError(
                "That folder is on an iPod. Choose the folder with your own music."
            )
        volume = self._drives.volume_id(path)
        if volume is None:
            raise ValueError(
                "Redock can't identify that drive. Choose a folder on another one."
            )
        current = self.root()
        if current is None or current.path != path:
            with self._db.write() as db:
                db.execute("DELETE FROM library_root")
                db.execute(
                    "INSERT INTO library_root (path, volume_id) VALUES (?, ?)",
                    (str(path), volume),
                )
        root = self.root()
        assert root is not None
        return root

    def file(self, track_id: int) -> Path | None:
        """Where a song's file is now, or None if it can't be reached."""
        row = (
            self._db.read()
            .execute(
                "SELECT path FROM track WHERE id = ? AND missing_since IS NULL", (track_id,)
            )
            .fetchone()
        )
        root = self.root()
        if row is None or root is None or not root.online:
            return None
        path = root.path / row["path"]
        return path if path.is_file() else None

    def refresh(self, track_id: int) -> None:
        """Read one song again, right after Redock changed it."""
        row = (
            self._db.read()
            .execute("SELECT root_id, path FROM track WHERE id = ?", (track_id,))
            .fetchone()
        )
        root = self.root()
        if row is None or root is None or not (path := root.path / row["path"]).is_file():
            return
        stat = path.stat()
        found = _found(row["path"], stat)
        try:
            self._save(row["root_id"], found, read_audio(path), None, set())
        except UnreadableAudioError as error:
            self._save(row["root_id"], found, None, str(error), set())

    def take_in(self, relative: str) -> int:
        """List a song that Redock just put in the library. Returns its ID."""
        root = self.root()
        assert root is not None
        path = root.path / relative
        stat = path.stat()
        self._save(
            root.id,
            replace(_found(relative, stat), added=int(time.time())),
            read_audio(path),
            None,
            set(),
        )
        row = (
            self._db.read()
            .execute("SELECT id FROM track WHERE root_id = ? AND path = ?", (root.id, relative))
            .fetchone()
        )
        return int(row["id"])

    def forget(self, track_id: int) -> None:
        """Stop listing a song that Redock just moved to its trash."""
        with self._db.write() as db:
            db.execute(
                "UPDATE track SET missing_since = ? WHERE id = ?", (int(time.time()), track_id)
            )

    def scan(self, job: JobContext) -> str:
        with self.changing:
            return self._scan(job)

    def _scan(self, job: JobContext) -> str:
        root = self.root()
        if root is None:
            raise JobFailedError("Choose your music folder first.")
        if not root.online:
            raise JobFailedError("The drive with your music isn't connected.")

        job.report(0, 0, "Looking for songs")
        found = {file.relative: file for file in self._walk(root.path, job)}
        known = {
            row["path"]: row
            for row in self._db.read().execute(
                "SELECT id, path, size, mtime_ns, missing_since, added FROM track "
                "WHERE root_id = ?",
                (root.id,),
            )
        }
        undated = [path for path, row in known.items() if not row["added"] and path in found]
        with self._db.write() as db:
            db.executemany(
                "UPDATE track SET added = ? WHERE id = ?",
                [(found[path].added, known[path]["id"]) for path in undated],
            )
        if root.last_scan is not None:
            # A file that wasn't here last time is new, however old its dates are.
            found = {p: replace(f, added=int(time.time())) for p, f in found.items()}
        changed = [
            file
            for file in found.values()
            if (row := known.get(file.relative)) is None
            or row["missing_since"] is not None
            or (row["size"], row["mtime_ns"]) != (file.size, file.mtime_ns)
        ]
        gone = {path for path, row in known.items() if path not in found}

        def read(file: FoundFile) -> tuple[FoundFile, AudioFile | None, str | None]:
            if Path(file.relative).suffix.lower() in LISTED_ONLY:
                return file, None, "WAV files can't carry tags reliably. Convert it to MP3."
            try:
                return file, read_audio(root.path / file.relative), None
            except UnreadableAudioError as error:
                return file, None, str(error)
            except OSError:
                return file, None, f"{SYSTEM} couldn't read this file."

        with ThreadPoolExecutor(READERS, thread_name_prefix="scan") as readers:
            for start in range(0, len(changed), SAVE_EVERY):
                job.check()
                job.report(
                    start, len(changed), "Reading songs", Path(changed[start].relative).name
                )
                results = list(readers.map(read, changed[start : start + SAVE_EVERY]))
                # A drive pulled out mid-scan looks like a folder of damaged files.
                if not self._is_there(root.path, self._volume(root.id)):
                    raise JobFailedError(
                        "The drive was unplugged. Reconnect it and scan again."
                    )
                with self._db.write():
                    for file, audio, problem in results:
                        self._save(root.id, file, audio, problem, gone)

        now = int(time.time())
        with self._db.write() as db:
            db.executemany(
                "UPDATE track SET missing_since = ? "
                "WHERE root_id = ? AND path = ? AND missing_since IS NULL",
                [(now, root.id, path) for path in gone],
            )
            db.execute("UPDATE library_root SET last_scan = ? WHERE id = ?", (now, root.id))
        return f"Found {len(found):,} songs. {len(changed):,} were new or changed."

    def _save(
        self,
        root_id: int,
        file: FoundFile,
        audio: AudioFile | None,
        problem: str | None,
        gone: set[str],
    ) -> None:
        with self._db.write() as db:
            if audio:
                # The same audio at a new path, with nothing left at the old one: it moved.
                for row in db.execute(
                    "SELECT id, path FROM track "
                    "WHERE root_id = ? AND audio_hash = ? AND path <> ?",
                    (root_id, audio.audio_hash, file.relative),
                ).fetchall():
                    taken = db.execute(
                        "SELECT 1 FROM track WHERE root_id = ? AND path = ?",
                        (root_id, file.relative),
                    ).fetchone()
                    if row["path"] in gone and not taken:
                        db.execute(
                            "UPDATE track SET path = ? WHERE id = ?", (file.relative, row["id"])
                        )
                        gone.discard(row["path"])
                        break
            a = audio or AudioFile(audio_hash="")
            suffix = Path(file.relative).suffix.lower()
            db.execute(
                """
                INSERT INTO track (root_id, path, size, mtime_ns, audio_hash, format, supported,
                    title, artist, album, album_artist, composer, genre, year, track_number,
                    disc_number, compilation, duration_ms, bitrate_kbps, artwork_hash, problem,
                    added)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (root_id, path) DO UPDATE SET
                    fingerprint = CASE WHEN audio_hash = excluded.audio_hash
                        THEN fingerprint END,
                    size = excluded.size, mtime_ns = excluded.mtime_ns,
                    audio_hash = excluded.audio_hash, title = excluded.title,
                    artist = excluded.artist, album = excluded.album,
                    album_artist = excluded.album_artist, composer = excluded.composer,
                    genre = excluded.genre, year = excluded.year,
                    track_number = excluded.track_number, disc_number = excluded.disc_number,
                    compilation = excluded.compilation, duration_ms = excluded.duration_ms,
                    bitrate_kbps = excluded.bitrate_kbps, artwork_hash = excluded.artwork_hash,
                    problem = excluded.problem, missing_since = NULL
                """,
                (
                    root_id,
                    file.relative,
                    file.size,
                    file.mtime_ns,
                    a.audio_hash,
                    SUPPORTED.get(suffix) or LISTED_ONLY[suffix],
                    suffix in SUPPORTED,
                    a.title,
                    a.artist,
                    a.album,
                    a.album_artist,
                    a.composer,
                    a.genre,
                    a.year,
                    a.track_number,
                    a.disc_number,
                    a.compilation,
                    a.duration_ms,
                    a.bitrate_kbps,
                    a.artwork_hash,
                    problem,
                    file.added,
                ),
            )

    def _walk(self, root: Path, job: JobContext) -> Iterator[FoundFile]:
        def stop(error: OSError) -> None:
            # Half a list would mark the other half as missing.
            raise JobFailedError(
                f"{SYSTEM} couldn't open the folder {Path(error.filename or root).name}. "
                "Nothing was changed."
            ) from error

        for folder, folders, names in os.walk(root, onerror=stop):
            job.check()
            here = Path(folder)
            folders[:] = [
                name
                for name in sorted(folders)  # Windows sorts them; a Mac may not
                if name.casefold() not in SKIPPED_FOLDERS
                and not self._drives.is_hidden(here / name)
            ]
            for name in sorted(names):
                path = here / name
                suffix = path.suffix.lower()
                if suffix not in SUPPORTED and suffix not in LISTED_ONLY:
                    continue
                if self._drives.is_hidden(path):
                    continue
                stat = path.stat()
                yield _found(steady_name(path.relative_to(root).as_posix()), stat)

    def _volume(self, root_id: int) -> str:
        row = (
            self._db.read()
            .execute("SELECT volume_id FROM library_root WHERE id = ?", (root_id,))
            .fetchone()
        )
        if row is None:
            raise JobFailedError("You chose another music folder, so this scan stopped.")
        return str(row["volume_id"])

    def _is_there(self, path: Path, volume: str) -> bool:
        return self._drives.volume_id(path) == volume and path.is_dir()
