"""Covers waiting in a proposal, kept by content so a batch never depends on a web page."""

import hashlib
import re
from pathlib import Path

from redock.engine.edits import image_problem


class Images:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def add(self, data: bytes) -> str:
        if problem := image_problem(data):
            raise ValueError(problem)
        name = hashlib.sha256(data).hexdigest()
        path = self._folder / name
        if not path.exists():
            self._folder.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".tmp")
            partial.write_bytes(data)
            partial.replace(path)
        return name

    def path(self, name: str) -> Path | None:
        if not re.fullmatch(r"[0-9a-f]{64}", name):
            return None
        path = self._folder / name
        return path if path.is_file() else None

    def read(self, name: str) -> bytes:
        path = self.path(name)
        if path is None:
            raise ValueError("The new cover is no longer available. Propose the change again.")
        return path.read_bytes()
