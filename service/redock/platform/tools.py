"""Finding and starting helper programs such as FFmpeg."""

import os
import subprocess
import sys

NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)
"""Keeps Windows from showing a console for each one."""

_MAC_FOLDERS = ("/opt/homebrew/bin", "/usr/local/bin")


def add_tool_folders() -> None:
    """A Mac app doesn't get the PATH a terminal has, so Homebrew's programs are missing."""
    if sys.platform == "darwin":
        os.environ["PATH"] = with_folders(os.environ.get("PATH", ""), _MAC_FOLDERS)


def with_folders(path: str, folders: tuple[str, ...]) -> str:
    """Add folders at the end, so the owner's own choice still comes first."""
    there = [folder for folder in path.split(":") if folder]
    return ":".join([*there, *(folder for folder in folders if folder not in there)])


def stop_program(running: subprocess.Popen[bytes]) -> None:
    """Stop a program and whatever it started, and wait until its files are free.

    Chocolatey and Scoop put a small launcher in front of FFmpeg. Stopping only that would
    leave FFmpeg working.
    """
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(running.pid)],
            capture_output=True,
            creationflags=NO_WINDOW,
        )
    running.kill()
    if running.stdout:
        running.stdout.read()  # ends once nothing holds the other end
    running.wait()
