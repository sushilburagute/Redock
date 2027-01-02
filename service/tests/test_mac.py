"""The Mac's own code. The parts that ask macOS itself only run on a Mac."""

import os
import sys
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

import pytest

from redock.platform import drives, mac_volume, processes
from redock.platform.files import rename_new, steady_name
from redock.platform.tools import with_folders

on_mac = pytest.mark.skipif(sys.platform != "darwin", reason="asks macOS itself")


@pytest.mark.parametrize(
    ("path", "root"),
    [
        (PurePosixPath("/Volumes/SSD/Music/Album"), PurePosixPath("/Volumes/SSD")),
        (PurePosixPath("/Volumes/SSD"), PurePosixPath("/Volumes/SSD")),
        (PurePosixPath("/Users/someone/Music"), PurePosixPath("/")),
        (PurePosixPath("/Volumes"), PurePosixPath("/")),
        (PureWindowsPath("D:/Music/Album"), PureWindowsPath("D:/")),
    ],
)
def test_a_path_names_its_drive(path: PurePath, root: PurePath) -> None:
    assert drives.drive_root(path) == root


def test_a_rename_never_replaces_another_file(tmp_path: Path) -> None:
    new, taken = tmp_path / "new.mp3", tmp_path / "taken.mp3"
    new.write_bytes(b"new")
    taken.write_bytes(b"taken")
    with pytest.raises(FileExistsError):
        rename_new(new, taken)
    assert (new.read_bytes(), taken.read_bytes()) == (b"new", b"taken")
    rename_new(new, tmp_path / "free.mp3")
    assert (tmp_path / "free.mp3").read_bytes() == b"new"
    assert not new.exists()


def test_both_spellings_of_an_accent_are_one_name_on_a_mac(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert steady_name("Beyonce\u0301/Halo.mp3") == "Beyonc\u00e9/Halo.mp3"


def test_homebrew_comes_after_what_is_already_on_the_path() -> None:
    added = with_folders("/usr/local/bin:/usr/bin", ("/opt/homebrew/bin", "/usr/local/bin"))
    assert added == "/usr/local/bin:/usr/bin:/opt/homebrew/bin"


def test_mac_apps_that_write_to_an_ipod_are_named() -> None:
    running = ["Music", "TV", "iOpenPod", "Finder", "AMPDevicesAgent", "MusicCacheExtension"]
    assert processes.friendly_names(running) == ["Music", "TV", "iOpenPod"]


def test_hidden_files_from_a_mac_are_skipped(tmp_path: Path) -> None:
    song = tmp_path / "song.mp3"
    song.touch()
    assert drives.MacDrives().is_hidden(tmp_path / "._song.mp3")
    assert not drives.MacDrives().is_hidden(song)


def test_the_answers_from_macos_are_read_at_the_right_places() -> None:
    import ctypes

    assert ctypes.sizeof(mac_volume.StatFS) == 2168
    assert mac_volume.StatFS.f_mntonname.offset == 88
    assert ctypes.sizeof(mac_volume.AttrList) == 24
    assert ctypes.sizeof(mac_volume.UuidAnswer) == 20


@on_mac
def test_a_folder_on_this_mac_has_a_steady_drive_id(tmp_path: Path) -> None:
    found = drives.native_drives()
    assert found.volume_id(tmp_path)
    assert found.volume_id(tmp_path) == found.volume_id(Path.home())
    assert found.volume_id(tmp_path / "missing") is None
    assert Path("/") in found.roots()


@on_mac
def test_programs_running_on_this_mac_are_listed() -> None:
    running = processes._running_programs()
    assert len(running) > 20
    assert "launchd" in running or os.path.basename(os.path.realpath(sys.executable)) in running
