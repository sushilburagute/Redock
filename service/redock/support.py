"""A file the owner can send to someone who helps them.

It holds versions, the state of things and the log. It leaves out keys, serial numbers, the
names of folders and of the iPod, and everything inside the owner's files. Song names stay
in the log, because a problem is often about one song, and the interface says so.
"""

import re
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path

from redock.core import Redock
from redock.logs import read_log, redact, system_details
from redock.platform.drives import drive_root
from redock.platform.processes import conflicting_apps
from redock.platform.tools import NO_WINDOW
from redock.platform.words import COMPUTER

ORDINARY_NAMES = frozenset({"ipod", "ipod classic"})


def write_support_file(redock: Redock, folder: Path) -> Path:
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("That folder doesn't exist. Choose another one.")
    if (drive_root(folder) / "iPod_Control").is_dir():
        raise ValueError(f"That folder is on an iPod. Choose one on this {COMPUTER}.")
    text = describe(redock)
    name = f"Redock support {time.strftime('%Y-%m-%d %H%M%S')}"
    for number in range(1, 100):
        path = folder / f"{name}{f' ({number})' if number > 1 else ''}.txt"
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(text)
        except FileExistsError:
            continue
        except OSError as error:
            raise ValueError("Redock can't save there. Choose another folder.") from error
        return path
    raise ValueError("Redock can't save there. Choose another folder.")


def describe(redock: Redock) -> str:
    db = redock.db.read()
    device, root = redock.ipod.device, redock.library.root()
    changes = Counter(batch.status for batch in redock.batches.store.all())
    songs = db.execute(
        "SELECT count(*) AS songs, count(problem) AS unreadable FROM track "
        "WHERE missing_since IS NULL"
    ).fetchone()
    lines = [
        system_details(),
        f"Database version {db.execute('PRAGMA user_version').fetchone()[0]}",
        *(f"{tool}: {_version(tool)}" for tool in ("ffmpeg", "fpcalc")),
        "",
        "Library: "
        + (
            f"{'connected' if root.online else 'not connected'}, {songs['songs']} songs, "
            f"{songs['unreadable']} unreadable"
            if root
            else "not chosen"
        ),
        "iPod: "
        + (
            f"{device.generation}, version {device.firmware or 'unknown'}, "
            f"{device.free_bytes / 1e9:.1f} of {device.capacity_bytes / 1e9:.1f} GB free"
            if device
            else "not connected"
        ),
        f"iPod problem: {redock.ipod.problem or 'none'}",
        f"Interrupted: {'yes' if redock.ipod.interrupted else 'no'}",
        f"Programs that could change the iPod: {', '.join(conflicting_apps()) or 'none'}",
        "Changes: " + (", ".join(f"{n} {s}" for s, n in sorted(changes.items())) or "none"),
    ]
    text = "\n".join(lines) + "\n\n--- Log ---\n" + read_log(redock.config.data_dir) + "\n"
    return _hide_names(redock, redact(text))


def _hide_names(redock: Redock, text: str) -> str:
    """Folders and iPods are often named after people."""
    root = redock.library.root()
    places = {
        "music folder": [root.path] if root else [],
        "folder for new music": [found] if (found := redock.intake.inbox()) else [],
        "backup folder": [found] if (found := redock.backups.folder()) else [],
        "video folder": redock.videos.folders(),
    }
    hidden = [
        (written, label)
        for label, paths in places.items()
        for path in paths
        for plain in (redact(str(path)),)
        for written in (plain.replace("\\", "\\\\"), plain, plain.replace("\\", "/"))
    ]
    names = {row["name"].strip() for row in redock.db.read().execute("SELECT name FROM device")}
    if redock.ipod.device:
        names.add(redock.ipod.device.name.strip())
    hidden += [(n, "iPod name") for n in names if n and n.casefold() not in ORDINARY_NAMES]
    # The longest first, so a folder inside another is named for what it is.
    for written, label in sorted(hidden, key=lambda pair: -len(pair[0])):
        pattern = rf"(?<!\w){re.escape(written)}(?!\w)"
        text = re.sub(pattern, f"<{label}>", text, flags=re.I)
    return text


def _version(tool: str) -> str:
    path = shutil.which(tool)
    if path is None:
        return "not installed"
    try:
        said = subprocess.run(
            [path, "-version"],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=10,
            creationflags=NO_WINDOW,
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return "installed, but it doesn't start"
    return (said.splitlines() or ["unknown"])[0]
