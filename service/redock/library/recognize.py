"""Works out how each song sounds, for finding duplicates. Slow once, then remembered."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from redock.db.database import Database
from redock.jobs.runner import JobContext, JobFailedError
from redock.library.scan import READERS, Library
from redock.matching import fingerprint as fp

BATCH = 24


class Recognizer:
    def __init__(self, database: Database, library: Library, fpcalc: Path | None) -> None:
        self._db = database
        self._library = library
        self.fpcalc = fpcalc

    def waiting(self) -> list[int]:
        rows = self._db.read().execute(
            "SELECT id FROM track WHERE fingerprint IS NULL AND supported "
            "AND problem IS NULL AND missing_since IS NULL ORDER BY id"
        )
        return [row["id"] for row in rows]

    def fingerprints(self) -> dict[int, fp.Fingerprint]:
        rows = self._db.read().execute(
            "SELECT id, fingerprint FROM track "
            "WHERE fingerprint IS NOT NULL AND missing_since IS NULL"
        )
        return {row["id"]: fp.from_bytes(row["fingerprint"]) for row in rows}

    def run(self, job: JobContext) -> str:
        fpcalc = self.fpcalc
        if fpcalc is None:
            raise JobFailedError("Install Chromaprint to find duplicates by sound.")
        waiting = self.waiting()

        def listen(track_id: int) -> tuple[int, bytes] | None:
            path = self._library.file(track_id)
            if path is None:
                return None
            try:
                return track_id, fp.to_bytes(fp.fingerprint(fpcalc, path))
            except (fp.FingerprintError, OSError, ValueError):
                # An empty value is remembered, so a silent or odd file isn't retried forever.
                return (track_id, b"") if path.is_file() else None

        with ThreadPoolExecutor(READERS, thread_name_prefix="listen") as pool:
            for start in range(0, len(waiting), BATCH):
                job.check()
                job.report(start, len(waiting), "Listening to songs")
                done = [r for r in pool.map(listen, waiting[start : start + BATCH]) if r]
                if not done:
                    raise JobFailedError("The drive with your music isn't connected.")
                with self._db.write() as db:
                    db.executemany(
                        "UPDATE track SET fingerprint = ? WHERE id = ?",
                        [(value, track_id) for track_id, value in done],
                    )
        return f"Listened to {len(waiting):,} songs."
