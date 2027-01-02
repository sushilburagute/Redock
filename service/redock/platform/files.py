"""File operations that differ between Windows and a Mac."""

import errno
import os
import sys
import unicodedata
from pathlib import Path


def rename_new(source: Path, target: Path) -> None:
    """Rename a file, and fail if something already has the new name.

    Windows always refuses. Everywhere else a plain rename silently replaces the other file.
    """
    if sys.platform == "win32":
        os.rename(source, target)
        return
    if sys.platform == "darwin" and _rename_exclusively(source, target):
        return
    # FAT and exFAT drives can't do it in one step, so this leaves a very short gap.
    if os.path.lexists(target):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target))
    os.rename(source, target)


def _rename_exclusively(source: Path, target: Path) -> bool:
    """False if this drive can't do it."""
    import ctypes

    exclusive = 0x4
    libc = ctypes.CDLL(None, use_errno=True)
    libc.renamex_np.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
    if libc.renamex_np(os.fsencode(source), os.fsencode(target), exclusive) == 0:
        return True
    number = ctypes.get_errno()
    if number in (errno.ENOTSUP, errno.EINVAL):
        return False
    raise OSError(number, os.strerror(number), str(target))


def force_to_drive(descriptor: int) -> None:
    """Wait until a file is really on its drive. A Mac's fsync stops at the drive's memory."""
    if sys.platform == "darwin":
        import fcntl

        try:
            fcntl.fcntl(descriptor, fcntl.F_FULLFSYNC)
            return
        except OSError:
            pass  # some drives don't have it
    os.fsync(descriptor)


def steady_name(name: str) -> str:
    """One spelling for a name. Some drives on a Mac hand back é as e and an accent."""
    return unicodedata.normalize("NFC", name) if sys.platform == "darwin" else name
