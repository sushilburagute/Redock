"""Reads one music file: its tags, its cover and a hash of the audio alone.

Nothing here opens a file for writing.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.id3 import ID3
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4

SUPPORTED = {".mp3": "mp3", ".m4a": "m4a", ".flac": "flac"}
LISTED_ONLY = {".wav": "wav"}
CHUNK = 1 << 20


class UnreadableAudioError(Exception):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioFile:
    audio_hash: str
    title: str = ""
    artist: str = ""
    album: str = ""
    album_artist: str = ""
    composer: str = ""
    genre: str = ""
    year: int = 0
    track_number: int = 0
    disc_number: int = 0
    compilation: bool = False
    duration_ms: int = 0
    bitrate_kbps: int = 0
    artwork: bytes | None = None

    @property
    def artwork_hash(self) -> str:
        return hashlib.sha256(self.artwork).hexdigest()[:32] if self.artwork else ""


def read_audio(path: Path) -> AudioFile:
    """Read tags, cover and audio hash. Raises UnreadableAudioError for damaged files."""
    try:
        match path.suffix.lower():
            case ".mp3":
                return _read_mp3(path)
            case ".m4a":
                return _read_m4a(path)
            case ".flac":
                return _read_flac(path)
    except (MutagenError, ValueError, EOFError, IndexError) as error:
        raise UnreadableAudioError(
            "This file is damaged or isn't really audio. Replace it with a good copy."
        ) from error
    raise UnreadableAudioError("Redock can't play this kind of file on an iPod.")


def read_artwork(path: Path) -> bytes | None:
    try:
        match path.suffix.lower():
            case ".mp3":
                return _mp3_artwork(MP3(path).tags)
            case ".m4a":
                return _m4a_artwork(MP4(path))
            case ".flac":
                return _flac_artwork(FLAC(path))
    except (MutagenError, OSError):
        return None
    return None


def _read_mp3(path: Path) -> AudioFile:
    audio = MP3(path)
    tags: Any = audio.tags
    info: Any = audio.info

    def text(*frames: str) -> str:
        for frame in frames:
            if tags is not None and (found := tags.get(frame)):
                return _joined(found.text)
        return ""

    return AudioFile(
        audio_hash=_mp3_audio_hash(path),
        title=text("TIT2"),
        artist=text("TPE1"),
        album=text("TALB"),
        album_artist=text("TPE2"),
        composer=text("TCOM"),
        # Loading already turned numbers into names. `.genres` would do it a second time
        # and read a genre called "(4) Friends" as number 4.
        genre=", ".join(filter(None, tags["TCON"].text)) if tags and "TCON" in tags else "",
        year=_year(text("TDRC", "TYER", "TDOR")),
        track_number=_number(text("TRCK")),
        disc_number=_number(text("TPOS")),
        compilation=text("TCMP") == "1",
        duration_ms=round(info.length * 1000),
        bitrate_kbps=round(info.bitrate / 1000),
        artwork=_mp3_artwork(tags),
    )


def _read_m4a(path: Path) -> AudioFile:
    audio = MP4(path)
    tags: Any = audio.tags or {}
    info: Any = audio.info

    def first_number(key: str) -> int:
        pair = (tags.get(key) or [(0, 0)])[0]
        return int(pair[0] or 0)

    return AudioFile(
        audio_hash=_m4a_audio_hash(path),
        title=_joined(tags.get("\xa9nam")),
        artist=_joined(tags.get("\xa9ART")),
        album=_joined(tags.get("\xa9alb")),
        album_artist=_joined(tags.get("aART")),
        composer=_joined(tags.get("\xa9wrt")),
        genre=_joined(tags.get("\xa9gen")),
        year=_year(_joined(tags.get("\xa9day"))),
        track_number=first_number("trkn"),
        disc_number=first_number("disk"),
        compilation=bool(tags.get("cpil")),
        duration_ms=round(info.length * 1000),
        bitrate_kbps=round(info.bitrate / 1000),
        artwork=_m4a_artwork(audio),
    )


def _read_flac(path: Path) -> AudioFile:
    audio = FLAC(path)
    tags: Any = audio.tags or {}
    info: Any = audio.info
    return AudioFile(
        audio_hash=f"flac:{info.md5_signature:032x}"
        if info.md5_signature
        else _flac_audio_hash(path),
        title=_joined(tags.get("title")),
        artist=_joined(tags.get("artist")),
        album=_joined(tags.get("album")),
        album_artist=_joined(tags.get("albumartist")),
        composer=_joined(tags.get("composer")),
        genre=_joined(tags.get("genre")),
        year=_year(_joined(tags.get("date"))),
        track_number=_number(_joined(tags.get("tracknumber"))),
        disc_number=_number(_joined(tags.get("discnumber"))),
        compilation=_joined(tags.get("compilation")) == "1",
        duration_ms=round(info.length * 1000),
        bitrate_kbps=round(info.bitrate / 1000),
        artwork=_flac_artwork(audio),
    )


def _mp3_artwork(tags: ID3 | None) -> bytes | None:
    pictures: list[Any] = tags.getall("APIC") if tags is not None else []
    front = next((p for p in pictures if p.type == 3), pictures[0] if pictures else None)
    return bytes(front.data) if front and front.data else None


def _m4a_artwork(audio: MP4) -> bytes | None:
    tags: Any = audio.tags or {}
    covers = tags.get("covr")
    return bytes(covers[0]) if covers else None


def _flac_artwork(audio: FLAC) -> bytes | None:
    pictures: Any = audio.pictures
    front = next((p for p in pictures if p.type == 3), pictures[0] if pictures else None)
    return bytes(front.data) if front and front.data else None


def _joined(values: Any) -> str:
    return "; ".join(text for value in values or () if (text := str(value).strip("\0")))


def _number(text: str) -> int:
    found = re.match(r"\s*(\d{1,5})", text)
    return int(found[1]) if found else 0


def _year(text: str) -> int:
    found = re.search(r"\d{4}", text)
    return int(found[0]) if found else 0


# --- Audio hashes -----------------------------------------------------------------


def _feed(digest: Any, file: IO[bytes], start: int, end: int) -> None:
    file.seek(start)
    left = end - start
    while left > 0 and (chunk := file.read(min(CHUNK, left))):
        digest.update(chunk)
        left -= len(chunk)


def _mp3_audio_hash(path: Path) -> str:
    """Hash between the tags: after any ID3v2, before any APE, Lyrics3 and ID3v1."""
    end = path.stat().st_size
    start = 0
    with open(path, "rb") as file:
        while True:
            file.seek(start)
            header = file.read(10)
            if len(header) < 10 or header[:3] != b"ID3":
                break
            size = 0
            for byte in header[6:10]:
                size = size << 7 | byte & 0x7F
            start += 10 + size + (10 if header[5] & 0x10 else 0)
        end = _before_trailing_tags(file, start, end)
        digest = hashlib.sha256()
        _feed(digest, file, start, end)
    return f"mp3:{digest.hexdigest()}"


def _flac_audio_hash(path: Path) -> str:
    """Hash everything after the metadata, for files whose encoder left out the checksum."""
    with open(path, "rb") as file:
        header = file.read(10)
        position = 4
        if header[:3] == b"ID3":
            for shift, byte in zip((21, 14, 7, 0), header[6:10], strict=True):
                position += (byte & 0x7F) << shift
            position += 10
        last = False
        while not last:
            file.seek(position)
            block = file.read(4)
            last = not block or bool(block[0] & 0x80)
            position += 4 + int.from_bytes(block[1:], "big")
        end = _before_trailing_tags(file, position, path.stat().st_size)
        digest = hashlib.sha256()
        _feed(digest, file, position, end)
    return f"flac-frames:{digest.hexdigest()}"


def _before_trailing_tags(file: IO[bytes], start: int, end: int) -> int:
    def tail(length: int) -> bytes:
        if end - length < start:
            return b""
        file.seek(end - length)
        return file.read(length)

    # Programs append these in any order, so keep going until none is left.
    while True:
        before = end
        if tail(128)[:3] == b"TAG":
            end -= 128
        lyrics = tail(15)
        if lyrics[6:] == b"LYRICS200" and lyrics[:6].isdigit():
            end = max(start, end - 15 - int(lyrics[:6]))
        ape = tail(32)
        if ape[:8] == b"APETAGEX":
            size = int.from_bytes(ape[12:16], "little")
            has_header = int.from_bytes(ape[20:24], "little") & 0x80000000
            end = max(start, end - size - (32 if has_header else 0))
        if end == before:
            return end


def _m4a_audio_hash(path: Path) -> str:
    """Hash the media data boxes. Tags live in other boxes."""
    size = path.stat().st_size
    digest = hashlib.sha256()
    found = False
    with open(path, "rb") as file:
        position = 0
        while position + 8 <= size:
            file.seek(position)
            header = file.read(16)
            length = int.from_bytes(header[:4], "big")
            body = 8
            if length == 1:
                length = int.from_bytes(header[8:16], "big")
                body = 16
            elif length == 0:
                length = size - position
            if length < body:
                break
            if header[4:8] == b"mdat":
                found = True
                _feed(digest, file, position + body, min(position + length, size))
            position += length
    if not found:
        raise ValueError("no audio in this file")
    return f"m4a:{digest.hexdigest()}"
