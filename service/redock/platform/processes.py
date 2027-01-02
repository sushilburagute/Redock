"""Finds other apps that could change the iPod at the same time as Redock."""

import ctypes
import os
import sys
from collections.abc import Iterable

_APPS = {
    "itunes.exe": "iTunes",
    "appledevices.exe": "Apple Devices",
    "ampdevicesagent.exe": "Apple Devices",
    "iopenpod.exe": "iOpenPod",
    # On a Mac.
    "music": "Music",
    "tv": "TV",
    "iopenpod": "iOpenPod",
}
"""Programs that write to an iPod. iTunesHelper only waits for one, so it isn't here.

Finder syncs iPods on a Mac, and nobody can close it. The setup guide says how to stop it from
syncing by itself.
"""


_HELPER = "ituneshelper.exe"
"""Opens iTunes as soon as an iPod is connected, and iTunes may then sync over everything."""


def itunes_opens_by_itself() -> bool:
    """Whether the program that starts iTunes when an iPod is connected is running."""
    return any(item.casefold() == _HELPER for item in _running_programs())


def conflicting_apps() -> list[str]:
    """Return the names of running apps the owner should close before a change."""
    return friendly_names(_running_programs())


def friendly_names(programs: Iterable[str]) -> list[str]:
    """Name the conflicting apps among these program files, each once."""
    return sorted({_APPS[name] for item in programs if (name := item.casefold()) in _APPS})


def _running_programs() -> list[str]:
    if sys.platform == "darwin":
        return _running_on_mac()
    if sys.platform != "win32":
        return []
    from ctypes import wintypes

    class ProcessEntry(ctypes.Structure):
        _fields_ = (
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * wintypes.MAX_PATH),
        )

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessEntry))
    kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessEntry))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

    processes_only = 0x00000002
    snapshot = kernel32.CreateToolhelp32Snapshot(processes_only, 0)
    if snapshot == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = ProcessEntry()
        entry.dwSize = ctypes.sizeof(ProcessEntry)
        names = []
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names.append(entry.szExeFile)
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        return names
    finally:
        kernel32.CloseHandle(snapshot)


def _running_on_mac() -> list[str]:
    libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    libproc.proc_listallpids.argtypes = (ctypes.c_void_p, ctypes.c_int)
    libproc.proc_pidpath.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
    room = libproc.proc_listallpids(None, 0) + 64  # some may start in between
    ids = (ctypes.c_int * room)()
    count = libproc.proc_listallpids(ids, ctypes.sizeof(ids))
    if count <= 0:
        raise OSError(ctypes.get_errno(), "The running programs couldn't be listed")
    path = ctypes.create_string_buffer(4096)
    return [
        os.fsdecode(path.value).rpartition("/")[2]
        for process in ids[:count]
        if libproc.proc_pidpath(process, path, len(path)) > 0
    ]
