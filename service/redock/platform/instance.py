"""Keeps a second copy of the service from starting."""

import os
import sys
from pathlib import Path
from typing import IO


class AlreadyRunningError(Exception):
    pass


class InstanceLock:
    """Held by the operating system, so a crash always releases it."""

    def __init__(self, data_dir: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        self._file: IO[bytes] = open(data_dir / "service.lock", "a+b")  # noqa: SIM115
        try:
            self._file.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self._file.close()
            raise AlreadyRunningError(f"process {os.getpid()} found the lock held") from error

    def release(self) -> None:
        self._file.close()
