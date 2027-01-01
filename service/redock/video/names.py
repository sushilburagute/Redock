"""Guesses what a video is from its name, length and folder. The owner can correct it."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from redock.video.probe import Facts

VideoKind = Literal["movie", "tv_show", "music_video"]
LONGEST_SONG_MS = 15 * 60_000

_EPISODE = re.compile(
    r"^(?P<show>.*?)[\s\-]*\b(?:s(?P<s>\d{1,2})\s*e(?P<e>\d{1,3})|(?P<s2>\d{1,2})x(?P<e2>\d{2,3}))\b"
    r"[\s\-]*(?P<title>.*)$",
    re.I,
)
_SEASON = re.compile(r"^(season|series)\s*\d+$", re.I)
# Where the name ends and a description of the file begins.
_DESCRIPTION = re.compile(
    r"[\s(\[]*\b(?:(?:480|576|720|1080|2160)[pi]|4k|blu-?ray|brrip|bdrip|web-?dl|webrip|hdtv|"
    r"dvdrip|x26[45]|h\s?26[45]|hevc|xvid)\b.*$",
    re.I,
)
_YOUTUBE_ID = re.compile(r"\s*\[[\w-]{11}\]$")


@dataclass(frozen=True, slots=True, kw_only=True)
class Details:
    kind: VideoKind
    title: str
    artist: str = ""
    show: str = ""
    season: int = 0
    episode: int = 0


def guess(path: Path, facts: Facts | None) -> Details:
    name = _tidy(path.stem)
    if found := _EPISODE.match(name):
        show = found["show"] or _show_folder(path)
        season, episode = int(found["s"] or found["s2"]), int(found["e"] or found["e2"])
        return Details(
            kind="tv_show",
            title=found["title"] or f"Episode {episode}",
            show=show,
            season=season,
            episode=episode,
        )
    title, artist = (facts.title, facts.artist) if facts else ("", "")
    if facts and facts.duration_ms < LONGEST_SONG_MS:
        before, dash, after = name.partition(" - ")
        if dash:
            title, artist = title or after, artist or before
        return Details(kind="music_video", title=title or name, artist=artist)
    return Details(kind="movie", title=title or name)


def _tidy(name: str) -> str:
    name = _YOUTUBE_ID.sub("", name)
    if " " not in name:
        name = re.sub(r"[._]+", " ", name)
    return _DESCRIPTION.sub("", name).strip(" -") or name


def _show_folder(path: Path) -> str:
    folder = path.parent
    return (folder.parent if _SEASON.match(folder.name) else folder).name
