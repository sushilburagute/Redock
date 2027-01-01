"""What a video file holds, and whether the iPod could play it as it is. Only reads."""

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

# Naming the format stops a disguised playlist from opening other files.
DEMUXERS = {
    ".mp4": "mov",
    ".m4v": "mov",
    ".mov": "mov",
    ".mkv": "matroska",
    ".webm": "matroska",
    ".avi": "avi",
    ".wmv": "asf",
    ".mpg": "mpeg",
    ".mpeg": "mpeg",
    ".ts": "mpegts",
    ".m2ts": "mpegts",
    ".flv": "flv",
}
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

# The limits of an iPod Classic 6th gen, as the engine reports them.
WIDEST, TALLEST, FASTEST = 640, 480, 30
MOST_BPS, MOST_AUDIO_BPS, HIGHEST_RATE = 2_500_000, 160_000, 48_000
HIGHEST_LEVEL = 30
UNREADABLE = "Redock can't read this video. It may be damaged or still downloading."


class UnreadableVideoError(Exception):
    """Written for the owner."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Facts:
    duration_ms: int
    width: int
    """As it's shown, after turning it and allowing for pixels that aren't square."""
    height: int
    fps: str
    """A fraction, like "30000/1001", because many videos don't have a whole number."""
    video_index: int
    audio_index: int | None
    picture_fits: bool
    """The iPod can play the picture as it is."""
    sound_fits: bool
    interlaced: bool
    audio_tracks: int
    subtitles: bool
    title: str = ""
    artist: str = ""

    @property
    def ready(self) -> bool:
        return self.picture_fits and self.sound_fits


def find_ffprobe() -> Path | None:
    found = shutil.which("ffprobe")
    return Path(found) if found else None


def read_video(path: Path, ffprobe: Path) -> Facts:
    try:
        result = subprocess.run(
            [
                *(str(ffprobe), "-v", "error", "-protocol_whitelist", "file"),
                *("-f", DEMUXERS[path.suffix.lower()], "-show_streams", "-show_format"),
                *("-of", "json", str(path)),
            ],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
            creationflags=NO_WINDOW,
        )
        found = json.loads(result.stdout or b"{}")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise UnreadableVideoError(UNREADABLE) from error
    if result.returncode:
        raise UnreadableVideoError(UNREADABLE)
    return _facts(found, path.suffix.lower())


def _facts(found: dict[str, Any], suffix: str) -> Facts:
    streams: list[dict[str, Any]] = found.get("streams", [])
    about = found.get("format", {})
    # A cover counts as a video stream too.
    pictures = [
        s
        for s in streams
        if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
    ]
    sounds = [s for s in streams if s.get("codec_type") == "audio"]
    if not pictures:
        raise UnreadableVideoError("This file has no video in it.")
    picture = _main(pictures)
    sound = _main(sounds) if sounds else None
    try:
        duration = float(picture.get("duration") or about.get("duration") or 0)
        average, nominal = _rate(picture, "avg_frame_rate"), _rate(picture, "r_frame_rate")
    except ValueError as error:
        raise UnreadableVideoError(UNREADABLE) from error
    width, height = int(picture.get("width") or 0), int(picture.get("height") or 0)
    # Some files give a clock speed here instead of a frame rate.
    fps = nominal if 0 < nominal <= 120 else average
    if duration <= 0 or not width or not height or not 0 < fps <= 1000:
        raise UnreadableVideoError(UNREADABLE)

    turn = next(
        (int(d["rotation"]) for d in picture.get("side_data_list", []) if "rotation" in d), 0
    )
    shape = _fraction(picture.get("sample_aspect_ratio", "1:1").replace(":", "/")) or 1
    shown = [max(1, round(width * shape)), height]
    if turn % 180:
        shown.reverse()
    in_mov = DEMUXERS[suffix] == "mov"
    tags = {k.lower(): str(v) for k, v in about.get("tags", {}).items()}
    return Facts(
        duration_ms=int(duration * 1000),
        width=shown[0],
        height=shown[1],
        fps=str(fps),
        video_index=int(picture["index"]),
        audio_index=int(sound["index"]) if sound else None,
        picture_fits=in_mov
        and picture.get("codec_name") == "h264"
        and picture.get("codec_tag_string") == "avc1"
        and picture.get("profile") in ("Baseline", "Constrained Baseline")
        and picture.get("pix_fmt") == "yuv420p"
        and 0 < int(picture.get("level") or 0) <= HIGHEST_LEVEL
        and width <= WIDEST
        and height <= TALLEST
        and nominal == average <= FASTEST
        and not turn
        and 0 < int(picture.get("bit_rate") or 0) <= MOST_BPS,
        sound_fits=sound is None
        or (
            in_mov
            and sound.get("codec_name") == "aac"
            and sound.get("codec_tag_string") == "mp4a"
            and sound.get("profile") == "LC"
            and int(sound.get("channels") or 0) in (1, 2)
            and 0 < int(sound.get("sample_rate") or 0) <= HIGHEST_RATE
            and 0 < int(sound.get("bit_rate") or 0) <= MOST_AUDIO_BPS
        ),
        interlaced=picture.get("field_order", "progressive") in ("tt", "bb", "tb", "bt"),
        audio_tracks=len(sounds),
        subtitles=any(s.get("codec_type") == "subtitle" for s in streams),
        title=tags.get("title", "").strip(),
        artist=tags.get("artist", "").strip(),
    )


def _main(streams: list[dict[str, Any]]) -> dict[str, Any]:
    """The one that plays unless someone picks another."""
    return next((s for s in streams if s.get("disposition", {}).get("default")), streams[0])


def _rate(stream: dict[str, Any], name: str) -> Fraction:
    return _fraction(str(stream.get(name, "0/1"))) or Fraction(0)


def _fraction(text: str) -> Fraction | None:
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError):
        return None
