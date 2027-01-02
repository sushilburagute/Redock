"""Asks macOS which drive a path is on, and for that drive's own ID."""

import ctypes
import os
import uuid
from pathlib import Path


class StatFS(ctypes.Structure):
    """`struct statfs` with 64-bit inodes, from <sys/mount.h>."""

    _fields_ = (
        ("f_bsize", ctypes.c_uint32),
        ("f_iosize", ctypes.c_int32),
        ("f_counts", ctypes.c_uint64 * 5),
        ("f_fsid", ctypes.c_int32 * 2),
        ("f_owner", ctypes.c_uint32),
        ("f_type", ctypes.c_uint32),
        ("f_flags", ctypes.c_uint32),
        ("f_fssubtype", ctypes.c_uint32),
        ("f_fstypename", ctypes.c_char * 16),
        ("f_mntonname", ctypes.c_char * 1024),
        ("f_mntfromname", ctypes.c_char * 1024),
        ("f_reserved", ctypes.c_uint32 * 8),
    )


class AttrList(ctypes.Structure):
    """`struct attrlist`, from <sys/attr.h>."""

    _fields_ = (
        ("bitmapcount", ctypes.c_uint16),
        ("reserved", ctypes.c_uint16),
        ("commonattr", ctypes.c_uint32),
        ("volattr", ctypes.c_uint32),
        ("dirattr", ctypes.c_uint32),
        ("fileattr", ctypes.c_uint32),
        ("forkattr", ctypes.c_uint32),
    )


class UuidAnswer(ctypes.Structure):
    _fields_ = (("length", ctypes.c_uint32), ("value", ctypes.c_ubyte * 16))


_ATTR_BIT_MAP_COUNT = 5
_ATTR_VOL_INFO = 0x80000000
_ATTR_VOL_UUID = 0x00040000


def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(None, use_errno=True)


def mount_point(path: Path) -> Path | None:
    """None if nothing is there, as when its drive is unplugged."""
    libc = _libc()
    try:
        statfs = getattr(libc, "statfs$INODE64")  # Intel Macs keep an older one as "statfs"
    except AttributeError:
        statfs = libc.statfs
    statfs.argtypes = (ctypes.c_char_p, ctypes.POINTER(StatFS))
    found = StatFS()
    if statfs(os.fsencode(path), ctypes.byref(found)) != 0:
        return None
    return Path(os.fsdecode(found.f_mntonname))


def volume_uuid(mounted: Path) -> str | None:
    """None for drives that have no ID, such as some on a network."""
    libc = _libc()
    libc.getattrlist.argtypes = (
        ctypes.c_char_p,
        ctypes.POINTER(AttrList),
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_uint32,
    )
    wanted = AttrList(bitmapcount=_ATTR_BIT_MAP_COUNT, volattr=_ATTR_VOL_INFO | _ATTR_VOL_UUID)
    answer = UuidAnswer()
    size = ctypes.sizeof(answer)
    failed = libc.getattrlist(
        os.fsencode(mounted), ctypes.byref(wanted), ctypes.byref(answer), size, 0
    )
    value = bytes(answer.value)
    if failed or answer.length < size or not any(value):
        return None
    return str(uuid.UUID(bytes=value))
