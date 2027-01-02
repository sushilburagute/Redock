"""Makes the copy of a video that goes to the iPod. The original is only ever read."""

import subprocess
import tempfile
import threading
from collections.abc import Callable
from contextlib import suppress
from fractions import Fraction
from pathlib import Path
from typing import Literal

from redock.platform.tools import NO_WINDOW, stop_program
from redock.platform.words import COMPUTER
from redock.video.probe import (
    DEMUXERS,
    FASTEST,
    HIGHEST_RATE,
    Facts,
    UnreadableVideoError,
    read_video,
)

Quality = Literal["screen", "tv"]
SIZES: dict[Quality, tuple[int, int, int]] = {"screen": (320, 240, 750), "tv": (640, 480, 1200)}
"""Widest, tallest and kilobits a second, as in the owner's own script."""
AUDIO_KBPS = 128
BIGGEST_FILE = 2**32 - 1
"""The iPod's drive is FAT32, which can't hold a larger file."""
TOO_BIG = "This video would be over 4 GB, the most the iPod can hold in one file."
LENGTH_TOLERANCE_MS = 1_500
# 23.976 is nearer to 24 than the margin below, so neither is mistaken for the other.
USUAL_FPS = tuple(Fraction(fps) for fps in ("24000/1001", "24", "25", "30000/1001", "30"))


class VideoError(Exception):
    """Written for the owner."""


class StoppedError(Exception):
    """The owner stopped it."""


def expected_size(facts: Facts, size: int, quality: Quality) -> int:
    if facts.ready:
        return size
    kbps = SIZES[quality][2] + (AUDIO_KBPS if facts.audio_index is not None else 0)
    return int(facts.duration_ms * kbps / 8 * 1.02)


def _shape(facts: Facts, quality: Quality) -> tuple[int, int]:
    """Fits inside the size, keeps its proportions, and is never made larger."""
    widest, tallest, _ = SIZES[quality]
    scale = min(Fraction(1), Fraction(widest, facts.width), Fraction(tallest, facts.height))
    return tuple(max(2, int(side * scale) // 2 * 2) for side in (facts.width, facts.height))  # type: ignore[return-value]


def _speed(facts: Facts) -> Fraction:
    """Halved until it's low enough, so that motion stays even."""
    fps = Fraction(facts.fps)
    while fps > FASTEST:
        fps /= 2
    # Some files round their clock, which leaves an odd fraction beside the real rate.
    return next((usual for usual in USUAL_FPS if abs(usual - fps) < usual / 1000), fps)


def _picture(facts: Facts, quality: Quality) -> list[str]:
    if facts.picture_fits:
        return ["-c:v", "copy"]
    width, height = _shape(facts, quality)
    kbps = SIZES[quality][2]
    steps = [
        *(["yadif"] if facts.interlaced else []),
        f"scale={width}:{height}:flags=lanczos",
        "setsar=1",
        f"fps={_speed(facts)}",
    ]
    return [
        *("-c:v", "libx264", "-profile:v", "baseline", "-level:v", "3.0"),
        *("-pix_fmt", "yuv420p", "-preset", "medium", "-b:v", f"{kbps}k"),
        *("-maxrate", f"{kbps * 2}k", "-bufsize", f"{kbps * 4}k", "-vf", ",".join(steps)),
    ]


def _sound(facts: Facts) -> list[str]:
    if facts.audio_index is None:
        return ["-an"]
    how = (
        ["-c:a", "copy"]
        if facts.sound_fits
        else ["-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k", "-ac", "2", "-ar", str(HIGHEST_RATE)]
    )
    return ["-map", f"0:{facts.audio_index}", *how]


def make(
    source: Path,
    target: Path,
    facts: Facts,
    quality: Quality,
    *,
    title: str,
    artist: str,
    ffmpeg: Path,
    ffprobe: Path,
    progress: Callable[[int], None],
    cancel: threading.Event,
) -> None:
    """Write a copy the iPod can play, and check it. What already fits is copied, not redone.

    `progress` gets how many milliseconds are done. If anything goes wrong, nothing is left.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    command = [
        *(str(ffmpeg), "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file,pipe"),
        *("-f", DEMUXERS[source.suffix.lower()], "-i", str(source)),
        *("-map", f"0:{facts.video_index}", *_picture(facts, quality), *_sound(facts)),
        *("-map_metadata", "-1", "-map_chapters", "-1"),
        *("-metadata", f"title={title}", "-metadata", f"artist={artist}"),
        *("-movflags", "+faststart", "-progress", "pipe:1", "-nostats", "-f", "ipod"),
        str(target),
    ]
    try:
        _run(command, target, progress, cancel)
        made = read_video(target, ffprobe)
        if not made.ready:
            raise VideoError("The converted video isn't one the iPod can play.")
        if abs(made.duration_ms - facts.duration_ms) > LENGTH_TOLERANCE_MS:
            raise VideoError("This video stops early or is damaged.")
    except (OSError, UnreadableVideoError) as error:
        target.unlink(missing_ok=True)
        raise VideoError(
            "This video couldn't be converted. "
            f"Check that it plays, and that this {COMPUTER} has space."
        ) from error
    except BaseException:
        with suppress(OSError):
            target.unlink(missing_ok=True)
        raise


def _run(
    command: list[str], target: Path, progress: Callable[[int], None], cancel: threading.Event
) -> None:
    # Its complaints go to a file: an unread pipe would fill up and stop a long conversion.
    with (
        tempfile.TemporaryFile() as complaints,
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=complaints,
            creationflags=NO_WINDOW,
        ) as running,
    ):
        assert running.stdout
        try:
            for line in running.stdout:
                if cancel.is_set():
                    raise StoppedError
                name, _, value = line.decode("ascii", "replace").strip().partition("=")
                if name == "out_time_us" and value.isdigit():
                    progress(int(value) // 1000)
                elif name == "total_size" and value.isdigit() and int(value) > BIGGEST_FILE:
                    raise VideoError(TOO_BIG)
        except BaseException:
            stop_program(running)
            raise
        if running.wait():
            complaints.seek(0)
            said = complaints.read(2000).decode("utf-8", "replace")
            raise VideoError("This video couldn't be converted. Check that it plays.") from (
                RuntimeError(said)
            )
    if target.stat().st_size > BIGGEST_FILE:
        raise VideoError(TOO_BIG)
