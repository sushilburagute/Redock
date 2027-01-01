"""Makes sure each song and video is something the iPod can play, before it's sent.

The library is never changed. A song the iPod can't play gets an MP3 copy in Redock's own
folder, which is sent instead and then deleted. Videos always get a copy, because that is
where the title the owner chose is written.
"""

import hashlib
import json
import logging
import os
import shutil
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from mutagen import MutagenError
from mutagen.mp4 import MP4

from redock.batches.files import ItemProblem
from redock.batches.store import Item
from redock.engine.contract import TagChanges
from redock.intake.model import Candidate, IntakeError
from redock.library.audio import UnreadableAudioError, read_audio
from redock.video.convert import StoppedError, VideoError, make
from redock.video.probe import Facts, find_ffprobe

log = logging.getLogger(__name__)

MP3_KBPS = 320
HIGHEST_RATE = 48_000
AT_ONCE = max(1, min(4, (os.cpu_count() or 2) // 2))


def why_convert(path: Path) -> str:
    """What the song is, if the iPod can't play it as it is. Empty if it can.

    MP3, ordinary AAC and Apple Lossless up to 48 kHz play as they are. Converting those
    would only make them sound worse.
    """
    suffix = path.suffix.lower()
    if suffix == ".flac":
        return "FLAC"
    if suffix != ".m4a":
        return ""
    try:
        info: Any = MP4(path).info
    except (MutagenError, OSError):
        return ""  # adding it says what's wrong
    codec = str(info.codec)
    if codec == "alac":
        return "high-resolution Apple Lossless" if info.sample_rate > HIGHEST_RATE else ""
    if codec in ("mp4a.40.2", "mp4a.40", "mp4a"):
        return ""
    return "HE-AAC" if codec in ("mp4a.40.5", "mp4a.40.29") else "a kind of M4A"


def converted_size(duration_ms: int) -> int:
    return duration_ms * MP3_KBPS // 8


def _video_name(item: Item) -> str:
    """Differs with anything that changes the copy, since item numbers can be used again."""
    made_from = json.dumps([item.video, item.title, item.size, item.mtime_ns], sort_keys=True)
    return f"{hashlib.sha256(made_from.encode()).hexdigest()[:24]}.m4v"


class Converter:
    def __init__(self, folder: Path, ffmpeg: Callable[[], Path | None]) -> None:
        self._folder = folder
        self._ffmpeg = ffmpeg

    def available(self) -> bool:
        return self._ffmpeg() is not None

    def free(self) -> int:
        """Room for copies on this PC."""
        return shutil.disk_usage(self._folder.parent).free

    def has_video(self, item: Item) -> bool:
        """Whether a finished copy is left from before this change was interrupted."""
        return (self._folder / _video_name(item)).is_file()

    def clear(self, keep: Sequence[Item] = ()) -> None:
        """Delete every copy, except finished videos that are still to be sent."""
        names = {_video_name(item) for item in keep if item.video}
        if not self._folder.is_dir():
            return
        for path in self._folder.iterdir():
            if path.name not in names:
                path.unlink(missing_ok=True)
        if not names:
            shutil.rmtree(self._folder, ignore_errors=True)

    def convert(
        self,
        songs: Sequence[tuple[Item, Path]],
        report: Callable[[int, int, str], None],
        note: Callable[[Item, str], None],
        cancel: threading.Event,
    ) -> list[tuple[Item, Path]]:
        """Swap each song the iPod can't play for an MP3 copy. Ones that fail are left out."""
        todo = [(item, path, why) for item, path in songs if (why := why_convert(path))]
        if not todo:
            return list(songs)
        made: dict[int, Path | str] = {}

        def work(item: Item, path: Path, why: str) -> tuple[Item, Path | str]:
            if cancel.is_set():
                return item, ""
            try:
                return item, self._one(item, path)
            except ItemProblem as problem:
                log.warning("Couldn't convert %r from %s: %s", item.title, why, problem)
                return item, str(problem)

        report(0, len(todo), todo[0][0].title)
        with ThreadPoolExecutor(AT_ONCE, thread_name_prefix="convert") as pool:
            running = [pool.submit(work, *song) for song in todo]
            for number, done in enumerate(as_completed(running), start=1):
                item, result = done.result()
                made[item.id] = result
                report(number, len(todo), item.title)
        ready = []
        for item, path in songs:
            result = made.get(item.id, path)
            if isinstance(result, Path):
                ready.append((item, result))
            elif result:
                note(item, result)
        log.info(
            "Converted %d of %d songs to MP3", len(ready) - len(songs) + len(todo), len(todo)
        )
        return ready

    def convert_videos(
        self,
        videos: Sequence[tuple[Item, Path]],
        report: Callable[[int, int, str], None],
        note: Callable[[Item, str], None],
        cancel: threading.Event,
    ) -> list[tuple[Item, Path]]:
        """Make the copy of each video, one at a time: FFmpeg already uses the whole PC.

        Progress is in seconds of video, since one film takes longer than many clips.
        """
        ready = []
        lengths = [(item.video or {})["facts"]["duration_ms"] for item, _ in videos]
        total, before = sum(lengths) // 1000, 0
        for (item, path), length in zip(videos, lengths, strict=True):
            if cancel.is_set():
                break

            def show(done: int, before: int = before, title: str = item.title) -> None:
                report(min(total, (before + done) // 1000), total, title)

            show(0)
            try:
                ready.append((item, self._video(item, path, show, cancel)))
            except StoppedError:
                break
            except (ItemProblem, VideoError) as problem:
                log.warning(
                    "Couldn't convert %r: %s %s", item.title, problem, problem.__cause__ or ""
                )
                note(item, str(problem))
            before += length
        return ready

    def _video(
        self, item: Item, path: Path, show: Callable[[int], None], cancel: threading.Event
    ) -> Path:
        ffmpeg, ffprobe, video = self._ffmpeg(), find_ffprobe(), item.video
        if ffmpeg is None or ffprobe is None or video is None:
            raise ItemProblem("Install FFmpeg, then restart Redock and try again.")
        target = self._folder / _video_name(item)
        if target.is_file():
            return target
        # Only a finished copy gets the real name, so one cut short is never taken for it.
        unfinished = target.with_name(f"unfinished {target.name}")
        make(
            path,
            unfinished,
            Facts(**video["facts"]),
            video["quality"],
            title=item.title,
            artist=video["details"]["artist"],
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
            progress=show,
            cancel=cancel,
        )
        unfinished.replace(target)
        return target

    def _one(self, item: Item, path: Path) -> Path:
        # Imported here because adding music builds on the file handling in this package.
        from redock.intake.prepare import prepare

        ffmpeg = self._ffmpeg()
        if ffmpeg is None:
            raise ItemProblem("Install FFmpeg, then restart Redock and try again.")
        target = self._folder / f"{item.id}.mp3"
        target.unlink(missing_ok=True)
        try:
            stat, audio = path.stat(), read_audio(path)
            prepare(
                path,
                target,
                Candidate(
                    source=path.name,
                    size=stat.st_size,
                    mtime_ns=stat.st_mtime_ns,
                    decision="add",
                    reason="",
                    target="",
                    tags=TagChanges(),
                    title=item.title,
                    artist=item.artist,
                    album=audio.album,
                    convert=True,
                    match_track_id=None,
                    sidecars=(),
                    duration_ms=audio.duration_ms,
                    bitrate_kbps=audio.bitrate_kbps,
                    format=path.suffix.lower().lstrip("."),
                ),
                ffmpeg=ffmpeg,
            )
        except (IntakeError, UnreadableAudioError, OSError) as error:
            raise ItemProblem(f"This song couldn't be converted to MP3. {error}") from error
        return target
