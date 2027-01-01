"""Looks at every new file and decides what to do with it. Only reads."""

import os
import subprocess
import threading
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.mp3 import MP3

from redock.engine.contract import TagChanges
from redock.intake.matcher import Matcher, Sound
from redock.intake.model import Candidate, IntakeError, KnownSong
from redock.intake.names import is_safe_name, target_for, target_problem
from redock.jobs.runner import JobCancelledError
from redock.library.audio import SUPPORTED, AudioFile, UnreadableAudioError, read_audio
from redock.library.scan import READERS
from redock.matching.fingerprint import Fingerprint, FingerprintError, fingerprint

SETTLE_SECONDS = 120
"""How long a file must be unchanged, so downloads can finish."""
SIDECARS = frozenset({".jpg", ".jpeg", ".png", ".lrc", ".ttml"})
BATCH = 24
BUSY = "This file changed in the last 2 minutes, so it may still be downloading. Try later."
NO_SOUND: Fingerprint = np.empty(0, np.uint32)

Progress = Callable[[int, int, str], None]


@dataclass(frozen=True, slots=True)
class _Tags:
    """A song's tags as the script reads them, cleaned."""

    title: str
    artist: str
    album: str
    album_artist: str
    genre: str


@dataclass(frozen=True, slots=True)
class _Heard:
    """What reading one new file found."""

    audio: AudioFile | None = None
    tags: _Tags = _Tags("", "", "", "", "")
    sound: Fingerprint = field(default_factory=lambda: NO_SOUND)
    problem: str = ""
    changed: bool = False


def examine(
    inbox: Path,
    library: Path,
    known: Sequence[KnownSong],
    *,
    fpcalc: Path,
    now: float,
    default_genre: str = "",
    progress: Progress,
    cancel: threading.Event,
) -> list[Candidate]:
    """Decide what to do with every new file, in the order they are found.

    Raises IntakeError if nothing can be decided, and JobCancelledError once `cancel` is set.
    """
    inbox, library = inbox.resolve(), library.resolve()
    if inbox == library or inbox in library.parents:
        raise IntakeError(
            "The folder for new music can't be your library or a folder that contains it. "
            "Choose another one."
        )
    if not library.is_dir():
        raise IntakeError("The drive with your music isn't connected.")
    if not fpcalc.is_file():
        # Without it, every duplicate would look new.
        raise IntakeError("Install Chromaprint so Redock can check for duplicates.")

    found = [_undecided(inbox, path, stat, now) for path, stat in _new_files(inbox)]
    ready = [number for number, song in enumerate(found) if song.decision != "busy"]
    if not ready:
        return found

    sounds = _known_sounds(library, known, fpcalc, progress, cancel)
    heard = dict(
        zip(
            ready,
            _in_batches(
                lambda number: _listen(inbox, found[number], fpcalc),
                ready,
                "Checking new songs",
                progress,
                cancel,
            ),
            strict=True,
        )
    )
    # Best quality first, so the better of two new copies is the one added.
    ready.sort(key=lambda number: _quality(found[number], heard[number]))

    matcher = Matcher(
        [
            *sounds,
            *(
                Sound(
                    heard[n].tags.title,
                    heard[n].tags.artist,
                    _duration(heard[n]),
                    heard[n].sound,
                )
                for n in ready
            ),
        ],
        len(known),
    )
    genres = _usual_genres(known)
    taken: set[str] = set()
    for place, number in enumerate(ready):
        if cancel.is_set():
            raise JobCancelledError
        song, what = found[number], heard[number]
        if what.changed:
            found[number] = replace(song, decision="busy", reason=BUSY)
            continue
        if what.audio is None:
            found[number] = replace(song, reason=what.problem)
            continue
        audio, tags = what.audio, what.tags
        usual = genres.get(tags.album_artist.lower())
        genre = usual.most_common(1)[0][0] if usual else tags.genre or default_genre
        song = replace(
            song,
            tags=_changes(audio, tags, genre),
            title=tags.title,
            artist=tags.artist,
            album=tags.album,
            duration_ms=audio.duration_ms,
            bitrate_kbps=audio.bitrate_kbps,
        )
        missing = [name for name in ("title", "artist", "album") if not getattr(tags, name)]
        if missing:
            found[number] = replace(
                song,
                reason=f"It has no {' or '.join(missing)}. Fill that in, then check again.",
            )
            continue

        target = target_for(PurePosixPath(song.source), tags.album_artist, tags.album)
        problem = target_problem(library, target)
        song = replace(song, sidecars=_sidecars(inbox, song.source, library / target.parent))
        match = matcher.find(Sound(tags.title, tags.artist, audio.duration_ms, what.sound))
        if match:
            kind, index = match
            twin = known[index] if index < len(known) else None
            other = twin or found[ready[index - len(known)]]
            where = (
                f"“{twin.path}” in your library" if twin else f"the new file “{other.source}”"  # type: ignore[union-attr]
            )
            words = "the same recording as" if kind == "duplicate" else "very similar to"
            found[number] = replace(
                song,
                decision=kind,
                reason=f"This is {words} {where}. New: {_described(song)}. "
                f"Other: {_described(other)}.",
                target="" if problem else str(target),
                match_track_id=twin.track_id if twin else None,
            )
            continue
        # Windows ignores case in names.
        name = str(target).lower()
        if not problem and (name in taken or (library / target).exists()):
            problem = f"A different song already uses the name “{target}”. Rename this one."
        if problem:
            found[number] = replace(song, reason=problem, sidecars=())
            continue
        taken.add(name)
        matcher.accept(len(known) + place)
        found[number] = replace(song, decision="add", target=str(target))
    return found


def _new_files(inbox: Path) -> Iterator[tuple[Path, os.stat_result]]:
    """Every song in the inbox. Links are skipped, as they could lead anywhere."""

    def stop(error: OSError) -> None:
        raise IntakeError(
            f"Windows couldn't open the folder {Path(error.filename or inbox).name}. "
            "Check that its drive is connected, then try again."
        ) from error

    for folder, folders, names in os.walk(inbox, onerror=stop):
        here = Path(folder)
        folders[:] = [
            name
            for name in folders
            if not (here == inbox and name.startswith("_")) and not _is_link(here / name)
        ]
        for name in sorted(names):
            path = here / name
            if path.suffix.lower() not in SUPPORTED or ".converting." in name:
                continue
            try:
                if not _is_link(path):
                    yield path, path.stat()
            except FileNotFoundError:
                continue  # it was moved away a moment ago


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _undecided(inbox: Path, path: Path, stat: os.stat_result, now: float) -> Candidate:
    busy = now - stat.st_mtime < SETTLE_SECONDS
    return Candidate(
        source=path.relative_to(inbox).as_posix(),
        size=stat.st_size,
        mtime_ns=stat.st_mtime_ns,
        decision="busy" if busy else "problem",
        reason=BUSY if busy else "",
        target="",
        tags=TagChanges(),
        title="",
        artist="",
        album="",
        convert=path.suffix.lower() == ".flac",
        match_track_id=None,
        sidecars=(),
        duration_ms=0,
        bitrate_kbps=0,
        format=SUPPORTED[path.suffix.lower()],
    )


def _in_batches[T, R](
    work: Callable[[T], R],
    items: Sequence[T],
    message: str,
    progress: Progress,
    cancel: threading.Event,
) -> Iterator[R]:
    with ThreadPoolExecutor(READERS, thread_name_prefix="intake") as pool:
        for start in range(0, len(items), BATCH):
            if cancel.is_set():
                raise JobCancelledError
            progress(start, len(items), message)
            yield from pool.map(work, items[start : start + BATCH])


def _known_sounds(
    library: Path,
    known: Sequence[KnownSong],
    fpcalc: Path,
    progress: Progress,
    cancel: threading.Event,
) -> list[Sound]:
    """Listen to library songs nobody has listened to yet, or their copies would look new."""

    def listen(song: KnownSong) -> Fingerprint:
        try:
            return fingerprint(fpcalc, library / song.path)
        except (FingerprintError, subprocess.SubprocessError, OSError):
            return NO_SOUND

    unheard = [song for song in known if song.fingerprint is None]
    new = iter(list(_in_batches(listen, unheard, "Listening to songs", progress, cancel)))
    return [
        Sound(
            song.title,
            song.artist,
            song.duration_ms,
            next(new) if song.fingerprint is None else song.fingerprint,
        )
        for song in known
    ]


def _listen(inbox: Path, song: Candidate, fpcalc: Path) -> _Heard:
    path = inbox / song.source
    try:
        song.source.encode()
    except UnicodeEncodeError:
        return _Heard(problem="Its name contains a broken character. Rename it.")
    try:
        audio = read_audio(path)
        if not audio.duration_ms:
            return _Heard(problem="This file has no playable audio. Download it again.")
        tags = _cleaned(path, audio)
        try:
            sound = fingerprint(fpcalc, path)
        except FingerprintError:
            sound = NO_SOUND  # too short, so its tags are compared instead
        stat = path.stat()
    except UnreadableAudioError as error:
        return _Heard(problem=str(error))
    except subprocess.TimeoutExpired:
        return _Heard(problem="This file took too long to check. Download it again.")
    except (OSError, MutagenError):
        return _Heard(
            problem="Windows couldn't read this file. "
            "Close any program using it, then try again."
        )
    changed = (stat.st_size, stat.st_mtime_ns) != (song.size, song.mtime_ns)
    return _Heard(audio, tags, sound, changed=changed)


def _cleaned(path: Path, audio: AudioFile) -> _Tags:
    """Read the tags the way the script does.

    It reads them with FFmpeg, which differs from Redock for a few unusual files.
    """
    title, artist, album = audio.title, audio.artist, audio.album
    album_artist, genre = audio.album_artist, audio.genre
    match path.suffix.lower():
        case ".mp3":
            tags: Any = MP3(path).tags or {}
            # FFmpeg only sees the first of several separate values.
            title, artist, album, album_artist, genre = (
                next((str(text) for text in tags[name].text if str(text)), "")
                if name in tags
                else ""
                for name in ("TIT2", "TPE1", "TALB", "TPE2", "TCON")
            )
        case ".flac" if not album_artist:
            comments: Any = FLAC(path).tags or {}
            album_artist = "; ".join(comments.get("album_artist") or ())
    return _Tags(
        title.strip(),
        _commas(artist),
        album.strip(),
        _album_artist(album_artist, artist),
        genre.strip(),
    )


def _commas(text: str) -> str:
    return ", ".join(part.strip() for part in text.split(";") if part.strip())


def _album_artist(album_artist: str, artist: str) -> str:
    return _commas(album_artist) or artist.split(";")[0].strip()


def _changes(audio: AudioFile, tags: _Tags, genre: str) -> TagChanges:
    def new(value: str, old: str) -> str | None:
        return value if value and value != old else None

    return TagChanges(
        artist=new(tags.artist, audio.artist),
        album_artist=new(tags.album_artist, audio.album_artist),
        genre=new(genre, audio.genre),
    )


def _usual_genres(known: Sequence[KnownSong]) -> dict[str, Counter[str]]:
    genres: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for song in known:
        if genre := song.genre.strip():
            genres[_album_artist(song.album_artist, song.artist).lower()][genre] += 1
    return dict(genres)


def _duration(heard: _Heard) -> int:
    return heard.audio.duration_ms if heard.audio else 0


def _quality(song: Candidate, heard: _Heard) -> tuple[bool, bool, int]:
    duration = _duration(heard)
    # The whole file's bitrate, covers included, because that is what the script compares.
    return not duration, song.format != "flac", -(song.size * 8 // duration if duration else 0)


def _described(song: Candidate | KnownSong) -> str:
    minutes, seconds = divmod(round(song.duration_ms / 1000), 60)
    return f"{song.format.upper()}, {song.bitrate_kbps} kbps, {minutes}:{seconds:02}"


def _sidecars(inbox: Path, source: str, folder: Path) -> tuple[str, ...]:
    """Covers and lyrics beside the song. A loose song's stay, as they could be anyone's."""
    parent = PurePosixPath(source).parent
    if not parent.parts:
        return ()
    try:
        return tuple(
            str(parent / path.name)
            for path in sorted((inbox / parent).iterdir())
            if path.suffix.lower() in SIDECARS
            and is_safe_name(path.name)
            and not _is_link(path)
            and path.is_file()
            and not (folder / path.name).exists()
        )
    except OSError:
        return ()
