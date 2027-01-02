"""Drives: what is connected, and which one a folder is on."""

import stat
import string
import sys
from pathlib import Path, PurePath
from typing import Protocol

_MAC_DRIVES = "/Volumes"


class Drives(Protocol):
    def volume_id(self, path: Path) -> str | None:
        """A drive's own ID, which stays the same when its letter or name changes."""
        ...

    def roots(self) -> list[Path]:
        """Every connected drive."""
        ...

    def is_hidden(self, path: Path) -> bool: ...


def native_drives() -> Drives:
    return MacDrives() if sys.platform == "darwin" else WindowsDrives()


def drive_root[P: PurePath](path: P) -> P:
    """Where a path's drive begins, worked out from the path, so it may be unplugged."""
    if len(path.parts) > 2 and path.as_posix().startswith(f"{_MAC_DRIVES}/"):
        return type(path)(*path.parts[:3])
    return type(path)(path.anchor)


class WindowsDrives:
    def volume_id(self, path: Path) -> str | None:
        if sys.platform != "win32":
            return None
        import ctypes

        serial = ctypes.c_ulong()
        found = ctypes.windll.kernel32.GetVolumeInformationW(
            path.anchor, None, 0, ctypes.byref(serial), None, None, None, 0
        )
        return f"{serial.value:08x}" if found else None

    def roots(self) -> list[Path]:
        if sys.platform != "win32":
            return []
        import ctypes

        mask = ctypes.windll.kernel32.GetLogicalDrives()
        return [
            Path(f"{letter}:\\")
            for bit, letter in enumerate(string.ascii_uppercase)
            if mask >> bit & 1
        ]

    def is_hidden(self, path: Path) -> bool:
        if path.name.startswith("."):
            return True
        if sys.platform != "win32":
            return False
        hidden_or_system = 0x2 | 0x4
        return bool(path.stat().st_file_attributes & hidden_or_system)


class MacDrives:
    def volume_id(self, path: Path) -> str | None:
        """Asked at every status check, so this asks the system itself, not `diskutil`."""
        if sys.platform != "darwin":
            return None
        from redock.platform.mac_volume import mount_point, volume_uuid

        mounted = mount_point(path)
        return volume_uuid(mounted) if mounted else None

    def roots(self) -> list[Path]:
        try:
            found = sorted(Path(_MAC_DRIVES).iterdir())
        except OSError:
            return []
        # The Mac's own disk is listed as a link to "/".
        return [Path("/"), *(p for p in found if not p.is_symlink() and p.is_mount())]

    def is_hidden(self, path: Path) -> bool:
        # Macs also leave "._" files beside songs on drives from Windows.
        if path.name.startswith("."):
            return True
        flags: int = getattr(path.stat(), "st_flags", 0)
        return bool(flags & stat.UF_HIDDEN)
