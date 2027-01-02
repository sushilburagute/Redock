"""The owner's video folders: what's in them, and which to send to the iPod."""

import json
import os
import time
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from redock.batches.propose import Proposals
from redock.batches.store import Batch, Item
from redock.db.database import Database
from redock.jobs.runner import Job, JobContext, JobFailedError, JobRunner
from redock.matching.text import fold, words
from redock.platform.drives import Drives, drive_root
from redock.songs import Songs
from redock.video.convert import BIGGEST_FILE, TOO_BIG, Quality, expected_size
from redock.video.names import Details, guess
from redock.video.probe import (
    DEMUXERS,
    Facts,
    UnreadableVideoError,
    find_ffprobe,
    read_video,
)

FOLDERS = "video_folders"
SKIPPED = frozenset({".redock-trash", "$recycle.bin", "system volume information"})
SAME_LENGTH_MS = 2_000
STILL_ARRIVING_SECONDS = 120


@dataclass(frozen=True, slots=True, kw_only=True)
class Video:
    id: int
    path: Path
    size: int
    mtime_ns: int
    details: Details
    facts: Facts | None
    problem: str | None
    on_ipod: bool = False
    ready_copy: int | None = None
    """Another file that is this video, and that the iPod can play as it is."""
    sizes: dict[Quality, int] = field(default_factory=dict)


class Videos:
    def __init__(
        self,
        database: Database,
        songs: Songs,
        drives: Drives,
        propose: Proposals,
        jobs: JobRunner,
    ) -> None:
        self._db = database
        self._songs = songs
        self._drives = drives
        self._propose = propose
        self._jobs = jobs

    def folders(self) -> list[Path]:
        return [Path(path) for path in json.loads(self._db.setting(FOLDERS) or "[]")]

    def add_folder(self, path: Path) -> Job:
        if not path.is_absolute() or not path.is_dir():
            raise ValueError("That folder doesn't exist. Choose another one.")
        if (drive_root(path) / "iPod_Control").is_dir():
            raise ValueError("That folder is on an iPod. Choose the folder your videos are in.")
        folders = self.folders()
        if path not in folders:
            self._save([*folders, path])
        return self.check()

    def remove_folder(self, path: Path) -> None:
        """Stop looking there. The files stay, and so does what's on the iPod."""
        self._save([folder for folder in self.folders() if folder != path])

    def _save(self, folders: list[Path]) -> None:
        self._db.set_setting(FOLDERS, json.dumps([str(folder) for folder in folders]))

    # --- Looking ------------------------------------------------------------------

    def check(self) -> Job:
        def work(job: JobContext) -> str:
            ffprobe = find_ffprobe()
            if ffprobe is None:
                raise JobFailedError("Install FFmpeg, then restart Redock and try again.")
            there = [folder for folder in self.folders() if folder.is_dir()]
            job.report(0, 0, "Looking for videos")
            found = {str(path): path for folder in there for path in self._files(folder, job)}
            known = {
                row["path"]: row
                for row in self._db.read().execute("SELECT * FROM video").fetchall()
            }
            for number, (name, path) in enumerate(found.items()):
                job.check()
                job.report(number, len(found), "Reading your videos", path.name)
                self._read(path, known.get(name), ffprobe)
            # One on an unplugged drive isn't gone, so only folders that are there count.
            gone = [
                row["id"]
                for name, row in known.items()
                if name not in found and any(Path(name).is_relative_to(f) for f in there)
            ]
            with self._db.write() as db:
                db.executemany(
                    "UPDATE video SET missing = 1 WHERE id = ?", [(i,) for i in gone]
                )
            return f"Found {len(found)} {'video' if len(found) == 1 else 'videos'}."

        return self._jobs.start("videos", work)

    def _files(self, folder: Path, job: JobContext) -> Iterator[Path]:
        for where, inside, names in os.walk(folder):
            job.check()
            place = Path(where)
            inside[:] = [
                name
                for name in inside
                if name.casefold() not in SKIPPED and not self._drives.is_hidden(place / name)
            ]
            for name in names:
                path = place / name
                if path.suffix.lower() in DEMUXERS and not self._drives.is_hidden(path):
                    yield path

    def _read(self, path: Path, row: Any, ffprobe: Path) -> None:
        try:
            stat = path.stat()
        except OSError:
            return  # it went away just now
        now = (stat.st_size, stat.st_mtime_ns)
        if row and (row["size"], row["mtime_ns"]) == now and row["problem"] is None:
            if row["missing"]:
                with self._db.write() as db:
                    db.execute("UPDATE video SET missing = 0 WHERE id = ?", (row["id"],))
            return
        facts, problem = None, None
        try:
            facts = read_video(path, ffprobe)
        except UnreadableVideoError as error:
            problem = str(error)
            if time.time() - stat.st_mtime < STILL_ARRIVING_SECONDS:
                problem = "This may still be downloading. Check again in a few minutes."
        details = guess(path, facts)
        with self._db.write() as db:
            db.execute(
                "INSERT INTO video (path, size, mtime_ns, facts, problem, kind, title, artist, "
                "show, season, episode) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                # What the owner typed stays, even when the file is replaced by a better one.
                "ON CONFLICT (path) DO UPDATE SET size = excluded.size, missing = 0, "
                "mtime_ns = excluded.mtime_ns, facts = excluded.facts, "
                "problem = excluded.problem",
                (
                    str(path),
                    *now,
                    json.dumps(asdict(facts)) if facts else "{}",
                    problem,
                    details.kind,
                    details.title,
                    details.artist,
                    details.show,
                    details.season,
                    details.episode,
                ),
            )
            if row and row["problem"] and facts:
                # The first guess was made without knowing what was in it.
                self._put_details(db, row["id"], details)

    # --- Listing ------------------------------------------------------------------

    def all(self) -> list[Video]:
        folders = self.folders()
        rows = [
            row
            for row in self._db.read().execute("SELECT * FROM video WHERE NOT missing")
            if any(Path(row["path"]).is_relative_to(folder) for folder in folders)
        ]
        device = (
            self._db.read()
            .execute(
                "SELECT title, duration_ms FROM device_track "
                "WHERE device_id = ? AND kind IN ('movie', 'tv_show', 'music_video')",
                (self._songs.device_id(),),
            )
            .fetchall()
        )
        on_ipod = [(words(d["title"]), d["duration_ms"]) for d in device]
        listed = [_video(row) for row in rows]
        ready = [v for v in listed if v.facts and v.facts.ready]
        full = []
        for video in listed:
            facts = video.facts
            if facts is None:
                full.append(video)
                continue
            names = {words(video.details.title), words(video.path.stem)}
            copy = None
            if not facts.ready:
                copy = next(
                    (
                        other.id
                        for other in ready
                        if fold(other.path.stem) == fold(video.path.stem)
                        and _near(_ms(other), facts.duration_ms)
                    ),
                    None,
                )
            full.append(
                replace(
                    video,
                    on_ipod=any(
                        title in names and _near(length, facts.duration_ms)
                        for title, length in on_ipod
                    ),
                    ready_copy=copy,
                    sizes={
                        "screen": expected_size(facts, video.size, "screen"),
                        "tv": expected_size(facts, video.size, "tv"),
                    },
                )
            )
        return sorted(
            full,
            key=lambda v: (
                fold(v.details.show or v.details.title),
                v.details.season,
                v.details.episode,
                fold(v.details.title),
                str(v.path),
            ),
        )

    def describe(self, video_id: int, details: Details) -> None:
        if not details.title.strip():
            raise ValueError("Give the video a title.")
        with self._db.write() as db:
            if not self._put_details(db, video_id, details):
                raise ValueError("That video is no longer listed. Check for videos again.")

    @staticmethod
    def _put_details(db: Any, video_id: int, details: Details) -> bool:
        tv = details.kind == "tv_show"
        changed = db.execute(
            "UPDATE video SET kind = ?, title = ?, artist = ?, show = ?, season = ?, "
            "episode = ? WHERE id = ?",
            (
                details.kind,
                " ".join(details.title.split()),
                " ".join(details.artist.split()),
                " ".join(details.show.split()) if tv else "",
                details.season if tv else 0,
                details.episode if tv else 0,
                video_id,
            ),
        )
        return bool(changed.rowcount)

    # --- Sending ------------------------------------------------------------------

    def send(self, ids: Sequence[int], quality: Quality) -> Batch:
        """Propose putting these on the iPod. Nothing is converted until it's approved."""
        if not self._propose.has_device():
            raise ValueError("Connect your iPod first.")
        listed = {video.id: video for video in self.all()}
        items = []
        for video_id in dict.fromkeys(ids):
            video = listed.get(video_id)
            if video is None:
                raise ValueError("One of those videos is gone. Check for videos again.")
            title = video.details.title
            if video.facts is None:
                raise ValueError(f"“{title}” can't be sent. {video.problem}")
            if video.on_ipod:
                raise ValueError(f"“{title}” is already on the iPod.")
            if video.details.kind == "tv_show" and not video.details.show:
                raise ValueError(f"“{title}” needs the name of its show.")
            size = video.sizes[quality]
            if size > BIGGEST_FILE:
                raise ValueError(f"“{title}” can't be sent. {TOO_BIG}")
            items.append(
                Item(
                    kind="ipod_add",
                    title=title,
                    artist=video.details.artist or video.details.show,
                    size=video.size,
                    mtime_ns=video.mtime_ns,
                    after={
                        "size": size,
                        "video": {
                            "path": str(video.path),
                            "quality": quality,
                            "facts": asdict(video.facts),
                            "details": asdict(video.details),
                        },
                    },
                    library_state="none",
                    ipod_state="original",
                )
            )
        name = f"“{items[0].title}”" if len(items) == 1 else f"{len(items)} videos"
        return self._propose.save_items(f"Put {name} on the iPod", "you", items)


def _video(row: Any) -> Video:
    facts = json.loads(row["facts"])
    return Video(
        id=row["id"],
        path=Path(row["path"]),
        size=row["size"],
        mtime_ns=row["mtime_ns"],
        details=Details(
            kind=row["kind"],
            title=row["title"],
            artist=row["artist"],
            show=row["show"],
            season=row["season"],
            episode=row["episode"],
        ),
        facts=Facts(**facts) if facts else None,
        problem=row["problem"],
    )


def _ms(video: Video) -> int:
    return video.facts.duration_ms if video.facts else 0


def _near(one: int, other: int) -> bool:
    return abs(one - other) <= SAME_LENGTH_MS
