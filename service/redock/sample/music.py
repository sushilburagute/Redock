"""Makes small, valid, silent music files with any length, tags and cover."""

import io
import random
import struct
from pathlib import Path

from mutagen.id3 import (
    APIC,
    TALB,
    TCMP,
    TCOM,
    TCON,
    TDRC,
    TIT2,
    TPE1,
    TPE2,
    TPOS,
    TRCK,
)
from mutagen.mp3 import MP3
from PIL import Image, ImageDraw

FRAME_BYTES = 417
FRAME_MS = 1152 / 44.1


def write_mp3(
    path: Path,
    *,
    audio: str,
    duration_ms: int = 200_000,
    bitrate_kbps: int = 320,
    title: str = "",
    artist: str = "",
    album: str = "",
    album_artist: str = "",
    composer: str = "",
    genre: str = "",
    year: int = 0,
    track_number: int = 0,
    disc_number: int = 0,
    compilation: bool = False,
    cover: bytes | None = None,
) -> None:
    """Write an MP3 of a few kilobytes whose header claims the length and bitrate given.

    Files made with the same `audio` text hold identical audio.
    """
    header = b"\xff\xfb\x90\x00"  # MPEG-1 Layer III, 128 kbps, 44.1 kHz, stereo
    frames = round(duration_ms / FRAME_MS)
    info = b"Info" + struct.pack(">III", 3, frames, duration_ms * bitrate_kbps // 8)
    first = (header + bytes(32) + info).ljust(FRAME_BYTES, b"\0")
    # Padding after the silent frames' data, where a decoder ignores it.
    mark = random.Random(audio).randbytes(64)
    silent = [header + bytes(FRAME_BYTES - 4 - len(mark)) + mark for _ in range(6)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(first + b"".join(silent))

    file = MP3(path)
    file.add_tags()
    tags = file.tags
    assert tags is not None
    for frame, value in (
        (TIT2, title),
        (TPE1, artist),
        (TALB, album),
        (TPE2, album_artist),
        (TCOM, composer),
        (TCON, genre),
        (TDRC, year),
        (TRCK, track_number),
        (TPOS, disc_number),
        (TCMP, int(compilation)),
    ):
        if value:
            tags.add(frame(encoding=3, text=[str(value)]))
    if cover:
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="", data=cover))
    file.save()


def make_cover(name: str, size: int = 500) -> bytes:
    """A plain printed-sleeve sort of cover, different for each name."""
    rng = random.Random(name)
    hue = rng.randrange(360)
    paper = f"hsl({hue}, {rng.randint(18, 60)}%, {rng.randint(22, 80)}%)"
    ink = f"hsl({(hue + rng.choice((25, 150, 180, 205))) % 360}, {rng.randint(40, 80)}%, 45%)"
    other = f"hsl({(hue + 40) % 360}, 30%, {rng.choice((12, 92))}%)"
    image = Image.new("RGB", (size, size), paper)
    draw = ImageDraw.Draw(image)
    match rng.randrange(5):
        case 0:
            r = size * rng.uniform(0.2, 0.42)
            x, y = size * rng.uniform(0.35, 0.65), size * rng.uniform(0.35, 0.65)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=ink)
        case 1:
            bars = rng.randint(3, 9)
            for i in range(bars):
                left = size * i / bars
                top = size * rng.uniform(0.1, 0.85)
                draw.rectangle((left, top, left + size / bars * 0.7, size), fill=ink)
        case 2:
            edge = size * rng.uniform(0.3, 0.7)
            draw.polygon(((0, size), (size, size), (size, edge), (0, size - edge)), fill=ink)
        case 3:
            for ring in range(rng.randint(4, 8), 0, -1):
                r = size * ring / 12
                centre = size / 2
                draw.ellipse(
                    (centre - r, size - r, centre + r, size + r),
                    fill=ink if ring % 2 else other,
                )
        case _:
            split = size * rng.uniform(0.3, 0.7)
            draw.rectangle((0, 0, split, size), fill=ink)
            draw.rectangle((split, 0, size, size * 0.3), fill=other)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()
