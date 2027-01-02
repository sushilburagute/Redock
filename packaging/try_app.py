"""Installs the finished app, opens it, closes it and removes it. Only for GitHub's machines.

On anyone's own computer it would open their real library, so it refuses to run there.
"""

import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from PIL import ImageGrab

BUNDLE = Path(__file__).resolve().parents[1] / "apps/desktop/src-tauri/target/release/bundle"
WINDOWS = sys.platform == "win32"


def answers() -> bool:
    """Whether the service is there. It refuses a request without a key, and that is enough."""
    try:
        urllib.request.urlopen("http://127.0.0.1:47600/api/v1/status", timeout=2)
    except urllib.error.HTTPError as error:
        return error.code == 401
    except OSError:
        return False
    return False


def wait(what: str, done: Callable[[], bool], seconds: int) -> None:
    began = time.monotonic()
    while not done():
        if time.monotonic() - began > seconds:
            raise SystemExit(f"Gave up after {seconds} s: {what}")
        time.sleep(0.5)
    print(f"{what}, after {time.monotonic() - began:.0f} s", flush=True)


def run(*command: str | Path) -> None:
    subprocess.run(command, check=True, timeout=300)


def install() -> Path:
    if WINDOWS:
        (setup,) = BUNDLE.glob("nsis/*-setup.exe")
        run(setup, "/S")
        return Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Redock"
    (image,) = BUNDLE.glob("dmg/*.dmg")
    mounted, app = Path("/tmp/redock-image"), Path("/Applications/Redock.app")
    run("hdiutil", "attach", image, "-nobrowse", "-mountpoint", mounted)
    run("ditto", mounted / "Redock.app", app)
    run("hdiutil", "detach", mounted)
    run("codesign", "--verify", "--strict", "--verbose=2", app)
    return app


def main() -> None:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("This is only for GitHub's machines. It would open your own library.")
    if answers():
        raise SystemExit("Redock is already running.")
    place = install()
    subprocess.Popen([place / "redock.exe"] if WINDOWS else ["open", place])
    try:
        wait("The app opened and its service answers", answers, 120)
        time.sleep(8)  # for the window to draw
    finally:
        ImageGrab.grab().save(sys.argv[1])
    # Windows asks it to close, and a Mac ends it as a crash would. The service must stop too.
    run(*(("taskkill", "/IM", "redock.exe") if WINDOWS else ("pkill", "-x", "redock")))
    wait("The service stopped with the app", lambda: not answers(), 30)
    if WINDOWS:
        time.sleep(3)
        run(place / "uninstall.exe", "/S")
        wait("Uninstalled", lambda: not (place / "redock.exe").exists(), 60)
        data = Path(os.environ["LOCALAPPDATA"]) / "Redock" / "redock.db"
        assert data.is_file(), "Uninstalling removed the owner's data"


if __name__ == "__main__":
    main()
