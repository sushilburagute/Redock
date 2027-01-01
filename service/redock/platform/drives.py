"""Drives: what is connected, and which one a folder is on."""

import string
import sys
from pathlib import Path
from typing import Protocol


class Drives(Protocol):
    def volume_id(self, path: Path) -> str | None:
        """A drive's own ID, which stays the same when its letter changes."""
        ...

    def roots(self) -> list[Path]:
        """Every connected drive."""
        ...

    def is_hidden(self, path: Path) -> bool: ...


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
