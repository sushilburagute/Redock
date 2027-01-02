"""Runs the installer's own additions against made-up folders. Installs nothing.

Needs makensis, which the first installer build downloads.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOKS = Path(__file__).with_name("hooks.nsh")
SCRIPT = r"""
Unicode true
Name "Hook test"
OutFile "{made}\test.exe"
RequestExecutionLevel user
SilentInstall silent
!include LogicLib.nsh
!define REDOCK_DATA "{made}\Local\Redock"
!define REDOCK_PROGRAM "{made}\Local\Programs\Redock"
!include "{hooks}"
Section
  Call RedockChooseFolder
  !insertmacro NSIS_HOOK_PREINSTALL
  FileOpen $1 "{made}\went to.txt" w
  FileWrite $1 $INSTDIR
  FileClose $1
SectionEnd
"""


def main() -> None:
    found = sorted((Path(os.environ["LOCALAPPDATA"]) / "tauri").glob("NSIS*/makensis.exe"))
    nsis = found[-1] if found else None
    if nsis is None:
        raise SystemExit("Build the installer once first, which downloads makensis.")
    with tempfile.TemporaryDirectory() as folder:
        made = Path(folder).resolve()
        data = made / "Local" / "Redock"
        data.mkdir(parents=True)
        (data / "redock.db").write_text("the owner's")
        script = made / "test.nsi"
        script.write_text(SCRIPT.format(made=made, hooks=HOOKS), encoding="utf-8")
        subprocess.run([nsis, "/V2", script], check=True)
        answer = made / "went to.txt"

        def run(target: Path) -> tuple[int, str]:
            answer.unlink(missing_ok=True)
            code = subprocess.run(
                f'"{made / "test.exe"}" /S /D={target}', timeout=30
            ).returncode
            return code, answer.read_text("utf-8-sig") if answer.exists() else ""

        assert run(data) == (0, str(made / "Local" / "Programs" / "Redock")), (
            "the data folder is refused"
        )
        chosen = made / "Somewhere else"
        assert run(chosen) == (0, str(chosen)), "any other folder is kept"
        lock = data / "service.lock"
        with lock.open("a+b"):
            code, went = run(chosen)
            assert code == 2 and not went, "it stops while Redock is running"
        assert run(chosen)[0] == 0, "and goes on once it has closed"
        assert (data / "redock.db").read_text() == "the owner's"
    print("The installer keeps out of the owner's data, and never interrupts Redock")


if __name__ == "__main__":
    if sys.platform == "win32":
        main()
