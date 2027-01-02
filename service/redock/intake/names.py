"""Decides where a new song goes, and refuses names that are unsafe or would be lost.

Names and tags come from downloads, so nothing in them is trusted.
"""

import re
from pathlib import Path, PurePosixPath

from redock.library.scan import SKIPPED_FOLDERS
from redock.platform.files import steady_name

_NOT_ALLOWED = re.compile(r'[<>:"/\\|?*]')
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DEVICES = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])", re.I)
MAX_NAME = 255
MAX_PATH = 259
"""Windows and many programs can't open longer paths."""


def target_for(relative: PurePosixPath, album_artist: str, album: str) -> PurePosixPath:
    """Keep an album's own folders. File a loose song under "Artist - Album"."""
    relative = PurePosixPath(steady_name(str(relative)))
    if len(relative.parts) == 1:
        folder = _NOT_ALLOWED.sub("_", steady_name(f"{album_artist} - {album}")).rstrip(". ")
        # Built from text, so a tag can't add folders of its own.
        relative = PurePosixPath(folder, relative.name)
    return relative.with_suffix(".mp3") if relative.suffix.lower() == ".flac" else relative


def is_safe_name(name: str) -> bool:
    return (
        bool(name)
        and len(name) <= MAX_NAME
        and not _UNSAFE.search(name)
        and not name.endswith((" ", "."))
        and not _DEVICES.fullmatch(name.split(".")[0].rstrip())
    )


def target_problem(library: Path, target: PurePosixPath) -> str:
    """Why a song can't go there, or nothing if it can. `library` must be resolved."""
    for name in target.parts:
        if not is_safe_name(name):
            return (
                f"Windows can't use the name “{name[:80]}”. "
                "Rename the song or its folder, or put it in a folder with a simpler name."
            )
    if any(name.startswith(".") for name in target.parts):
        return (
            "Redock treats names that start with a dot as hidden. "
            "Rename the song, or put it in a folder that doesn't start with a dot."
        )
    for name in target.parts[:-1]:
        if name.casefold() in SKIPPED_FOLDERS:
            return f"Redock doesn't look for songs in folders called “{name}”. Rename it."
    path = library / target
    if len(str(path)) > MAX_PATH:
        return "The song's folder and file names are too long. Shorten them."
    if not path.resolve().is_relative_to(library):
        return "That folder in your library is a link to somewhere else. Rename this one."
    return ""
