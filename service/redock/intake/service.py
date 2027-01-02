"""The folder for new music: what's in it, and what the owner wants done with it."""

import threading
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path, PurePosixPath

from redock.batches.propose import Proposals
from redock.batches.store import Batch, Item
from redock.db.database import Database
from redock.intake.decide import examine
from redock.intake.model import Candidate, IntakeError, KnownSong
from redock.jobs.runner import Job, JobContext, JobFailedError, JobRunner
from redock.library.recognize import Recognizer
from redock.library.scan import Library
from redock.matching.text import fold
from redock.platform.files import rename_new

INBOX, GENRE = "inbox", "default_genre"
USUAL_INBOX = "new downloads"
SET_ASIDE = {"duplicate": "_Duplicates", "similar": "_Duplicates", "problem": "_Problems"}


@dataclass(frozen=True, slots=True)
class Checked:
    at: int
    songs: list[Candidate]


class Intake:
    def __init__(
        self,
        database: Database,
        library: Library,
        recognizer: Recognizer,
        propose: Proposals,
        jobs: JobRunner,
    ) -> None:
        self._db = database
        self._library = library
        self._recognizer = recognizer
        self._propose = propose
        self._jobs = jobs
        self._lock = threading.Lock()
        self._checked: Checked | None = None

    def inbox(self) -> Path | None:
        if saved := self._db.setting(INBOX):
            return Path(saved)
        root = self._library.root()
        return root.path / USUAL_INBOX if root else None

    def choose_inbox(self, path: Path) -> None:
        root = self._library.root()
        if not path.is_absolute() or not path.is_dir():
            raise ValueError("That folder doesn't exist. Choose another one.")
        if root and (path == root.path or path in root.path.parents):
            raise ValueError("Choose a folder just for new music, not your whole library.")
        self._db.set_setting(INBOX, str(path))
        self._forget()

    def checked(self) -> Checked | None:
        with self._lock:
            return self._checked

    def check(self) -> Job:
        def work(job: JobContext) -> str:
            root, inbox, fpcalc = self._library.root(), self.inbox(), self._recognizer.fpcalc
            if root is None or not root.online or inbox is None:
                raise JobFailedError("Connect the drive with your music first.")
            if not inbox.is_dir():
                raise JobFailedError(
                    "The folder for new music isn't there. Choose another one."
                )
            if fpcalc is None:
                raise JobFailedError("Install Chromaprint so Redock can check for duplicates.")
            try:
                found = examine(
                    inbox,
                    root.path,
                    self._known(),
                    fpcalc=fpcalc,
                    now=time.time(),
                    default_genre=self._db.setting(GENRE) or "",
                    progress=job.report,
                    cancel=job.cancel,
                )
            except IntakeError as error:
                raise JobFailedError(str(error)) from error
            rules = self._album_rules()
            found = [
                replace(song, tags=replace(song.tags, album_artist=chosen))
                if (chosen := rules.get(fold(song.album)))
                else song
                for song in found
            ]
            with self._lock:
                self._checked = Checked(int(time.time()), found)
            ready = sum(song.decision == "add" for song in found)
            return f"{ready} of {len(found)} songs are ready to add."

        return self._jobs.start("intake", work)

    def add(self, sources: Sequence[str]) -> Batch:
        """Propose adding these. Duplicates are added too, if the owner chose them."""
        inbox, root = self.inbox(), self._library.root()
        chosen = self._pick(sources)
        if inbox is None or root is None:
            raise ValueError("Connect the drive with your music first.")
        device = self._propose.has_device()
        taken: set[str] = set()
        moved: set[str] = set()
        items = []
        for song in chosen:
            if not song.target:
                raise ValueError(f"“{song.source}” can't be added. {song.reason}")
            path = _free_target(root.path, song.target, taken)
            taken.add(path.casefold())
            sidecars = [name for name in song.sidecars if name not in moved]
            moved.update(sidecars)
            folder = PurePosixPath(path).parent
            items.append(
                Item(
                    kind="add_song",
                    title=song.title,
                    artist=song.tags.artist or song.artist,
                    path=path,
                    size=song.size,
                    mtime_ns=song.mtime_ns,
                    after={
                        "inbox": str(inbox),
                        "source": song.source,
                        "tags": {k: v for k, v in asdict(song.tags).items() if v is not None},
                        "album": song.album,
                        "convert": song.convert,
                        "format": song.format,
                        "duration_ms": song.duration_ms,
                        "sidecars": [
                            [name, str(folder / PurePosixPath(name).name)] for name in sidecars
                        ],
                    },
                    library_state="original",
                    ipod_state="original" if device else "none",
                )
            )
        count = f"{len(items)} new song{'' if len(items) == 1 else 's'}"
        batch = self._propose.save_items(f"Add {count}", "you", items)
        self._forget()
        return batch

    def set_aside(self, sources: Sequence[str]) -> int:
        """Move songs that won't be added into `_Duplicates` or `_Problems`."""
        inbox = self.inbox()
        chosen = self._pick(sources)
        if inbox is None:
            raise ValueError("Connect the drive with your music first.")
        moved = 0
        for song in chosen:
            folder = SET_ASIDE.get(song.decision)
            if folder is None:
                raise ValueError("Only duplicates and songs with problems can be set aside.")
            source, number = inbox / song.source, 2
            target = first = inbox / folder / song.source
            while target.exists():
                target = first.with_name(f"{first.stem} ({number}){first.suffix}")
                number += 1
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                rename_new(source, target)
            except OSError:
                continue
            moved += 1
        with self._lock:
            if self._checked:
                left = [s for s in self._checked.songs if (inbox / s.source).is_file()]
                self._checked = replace(self._checked, songs=left)
        return moved

    def _pick(self, sources: Sequence[str]) -> list[Candidate]:
        checked = self.checked()
        by_source = {song.source: song for song in checked.songs} if checked else {}
        if not sources or any(source not in by_source for source in sources):
            raise ValueError("That list is out of date. Check the folder again.")
        return [by_source[source] for source in dict.fromkeys(sources)]

    def _forget(self) -> None:
        with self._lock:
            self._checked = None

    def _known(self) -> list[KnownSong]:
        sounds = self._recognizer.fingerprints()
        rows = self._db.read().execute(
            "SELECT * FROM track WHERE missing_since IS NULL AND supported AND problem IS NULL"
        )
        return [
            KnownSong(
                track_id=row["id"],
                path=row["path"],
                artist=row["artist"],
                album_artist=row["album_artist"],
                title=row["title"],
                genre=row["genre"],
                duration_ms=row["duration_ms"],
                bitrate_kbps=row["bitrate_kbps"],
                format=row["format"],
                fingerprint=sounds.get(row["id"]),
            )
            for row in rows
        ]

    def _album_rules(self) -> dict[str, str]:
        rows = self._db.read().execute("SELECT album, album_artist FROM album_rule")
        return {row["album"]: row["album_artist"] for row in rows}


def _free_target(root: Path, target: str, taken: set[str]) -> str:
    """The name to use. A song added despite being a duplicate may find its name taken."""
    wanted = PurePosixPath(target)
    path, number = wanted, 2
    while str(path).casefold() in taken or (root / path).exists():
        path = wanted.with_name(f"{wanted.stem} ({number}){wanted.suffix}")
        number += 1
    return str(path)
