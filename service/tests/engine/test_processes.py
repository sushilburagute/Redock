import sys
from pathlib import Path

import pytest

from redock.platform import processes


def test_conflicting_apps_are_named_once() -> None:
    running = ["AppleDevices.exe", "AMPDevicesAgent.exe", "iTunes.exe", "iOpenPod.exe"]
    assert processes.friendly_names(running) == ["Apple Devices", "iOpenPod", "iTunes"]


def test_background_helpers_are_not_conflicts() -> None:
    running = ["iTunesHelper.exe", "AppleMobileDeviceService.exe", "explorer.exe"]
    assert processes.friendly_names(running) == []


@pytest.mark.skipif(sys.platform != "win32", reason="lists Windows processes")
def test_running_programs_include_this_one() -> None:
    names = {name.casefold() for name in processes._running_programs()}
    assert Path(sys.executable).name.casefold() in names
    assert isinstance(processes.conflicting_apps(), list)
