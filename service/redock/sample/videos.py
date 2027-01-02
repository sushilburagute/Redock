"""A few made-up videos, for trying the app and for tests. Needs FFmpeg."""

import subprocess
from pathlib import Path

from redock.platform.tools import NO_WINDOW

_FITS = "-c:v libx264 -profile:v baseline -level:v 3.0 -pix_fmt yuv420p -b:v 300k".split()
_AAC = "-c:a aac -b:a 96k -ac 2".split()

# Name, picture, seconds, and how it's stored.
_VIDEOS: tuple[tuple[str, str, int, list[str]], ...] = (
    (
        "Films/The Long Ferry 1080p BluRay.mkv",
        "color=c=0x24506b:size=160x90:rate=2",
        1000,
        ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "ac3"],
    ),
    (
        "Shows/Signal Hill/Season 1/Signal.Hill.S01E02.Night.Shift.720p.mkv",
        "testsrc2=size=854x480:rate=24",
        6,
        ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac"],
    ),
    (
        "Clips/Mira Solene - Prism.mp4",
        "testsrc2=size=1280x720:rate=60000/1001",
        4,
        ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-ac", "2"],
    ),
    (
        "Clips/The Copper Foxes - Red Door.m4v",
        "testsrc2=size=320x240:rate=15",
        4,
        [*_FITS, *_AAC],
    ),
)
BROKEN = "Clips/Half a download.mp4"


def write_videos(folder: Path, ffmpeg: Path) -> None:
    for name, picture, seconds, options in _VIDEOS:
        make_video(folder / name, ffmpeg, picture, seconds, *options)
    (folder / BROKEN).write_bytes(b"not a video")


def make_video(
    path: Path, ffmpeg: Path, picture: str, seconds: float, *options: str, sound: bool = True
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tone = ["-f", "lavfi", "-i", "sine=frequency=330:sample_rate=44100"] if sound else []
    subprocess.run(
        [
            *(str(ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", picture, *tone),
            *("-t", str(seconds), *options, str(path)),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
        creationflags=NO_WINDOW,
    )
    return path
