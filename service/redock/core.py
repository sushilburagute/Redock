"""Everything Redock can do, shared by the interface's routes and Claude's tools."""

import itertools
import logging
import threading
from pathlib import Path

from redock.batches.service import Batches
from redock.config import Config
from redock.db.database import Database
from redock.engine.contract import EngineGateway
from redock.intake.service import Intake
from redock.ipod.backups import Backups
from redock.ipod.watcher import IPodWatcher
from redock.jobs.runner import Job, JobContext, JobRunner
from redock.library.artwork import Artwork
from redock.library.recognize import Recognizer
from redock.library.scan import Library
from redock.library.waveform import Waveforms
from redock.matching.duplicates import Candidate, DuplicateGroup, find_duplicates
from redock.metadata.service import Cleanup
from redock.platform.drives import Drives, native_drives
from redock.platform.processes import conflicting_apps
from redock.playlists.service import Playlists
from redock.security import new_token
from redock.songs import Songs
from redock.storage import Storage
from redock.video.service import Videos

log = logging.getLogger(__name__)
CLAUDE_TOKEN = "claude_token"


class Redock:
    def __init__(
        self,
        config: Config,
        gateway: EngineGateway,
        *,
        drives: Drives | None = None,
        fpcalc: Path | None = None,
    ) -> None:
        drives = drives or native_drives()
        self.config = config
        self.db = Database(config.data_dir / "redock.db")
        self.jobs = JobRunner()
        self.library = Library(self.db, drives)
        self.songs = Songs(self.db)
        self.artwork = Artwork(self.db, self.library, config.data_dir / "covers")
        self.waveforms = Waveforms(self.db, self.library, config.data_dir / "waveforms")
        self.recognizer = Recognizer(self.db, self.library, fpcalc)
        self.ipod = IPodWatcher(self.db, gateway, drives)
        self.batches = Batches(
            self.db,
            self.songs,
            self.library,
            gateway,
            self.jobs,
            config.data_dir,
            ipod_changed=self.ipod.changed,
            library_changed=self._after_batch,
            conflicting_apps=conflicting_apps,
            ipod_free=lambda: self.ipod.device.free_bytes if self.ipod.device else None,
        )
        self.backups = Backups(
            self.db, gateway, self.ipod, self.library, self.jobs, conflicting_apps
        )
        self.playlists = Playlists(
            self.db, self.library, self.batches.playlists, self.batches.propose
        )
        self.intake = Intake(
            self.db, self.library, self.recognizer, self.batches.propose, self.jobs
        )
        self.videos = Videos(self.db, self.songs, drives, self.batches.propose, self.jobs)
        self.cleanup = Cleanup(
            self.db,
            self.songs,
            self.recognizer,
            self.batches.propose,
            self.batches.images,
            self.jobs,
            config.data_dir / "lookups",
        )
        self.storage = Storage(config, self.library, self.backups)
        self._duplicates_lock = threading.Lock()
        self._duplicates: tuple[object, list[DuplicateGroup]] | None = None
        if not self.db.setting(CLAUDE_TOKEN):
            self.replace_claude_token()

    def start(self) -> None:
        self.ipod.start()
        root = self.library.root()
        if root and root.online:
            self.scan()

    def close(self) -> None:
        self.jobs.close()
        self.cleanup.close()
        self.ipod.close()
        self.db.close()

    def claude_token(self) -> str:
        return self.db.setting(CLAUDE_TOKEN) or ""

    def replace_claude_token(self) -> str:
        token = new_token()
        self.db.set_setting(CLAUDE_TOKEN, token)
        return token

    def choose_library(self, path: Path) -> Job:
        self.library.choose(path)
        return self.scan()

    def scan(self) -> Job:
        def work(job: JobContext) -> str:
            message = self.library.scan(job)
            self.ipod.relink()
            if self.recognizer.fpcalc and self.recognizer.waiting():
                self.jobs.start("recognize", self.recognizer.run)
            return message

        return self.jobs.start("scan", work)

    def using_ipod(self) -> bool:
        """Whether a job is writing to the iPod, or reading all of it."""
        return any(job.kind in ("batch", "backup", "restore") for job in self.jobs.active())

    def _after_batch(self) -> None:
        self.ipod.relink()
        root = self.library.root()
        if root and root.online:
            self.scan()

    def duplicates(self) -> list[DuplicateGroup]:
        """Possible copies. Kept until a song changes, since it takes a few seconds."""
        rows = (
            self.db.read()
            .execute(
                "SELECT id, title, artist, duration_ms, audio_hash, "
                "fingerprint IS NOT NULL AS heard FROM track "
                "WHERE missing_since IS NULL AND supported AND problem IS NULL ORDER BY id"
            )
            .fetchall()
        )
        key = [tuple(row) for row in rows]
        with self._duplicates_lock:
            if self._duplicates is None or self._duplicates[0] != key:
                groups = find_duplicates(
                    (
                        Candidate(
                            r["id"], r["title"], r["artist"], r["duration_ms"], r["audio_hash"]
                        )
                        for r in rows
                    ),
                    self.recognizer.fingerprints(),
                )
                self._duplicates = (key, groups)
            groups = self._duplicates[1]
        hashes = {row["id"]: row["audio_hash"] for row in rows}
        apart = {
            frozenset((row["first_hash"], row["second_hash"]))
            for row in self.db.read().execute("SELECT * FROM not_duplicate")
        }
        return [
            group
            for group in groups
            if not all(
                frozenset((hashes[a], hashes[b])) in apart
                for a, b in itertools.combinations(group.song_ids, 2)
            )
        ]

    def keep_apart(self, track_ids: list[int]) -> None:
        """Remember that these aren't duplicates. By their audio, so edits don't undo it."""
        marks = ", ".join("?" * len(track_ids))
        hashes = [
            row["audio_hash"]
            for row in self.db.read().execute(
                f"SELECT audio_hash FROM track WHERE id IN ({marks})", track_ids
            )
        ]
        with self.db.write() as db:
            db.executemany(
                "INSERT OR IGNORE INTO not_duplicate VALUES (?, ?)",
                [tuple(sorted(pair)) for pair in itertools.combinations(hashes, 2)],
            )
