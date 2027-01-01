"""Notices the iPod coming and going, and keeps the last copy of its library.

Reading only. Looking for an iPod means asking every drive what it is, so that happens
when the list of drives changes, not on a timer.
"""

import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from redock.db.database import Database
from redock.engine.contract import DeviceInfo, DeviceLibrary, EngineError, EngineGateway
from redock.engine.errors import RecoveryNeededError
from redock.matching.linking import Song, link
from redock.platform.drives import Drives
from redock.playlists.store import PlaylistStore

log = logging.getLogger(__name__)

CHECK_SECONDS = 2.0
LOST_SONGS = "ipod_lost_songs"
SETTLE_ATTEMPTS = 3
"""Windows lists a drive a moment before it can be read."""


class IPodWatcher:
    def __init__(self, database: Database, gateway: EngineGateway, drives: Drives) -> None:
        self._db = database
        self._gateway = gateway
        self._drives = drives
        self._lock = threading.Lock()
        self._work = threading.Lock()
        self._stop = threading.Event()
        self._device: DeviceInfo | None = None
        self._reading = False
        self._problem: str | None = None
        self._journal: str | None = None
        self._ejected = False
        self._thread: threading.Thread | None = None

    @property
    def device(self) -> DeviceInfo | None:
        with self._lock:
            return self._device

    @property
    def reading(self) -> bool:
        with self._lock:
            return self._reading

    @property
    def problem(self) -> str | None:
        with self._lock:
            return self._problem

    @property
    def ejected(self) -> bool:
        """Redock ejected the iPod and hasn't seen one since. Only then can it be unplugged."""
        with self._lock:
            return self._ejected

    @property
    def interrupted(self) -> bool:
        """A write to this iPod was cut off, and the owner has to choose how to go on."""
        with self._lock:
            return self._journal is not None

    def recover(self, *, keep_current: bool) -> None:
        with self._work:
            with self._lock:
                journal = self._journal
            if journal is None:
                raise EngineError("There is nothing to recover on this iPod.")
            self._gateway.recover(journal, keep_current=keep_current)
        self.look(expect_changes=True)

    @contextmanager
    def loaded(self) -> Iterator[DeviceInfo]:
        """Hold the connected iPod, freshly read, while something long uses it."""
        with self._work:
            device = self.device
            if device is None:
                raise EngineError("Connect your iPod first.")
            self._gateway.load(device.device_id)
            yield device

    def start(self) -> None:
        self._thread = threading.Thread(target=self._watch, name="ipod", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=30)
        self._gateway.close()

    def lost_songs(self) -> int:
        """Songs that vanished from the iPod without Redock removing them."""
        return int(self._db.setting(LOST_SONGS) or 0)

    def forget_lost_songs(self) -> None:
        self._db.set_setting(LOST_SONGS, "0")

    def _notice_lost_songs(self, library: DeviceLibrary) -> None:
        """Compare with the last read. Redock's own changes are always read straight after.

        iTunes can sync over everything within a minute of the iPod being connected, and
        the owner should hear about it here, not find out on the iPod.
        """
        db = self._db.read()
        unfinished = db.execute(
            "SELECT 1 FROM batch WHERE status IN ('applying', 'undoing', 'needs_recovery')"
        ).fetchone()
        if unfinished:
            return
        present = {track.track_id for track in library.tracks}
        rows = db.execute(
            "SELECT track_id FROM device_track WHERE device_id = ?", (library.device.device_id,)
        )
        gone = sum(row["track_id"] not in present for row in rows)
        if gone:
            self._db.set_setting(LOST_SONGS, str(self.lost_songs() + gone))

    def _note_plays(self, library: DeviceLibrary) -> None:
        """Keep what was played since the last read. The iPod itself only keeps totals."""
        device_id = library.device.device_id
        now = int(time.time())
        with self._db.write() as db:
            before = {
                row["track_id"]: row
                for row in db.execute(
                    "SELECT track_id, title, plays FROM device_track WHERE device_id = ?",
                    (device_id,),
                )
            }
            db.executemany(
                "INSERT INTO listening (device_id, read_at, title, artist, duration_ms, plays) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        device_id,
                        now,
                        t.title,
                        t.artist,
                        t.duration_ms,
                        t.play_count - was["plays"],
                    )
                    for t in library.tracks
                    # Another program may have given the number to a different song.
                    if (was := before.get(t.track_id))
                    and was["title"] == t.title
                    and t.play_count > was["plays"]
                ],
            )

    def look(self, *, expect_changes: bool = False) -> bool:
        """Find and read the iPod now. True if one was read.

        `expect_changes` is for right after Redock itself replaced the library.
        """
        with self._work:
            self._set(reading=True, problem=None, journal=None)
            try:
                found = self._gateway.discover()
                device = next((d for d in found if d.supported), found[0] if found else None)
                self._set(device=device, problem=device.problem if device else None)
                if device is None:
                    return False
                self._set(ejected=False)
                library = self._gateway.load(device.device_id)
                if not expect_changes:
                    self._notice_lost_songs(library)
                    self._note_plays(library)
                self._save(library)
                self.relink()
                self._take_in_playlists(library)
                return True
            except RecoveryNeededError as error:
                self._set(problem=str(error), journal=error.journal)
            except EngineError as error:
                self._set(problem=str(error))
            except Exception:
                log.exception("Reading the iPod stopped unexpectedly")
                self._set(
                    problem="Redock couldn't read the iPod. Unplug it and connect it again."
                )
            finally:
                self._set(reading=False)
            return False

    def changed(self, library: DeviceLibrary) -> None:
        """Take in the iPod as it is after Redock changed it."""
        self._save(library)
        self.relink()
        self._set(device=library.device, problem=None, journal=None)

    def eject(self) -> None:
        with self._work:
            if self.device is None:
                raise EngineError("No iPod is connected.")
            self._gateway.load(self.device.device_id)
            self._gateway.eject()
            self._set(device=None, problem=None, ejected=True)

    def relink(self) -> None:
        """Pair songs again, after a scan or a new read."""
        with self._db.write() as db:
            for device in db.execute("SELECT id FROM device").fetchall():
                pairs = link(
                    (
                        Song(
                            r["track_id"],
                            r["title"],
                            r["artist"],
                            r["album"],
                            r["duration_ms"],
                            r["size"],
                        )
                        for r in db.execute(
                            "SELECT * FROM device_track WHERE device_id = ? AND kind = 'music'",
                            (device["id"],),
                        )
                    ),
                    (
                        Song(
                            r["id"],
                            r["title"],
                            r["artist"],
                            r["album"],
                            r["duration_ms"],
                            r["size"],
                        )
                        for r in db.execute(
                            "SELECT id, title, artist, album, duration_ms, size FROM track "
                            "WHERE missing_since IS NULL AND supported"
                        )
                    ),
                )
                db.execute("DELETE FROM track_link WHERE device_id = ?", (device["id"],))
                db.executemany(
                    "INSERT INTO track_link (device_id, device_track_id, track_id, method) "
                    "VALUES (?, ?, ?, 'tags')",
                    [(device["id"], on_ipod, master) for on_ipod, master in pairs.items()],
                )
                # Playlists read from the iPod before the library was scanned.
                db.execute(
                    "UPDATE playlist_song SET track_id = l.track_id FROM track_link l "
                    "WHERE playlist_song.track_id IS NULL AND l.device_id = ? "
                    "AND l.device_track_id = playlist_song.device_track_id",
                    (device["id"],),
                )

    def _take_in_playlists(self, library: DeviceLibrary) -> None:
        rows = self._db.read().execute(
            "SELECT device_track_id, track_id FROM track_link WHERE device_id = ?",
            (library.device.device_id,),
        )
        PlaylistStore(self._db).take_in(
            library.playlists,
            {track.track_id: track for track in library.tracks},
            {row["device_track_id"]: row["track_id"] for row in rows},
        )

    def _save(self, library: DeviceLibrary) -> None:
        d = library.device
        with self._db.write() as db:
            db.execute("DELETE FROM device WHERE id = ?", (d.device_id,))
            db.execute(
                "INSERT INTO device VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    d.device_id,
                    d.name,
                    d.model_number,
                    d.generation,
                    d.firmware,
                    library.fingerprint,
                    int(time.time()),
                ),
            )
            db.executemany(
                f"INSERT INTO device_track VALUES ({', '.join('?' * 23)})",
                [
                    (
                        d.device_id,
                        t.track_id,
                        t.title,
                        t.artist,
                        t.album,
                        t.album_artist,
                        t.composer,
                        t.genre,
                        t.year,
                        t.track_number,
                        t.disc_number,
                        t.compilation,
                        t.duration_ms,
                        t.bitrate_kbps,
                        t.size_bytes,
                        t.play_count,
                        t.pending_plays,
                        t.rating,
                        t.kind.value,
                        t.has_artwork,
                        t.location,
                        t.last_played,
                        t.skips,
                    )
                    for t in library.tracks
                ],
            )

    def _watch(self) -> None:
        seen: list[Path] | None = None
        attempts = 0
        while not self._stop.is_set():
            drives = self._drives.roots()
            if drives != seen:
                seen, attempts = drives, SETTLE_ATTEMPTS
            if attempts:
                attempts = 0 if self.look() else attempts - 1
            self._stop.wait(CHECK_SECONDS)

    def _set(self, **changes: object) -> None:
        with self._lock:
            for name, value in changes.items():
                setattr(self, f"_{name}", value)
