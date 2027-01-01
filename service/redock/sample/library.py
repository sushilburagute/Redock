"""A made-up music folder to go with the made-up iPod, with realistic untidiness."""

import os
import random
import re
import time
from pathlib import Path
from typing import Any

from redock.engine.contract import DeviceLibrary, MediaKind
from redock.sample.music import make_cover, write_mp3

NEW_ALBUM = ("Glass Weather", "Nadia Okafor", "Electronic", 2025)
NEW_TITLES = ("Barometer", "Cold Front", "Petrichor", "Isobar", "Dew Point", "Clearing Late")


def _name(text: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", text).strip(" .") or "Unknown"


def write_library(folder: Path, device: DeviceLibrary, *, seed: int = 1) -> None:
    """Write a master library that mostly, but not exactly, matches the iPod."""
    rng = random.Random(seed)
    music = [track for track in device.tracks if track.kind is MediaKind.MUSIC]
    albums = sorted({track.album for track in music})
    no_cover = set(rng.sample(albums, max(1, len(albums) // 12)))
    compilations = sorted({track.album for track in music if track.compilation})
    split = set(compilations[: max(1, len(compilations) // 3)])
    covers: dict[str, bytes] = {}

    for index, track in enumerate(music):
        if index % 97 == 50:
            continue  # only on the iPod
        cover = None
        if track.album not in no_cover:
            cover = covers.setdefault(track.album, make_cover(track.album))
        tags: dict[str, Any] = {
            "title": track.title,
            "artist": track.artist,
            "album": track.album,
            "album_artist": track.album_artist,
            "composer": track.composer,
            "genre": track.genre,
            "year": track.year,
            "track_number": track.track_number,
            "disc_number": track.disc_number,
            "compilation": track.compilation,
        }
        if track.album in split:
            tags["album_artist"] = track.artist.split(",")[0]
        if index % 41 == 7:
            tags["genre"] = ""
        if index % 53 == 11:
            tags["year"] = 0
        if index % 61 == 13:
            tags["title"] += " (Remastered)"
        if index % 89 == 17:
            tags["artist"] = track.artist.upper()
        if index % 101 == 19:
            tags["title"] = f"{track.title}  "
        name = _name(f"{track.track_number:02} {tags['title']}")
        place = folder / _name(track.album_artist or track.artist) / _name(track.album)
        write_mp3(
            place / f"{name}.mp3",
            audio=str(track.track_id),
            duration_ms=track.duration_ms,
            bitrate_kbps=track.bitrate_kbps,
            cover=cover,
            **tags,
        )
        if index % 73 == 23:
            tags["album"] = "Singles"
            write_mp3(
                folder / "Loose songs" / _name(f"{track.artist} - {track.title}.mp3"),
                audio=str(track.track_id),
                duration_ms=track.duration_ms,
                bitrate_kbps=track.bitrate_kbps,
                cover=cover,
                **tags,
            )
        if index % 79 == 29:
            tags["title"] = f"{track.title} (Live)"
            write_mp3(
                folder / "Loose songs" / _name(f"{track.artist} - {track.title} (Live).mp3"),
                audio=f"live {track.track_id}",
                duration_ms=track.duration_ms + 31_000,
                bitrate_kbps=192,
                **tags,
            )

    album, artist, genre, year = NEW_ALBUM
    for number, title in enumerate(NEW_TITLES, start=1):
        write_mp3(
            folder / artist / album / f"{number:02} {title}.mp3",
            audio=title,
            duration_ms=rng.randint(150_000, 330_000),
            title=title,
            artist=artist,
            album=album,
            album_artist=artist,
            genre=genre,
            year=year,
            track_number=number,
            disc_number=1,
            cover=make_cover(album),
        )
    (folder / "Loose songs").mkdir(parents=True, exist_ok=True)
    # Collected over the years, an album at a time. The new album came today.
    for place in sorted({file.parent for file in folder.rglob("*.mp3")}):
        days = 0 if place.name == album else random.Random(place.name).expovariate(1 / 200)
        for file in place.glob("*.mp3"):
            os.utime(file, (time.time() - days * 86_400,) * 2)
    (folder / "Loose songs" / "damaged.mp3").write_bytes(b"not really music" * 40)
